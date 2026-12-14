"""Public read-only web API, plus static hosting for the built frontend.

Run locally:   uvicorn avsafe.api:app --reload
Environment:
  AVSAFE_DB         SQLite database (default: avsafe.db)
  AVSAFE_MODEL_DIR  trained model directory (default: models)
  AVSAFE_WEB_DIR    built frontend to serve at / (default: web/out, if it exists)
  AVSAFE_DEMO       "1" when the database holds synthetic sample data (shows a banner)
  AVSAFE_CORS       comma-separated origins allowed to call the API (for local frontend dev)

The search index is built once at startup and held in memory. After a data
refresh, restart the server (or redeploy) to pick up the new reports.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import classify, search, trends
from .db import connect_readonly

SNIPPET_CHARS = 260
Source = Literal["ntsb", "asrs"]


# ----------------------------------------------------------------------------- models


class ReportSummary(BaseModel):
    report_id: str
    source: str
    event_date: str | None
    aircraft: str | None
    cause: str | None
    cause_kind: Literal["official", "predicted"] | None
    confidence: float | None
    uncertain: bool
    snippet: str
    score: float | None = None


class ReportDetail(ReportSummary):
    narrative: str
    synopsis: str | None
    similar: list[ReportSummary]


class SearchResponse(BaseModel):
    query: str
    results: list[ReportSummary]
    has_more: bool
    took_ms: float


class Meta(BaseModel):
    demo: bool
    engine: str
    reports: dict[str, int]
    first_date: str | None
    last_date: str | None
    model: dict | None
    last_ingest: str | None


class CauseCount(BaseModel):
    label: str
    official: int
    predicted: int


class TrendPoint(BaseModel):
    month: str
    n: int
    count: int
    share: float
    ucl: float
    flagged: bool


class TrendResponse(BaseModel):
    cause: str
    source: str
    points: list[TrendPoint]
    baseline: float | None


# ----------------------------------------------------------------------------- state


class Store:
    """Database handle, in-memory search index and model metadata."""

    def __init__(self, db_path: Path, model_dir: Path, demo: bool) -> None:
        self.conn = connect_readonly(db_path)
        self.lock = threading.Lock()  # one sqlite connection shared by worker threads
        self.demo = demo
        self.model_meta: dict | None = None
        try:
            _, self.model_meta = classify.load_model(model_dir)
        except FileNotFoundError:
            pass
        self.engine = search.make_engine()
        self.engine_name = "Python" if isinstance(self.engine, search.PyBM25Index) else "C++"
        rows = self.query("SELECT report_id, narrative, synopsis, aircraft FROM reports ORDER BY rowid")
        self.ids = [r["report_id"] for r in rows]
        self.engine.add_many(
            self.ids,
            [" ".join(filter(None, (r["narrative"], r["synopsis"], r["aircraft"]))) for r in rows],
        )

    @property
    def model_version(self) -> str:
        return self.model_meta["model_version"] if self.model_meta else ""

    def query(self, sql: str, params: tuple | list = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, params).fetchall()

    # Each report's cause is the official NTSB label, or else the current model's prediction.
    def select_reports(self) -> str:
        return """
            SELECT r.report_id, r.source, r.event_date, r.aircraft, r.narrative, r.synopsis,
                   COALESCE(r.label, p.label) AS cause,
                   CASE WHEN r.label IS NOT NULL THEN 'official'
                        WHEN p.label IS NOT NULL THEN 'predicted' END AS cause_kind,
                   p.confidence, COALESCE(p.uncertain, 0) AS uncertain
            FROM reports r
            LEFT JOIN predictions p ON p.report_id = r.report_id AND p.model_version = ?
        """


def _summary(row: sqlite3.Row, score: float | None = None) -> ReportSummary:
    text = row["narrative"] or ""
    snippet = text if len(text) <= SNIPPET_CHARS else text[:SNIPPET_CHARS].rsplit(" ", 1)[0] + "…"
    return ReportSummary(
        report_id=row["report_id"], source=row["source"], event_date=row["event_date"],
        aircraft=row["aircraft"], cause=row["cause"], cause_kind=row["cause_kind"],
        confidence=row["confidence"], uncertain=bool(row["uncertain"]), snippet=snippet, score=score,
    )


def _filters(source: str | None, cause: str | None, aircraft: str | None,
             year_from: int | None, year_to: int | None) -> tuple[str, list]:
    where, params = [], []
    if source:
        where.append("r.source = ?")
        params.append(source)
    if cause:
        where.append("COALESCE(r.label, p.label) = ?")
        params.append(cause)
    if aircraft:
        where.append("r.aircraft LIKE ?")
        params.append(f"%{aircraft.strip()}%")
    if year_from:
        where.append("r.event_date >= ?")
        params.append(f"{year_from:04d}-01-01")
    if year_to:
        where.append("r.event_date < ?")
        params.append(f"{year_to + 1:04d}-01-01")
    return (" WHERE " + " AND ".join(where)) if where else "", params


# ----------------------------------------------------------------------------- app


def create_app(db_path: Path | None = None, model_dir: Path | None = None,
               web_dir: Path | None = None, demo: bool | None = None) -> FastAPI:
    db_path = Path(db_path or os.environ.get("AVSAFE_DB", "avsafe.db"))
    model_dir = Path(model_dir or os.environ.get("AVSAFE_MODEL_DIR", "models"))
    web_dir = Path(web_dir or os.environ.get("AVSAFE_WEB_DIR", "web/out"))
    demo = demo if demo is not None else os.environ.get("AVSAFE_DEMO") == "1"

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.store = Store(db_path, model_dir, demo)
        yield

    app = FastAPI(title="Aviation Safety Explorer API", version="0.2.0", lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json")

    if origins := os.environ.get("AVSAFE_CORS"):
        app.add_middleware(CORSMiddleware, allow_origins=origins.split(","), allow_methods=["GET"])

    def store() -> Store:
        return app.state.store

    @app.middleware("http")
    async def cache_headers(request, call_next):
        # Accept /api/search/ as well as /api/search. Hosts in front of the API
        # (e.g. Vercel with trailing-slash URLs) may add the slash, and FastAPI's
        # own fix is a redirect to this server's hostname, which breaks proxying.
        path = request.scope["path"]
        if path.startswith("/api/") and len(path) > 5 and path.endswith("/"):
            request.scope["path"] = path.rstrip("/")
        response: Response = await call_next(request)
        if request.url.path.startswith("/api/") and request.method == "GET":
            response.headers.setdefault("Cache-Control", "public, max-age=300")
        return response

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/meta", response_model=Meta)
    def meta() -> Meta:
        s = store()
        counts = {r["source"]: r["n"] for r in s.query("SELECT source, COUNT(*) n FROM reports GROUP BY source")}
        span = s.query("SELECT MIN(event_date) a, MAX(event_date) b FROM reports")[0]
        last = s.query("SELECT MAX(finished_at) t FROM ingest_runs WHERE status = 'done'")[0]["t"]
        model = None
        if s.model_meta:
            model = {k: s.model_meta[k] for k in ("model_version", "trained_at", "accuracy", "macro_f1", "n_test")}
        return Meta(demo=s.demo, engine=s.engine_name, reports=counts, first_date=span["a"],
                    last_date=span["b"], model=model, last_ingest=last)

    @app.get("/api/causes", response_model=list[CauseCount])
    def causes() -> list[CauseCount]:
        s = store()
        rows = s.query(
            """
            SELECT label, SUM(kind = 'official') official, SUM(kind = 'predicted') predicted FROM (
                SELECT label, 'official' kind FROM reports WHERE label IS NOT NULL
                UNION ALL
                SELECT p.label, 'predicted' FROM predictions p
                JOIN reports r ON r.report_id = p.report_id
                WHERE p.model_version = ? AND r.label IS NULL
            ) GROUP BY label ORDER BY official + predicted DESC
            """,
            (s.model_version,),
        )
        return [CauseCount(label=r["label"], official=r["official"], predicted=r["predicted"]) for r in rows]

    @app.get("/api/search", response_model=SearchResponse)
    def search_reports(
        q: str = Query("", max_length=300),
        source: Source | None = None,
        cause: str | None = Query(None, max_length=200),
        aircraft: str | None = Query(None, max_length=100),
        year_from: int | None = Query(None, ge=1900, le=2100),
        year_to: int | None = Query(None, ge=1900, le=2100),
        limit: int = Query(20, ge=1, le=50),
        offset: int = Query(0, ge=0, le=500),
    ) -> SearchResponse:
        s = store()
        t0 = time.perf_counter()
        where, params = _filters(source, cause, aircraft, year_from, year_to)
        base = s.select_reports()

        if not q.strip():
            # No query: browse the newest matching reports.
            rows = s.query(f"{base}{where} ORDER BY r.event_date DESC, r.report_id LIMIT ? OFFSET ?",
                           [s.model_version, *params, limit + 1, offset])
            results = [_summary(r) for r in rows[:limit]]
            return SearchResponse(query=q, results=results, has_more=len(rows) > limit,
                                  took_ms=(time.perf_counter() - t0) * 1000)

        want = offset + limit + 1
        if where:
            allowed_ids = {r["report_id"] for r in s.query(
                "SELECT r.report_id FROM reports r LEFT JOIN predictions p "
                f"ON p.report_id = r.report_id AND p.model_version = ?{where}",
                [s.model_version, *params])}
            mask = [rid in allowed_ids for rid in s.ids]
            hits = s.engine.search_masked(q, want, mask)
        else:
            hits = s.engine.search(q, want)

        page = hits[offset:offset + limit]
        by_id = {}
        if page:
            marks = ",".join("?" * len(page))
            by_id = {r["report_id"]: r for r in s.query(f"{base} WHERE r.report_id IN ({marks})",
                                                        [s.model_version, *[h[0] for h in page]])}
        results = [_summary(by_id[rid], score) for rid, score in page if rid in by_id]
        return SearchResponse(query=q, results=results, has_more=len(hits) > offset + limit,
                              took_ms=(time.perf_counter() - t0) * 1000)

    @app.get("/api/reports/{report_id}", response_model=ReportDetail)
    def report(report_id: str) -> ReportDetail:
        s = store()
        rows = s.query(f"{s.select_reports()} WHERE r.report_id = ?", (s.model_version, report_id))
        if not rows:
            raise HTTPException(404, "Report not found")
        row = rows[0]
        hits = [h for h in s.engine.search(row["narrative"], 6) if h[0] != report_id][:5]
        similar = []
        if hits:
            marks = ",".join("?" * len(hits))
            by_id = {r["report_id"]: r for r in s.query(f"{s.select_reports()} WHERE r.report_id IN ({marks})",
                                                        [s.model_version, *[h[0] for h in hits]])}
            similar = [_summary(by_id[rid], score) for rid, score in hits if rid in by_id]
        summary = _summary(row)
        return ReportDetail(**summary.model_dump(), narrative=row["narrative"],
                            synopsis=row["synopsis"], similar=similar)

    @app.get("/api/trends", response_model=TrendResponse)
    def trend(cause: str = Query(..., max_length=200), source: Source = "ntsb",
              min_n: int = Query(5, ge=1, le=1000)) -> TrendResponse:
        s = store()
        if source != "ntsb" and not s.model_meta:
            raise HTTPException(409, "No trained model, so there are no predictions for this source")
        with s.lock:
            points = trends.p_chart(s.conn, cause, source, s.model_version or None, min_month_n=min_n)
        baseline = None
        if points:
            baseline = sum(p.count for p in points) / sum(p.n for p in points)
        return TrendResponse(cause=cause, source=source, baseline=baseline,
                             points=[TrendPoint(**asdict(p)) for p in points])

    if web_dir.is_dir():
        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")

    return app


app = create_app()
