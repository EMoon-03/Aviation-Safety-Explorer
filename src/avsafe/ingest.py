"""Incremental ingestion for NTSB and ASRS exports.

Design:
- Each run hashes its input files. Re-running on identical input is a no-op.
- Each record has a content hash. Rows are inserted, updated or left alone
  based on that hash, so monthly NTSB refreshes only touch what changed.
- Rows that fail quality checks are logged to `rejects` with a reason instead
  of silently disappearing.
"""

from __future__ import annotations

import csv
import hashlib
import sqlite3
import sys
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, fields, replace
from pathlib import Path

from .config import ASRSColumns, Config, NTSBColumns
from .quality import Record, check, clean_text, parse_date

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))  # NTSB narratives are long

_TRUE = {"1", "true", "t", "yes", "y", "-1"}  # Access exports booleans as -1 / TRUE


@dataclass
class RunStats:
    run_id: int
    status: str
    rows_read: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    rejected: int = 0


def _hash_files(paths: Iterable[Path]) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(p.name.encode())
        with p.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def _read_csv(path: Path, lower_keys: bool = False) -> Iterator[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as fh:
        reader = csv.DictReader(fh)
        if lower_keys and reader.fieldnames:
            reader.fieldnames = [f.strip().lower() for f in reader.fieldnames]
        yield from reader


def _require_columns(path: Path, header: Iterable[str], needed: Iterable[str]) -> None:
    missing = [c for c in needed if c not in set(header)]
    if missing:
        raise ValueError(
            f"{path.name} is missing columns {missing}. "
            f"Found: {sorted(header)[:25]}... Set the right names in avsafe.toml."
        )


def label_from_finding(description: str | None, depth: int) -> str | None:
    """'Aircraft-Aircraft power plant-Engine-...' -> 'Aircraft-Aircraft power plant' at depth 2."""
    if not description:
        return None
    # Descriptions may end with a cause/factor marker like " - C" or " - F".
    text = description.split(" - ")[0]
    parts = [p.strip() for p in text.split("-") if p.strip()]
    return "-".join(parts[:depth]) if parts else None


# --------------------------------------------------------------------------- NTSB


def read_ntsb(directory: Path, cols: NTSBColumns, label_depth: int) -> Iterator[tuple[Record, str | None]]:
    """Yield one record per NTSB event from mdb-export CSVs, plus the raw date string.

    Column names are matched case-insensitively (NTSB has changed capitalization
    between releases, e.g. Cm_inPC vs cm_inPC).
    """
    cols = replace(cols, **{f.name: getattr(cols, f.name).lower()
                            for f in fields(cols) if not f.name.endswith("_file")})
    events_path = directory / cols.events_file
    narr_path = directory / cols.narratives_file
    find_path = directory / cols.findings_file
    acft_path = directory / cols.aircraft_file

    narratives: dict[str, list[str]] = defaultdict(list)
    causes: dict[str, list[str]] = defaultdict(list)
    rows = _read_csv(narr_path, lower_keys=True)
    first = next(rows, None)
    if first is not None:
        _require_columns(narr_path, first.keys(), [cols.event_id, cols.narrative, cols.probable_cause])
        for row in [first, *rows]:
            ev = row[cols.event_id].strip()
            text = clean_text(row.get(cols.narrative)) or clean_text(row.get(cols.narrative_fallback))
            if text:
                narratives[ev].append(text)
            if text := clean_text(row.get(cols.probable_cause)):
                causes[ev].append(text)

    labels: dict[str, str] = {}
    if find_path.exists():
        rows = _read_csv(find_path, lower_keys=True)
        first = next(rows, None)
        if first is not None:
            _require_columns(
                find_path, first.keys(),
                [cols.event_id, cols.finding_description, cols.finding_in_probable_cause],
            )
            # The lowest-numbered finding cited in the probable cause wins.
            best: dict[str, tuple[float, str]] = {}
            for order, row in enumerate([first, *rows]):
                ev = row[cols.event_id].strip()
                in_pc = (row.get(cols.finding_in_probable_cause) or "").strip().lower() in _TRUE
                if not in_pc:
                    continue
                label = label_from_finding(row.get(cols.finding_description), label_depth)
                if not label:
                    continue
                try:
                    rank = float(row.get(cols.finding_number) or "")
                except ValueError:
                    rank = 1e9 + order  # no number: fall back to file order
                if ev not in best or rank < best[ev][0]:
                    best[ev] = (rank, label)
            labels = {ev: label for ev, (_, label) in best.items()}

    aircraft: dict[str, str] = {}
    if acft_path.exists():
        for row in _read_csv(acft_path, lower_keys=True):
            ev = row.get(cols.event_id, "").strip()
            name = clean_text(f"{row.get(cols.aircraft_make, '')} {row.get(cols.aircraft_model, '')}")
            if ev and name and ev not in aircraft:
                aircraft[ev] = name

    rows = _read_csv(events_path, lower_keys=True)
    first = next(rows, None)
    if first is None:
        return
    _require_columns(events_path, first.keys(), [cols.event_id, cols.event_date])
    for row in [first, *rows]:
        ev = row[cols.event_id].strip()
        raw_date = row.get(cols.event_date)
        yield (
            Record(
                source="ntsb",
                source_id=ev,
                event_date=parse_date(raw_date),
                aircraft=aircraft.get(ev),
                narrative=" ".join(narratives.get(ev, [])),
                synopsis=" ".join(causes.get(ev, [])) or None,
                label=labels.get(ev),
            ),
            raw_date,
        )


# --------------------------------------------------------------------------- ASRS


def _asrs_header(rows: list[list[str]]) -> list[str]:
    """Join a multi-row ASRS header into 'Group | Field' names, forward-filling groups."""
    if len(rows) == 1:
        return [c.strip() for c in rows[0]]
    groups, names = rows[0], rows[-1]
    out, current = [], ""
    for i, name in enumerate(names):
        group = groups[i].strip() if i < len(groups) else ""
        if group:
            current = group
        name = name.strip()
        out.append(f"{current} | {name}" if current and current != name else name)
    return out


def read_asrs(path: Path, cols: ASRSColumns) -> Iterator[tuple[Record, str | None]]:
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as fh:
        reader = csv.reader(fh)
        header_rows = [next(reader) for _ in range(cols.header_rows)]
        header = _asrs_header(header_rows)
        # The ACN column often has no group above it; accept it with or without one.
        idx = {name: i for i, name in enumerate(header)}
        for name in list(idx):
            if " | " in name:
                idx.setdefault(name.split(" | ", 1)[1], idx[name])
        _require_columns(path, idx.keys(), [cols.report_id, cols.narrative])

        def get(row: list[str], col: str) -> str | None:
            i = idx.get(col)
            return row[i] if i is not None and i < len(row) else None

        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            raw_date = get(row, cols.date)
            yield (
                Record(
                    source="asrs",
                    source_id=(get(row, cols.report_id) or "").strip(),
                    event_date=parse_date(raw_date),
                    aircraft=clean_text(get(row, cols.aircraft)),
                    narrative=clean_text(get(row, cols.narrative)) or "",
                    synopsis=clean_text(get(row, cols.synopsis)),
                    label=None,  # ASRS has no NTSB-style cause codes; the classifier fills this in
                ),
                raw_date,
            )


# --------------------------------------------------------------------------- loading


def _load(conn: sqlite3.Connection, source: str, inputs: list[Path],
          records: Iterable[tuple[Record, str | None]], min_chars: int) -> RunStats:
    input_hash = _hash_files(inputs)
    done = conn.execute(
        "SELECT run_id FROM ingest_runs WHERE source = ? AND input_hash = ? AND status = 'done'",
        (source, input_hash),
    ).fetchone()
    if done:
        cur = conn.execute(
            "INSERT INTO ingest_runs (source, input_hash, status, finished_at) "
            "VALUES (?, ?, 'skipped', datetime('now'))",
            (source, input_hash),
        )
        conn.commit()
        return RunStats(run_id=cur.lastrowid, status="skipped")

    cur = conn.execute("INSERT INTO ingest_runs (source, input_hash) VALUES (?, ?)", (source, input_hash))
    conn.commit()  # keep the run row even if the load below fails and rolls back
    stats = RunStats(run_id=cur.lastrowid, status="running")
    seen: set[str] = set()
    try:
        for record, raw_date in records:
            stats.rows_read += 1
            reason = check(record, raw_date, min_chars)
            if reason is None and record.source_id in seen:
                reason = "duplicate id within input"
            if reason:
                stats.rejected += 1
                conn.execute(
                    "INSERT INTO rejects (run_id, source_id, reason) VALUES (?, ?, ?)",
                    (stats.run_id, record.source_id or None, reason),
                )
                continue
            seen.add(record.source_id)

            digest = record.content_hash()
            existing = conn.execute(
                "SELECT content_hash FROM reports WHERE report_id = ?", (record.report_id,)
            ).fetchone()
            if existing is None:
                conn.execute(
                    "INSERT INTO reports (report_id, source, source_id, event_date, aircraft, narrative, "
                    "synopsis, label, content_hash, first_seen_run, last_changed_run) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (record.report_id, record.source, record.source_id, record.event_date,
                     record.aircraft, record.narrative, record.synopsis, record.label,
                     digest, stats.run_id, stats.run_id),
                )
                stats.inserted += 1
            elif existing["content_hash"] != digest:
                conn.execute(
                    "UPDATE reports SET event_date = ?, aircraft = ?, narrative = ?, synopsis = ?, "
                    "label = ?, content_hash = ?, last_changed_run = ? WHERE report_id = ?",
                    (record.event_date, record.aircraft, record.narrative, record.synopsis,
                     record.label, digest, stats.run_id, record.report_id),
                )
                # Old predictions describe old text; drop them so they get recomputed.
                conn.execute("DELETE FROM predictions WHERE report_id = ?", (record.report_id,))
                stats.updated += 1
            else:
                stats.unchanged += 1
        stats.status = "done"
    except Exception:
        conn.rollback()
        conn.execute(
            "UPDATE ingest_runs SET status = 'failed', finished_at = datetime('now') WHERE run_id = ?",
            (stats.run_id,),
        )
        conn.commit()
        raise

    conn.execute(
        "UPDATE ingest_runs SET status = ?, finished_at = datetime('now'), rows_read = ?, inserted = ?, "
        "updated = ?, unchanged = ?, rejected = ? WHERE run_id = ?",
        (stats.status, stats.rows_read, stats.inserted, stats.updated, stats.unchanged,
         stats.rejected, stats.run_id),
    )
    conn.commit()
    return stats


def ingest_ntsb(conn: sqlite3.Connection, directory: Path, cfg: Config) -> RunStats:
    c = cfg.ntsb
    inputs = [p for p in (directory / f for f in
              (c.events_file, c.narratives_file, c.findings_file, c.aircraft_file)) if p.exists()]
    if not (directory / c.events_file).exists():
        raise FileNotFoundError(f"{directory / c.events_file} not found")
    records = read_ntsb(directory, c, cfg.labels.depth)
    return _load(conn, "ntsb", inputs, records, cfg.quality.min_narrative_chars)


def ingest_asrs(conn: sqlite3.Connection, path: Path, cfg: Config) -> RunStats:
    records = read_asrs(path, cfg.asrs)
    return _load(conn, "asrs", [path], records, cfg.quality.min_narrative_chars)
