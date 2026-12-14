"""Cause classifier: trained on NTSB narratives labeled by their probable-cause findings.

Choices worth knowing:
- Input is the narrative only. The NTSB probable-cause text names the cause,
  so feeding it in would leak the label.
- The test set is the most recent 20% of events by date, not a random split.
  That matches how the model is used (trained on the past, applied to new
  reports) and gives a more honest score.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

# scikit-learn is imported inside the functions that need it, so the web server
# (which only reads model metadata) doesn't pay ~100 MB of memory to import it.
if TYPE_CHECKING:
    from sklearn.pipeline import Pipeline

MODEL_FILE = "cause_model.joblib"
META_FILE = "cause_model.json"


@dataclass
class TrainResult:
    model_version: str
    n_train: int
    n_test: int
    accuracy: float
    macro_f1: float
    labels: list[str]
    report: str


def _build_pipeline() -> Pipeline:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    return Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, stop_words="english")),
        ("clf", LogisticRegression(max_iter=2000, class_weight="balanced")),
    ])


def _training_rows(conn: sqlite3.Connection, min_examples: int) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT report_id, narrative, label, event_date FROM reports
        WHERE source = 'ntsb' AND label IS NOT NULL
          AND label IN (SELECT label FROM reports WHERE source = 'ntsb' AND label IS NOT NULL
                        GROUP BY label HAVING COUNT(*) >= ?)
        ORDER BY event_date, report_id
        """,
        (min_examples,),
    ).fetchall()


def train(conn: sqlite3.Connection, model_dir: Path, min_examples: int = 20,
          test_fraction: float = 0.2) -> TrainResult:
    import joblib
    from sklearn.metrics import accuracy_score, classification_report, f1_score

    rows = _training_rows(conn, min_examples)
    if len(rows) < 50:
        raise ValueError(f"Only {len(rows)} labeled NTSB reports; ingest more data before training.")

    split = int(len(rows) * (1 - test_fraction))  # rows are sorted by date: newest go to test
    train_rows, test_rows = rows[:split], rows[split:]
    x_train = [r["narrative"] for r in train_rows]
    y_train = [r["label"] for r in train_rows]
    x_test = [r["narrative"] for r in test_rows]
    y_test = [r["label"] for r in test_rows]

    model = _build_pipeline().fit(x_train, y_train)
    pred = model.predict(x_test)

    digest = hashlib.sha256("\n".join(r["report_id"] for r in rows).encode()).hexdigest()[:10]
    version = f"tfidf-logreg-{digest}"
    result = TrainResult(
        model_version=version,
        n_train=len(train_rows),
        n_test=len(test_rows),
        accuracy=float(accuracy_score(y_test, pred)),
        macro_f1=float(f1_score(y_test, pred, average="macro")),
        labels=sorted(set(y_train)),
        report=classification_report(y_test, pred, zero_division=0),
    )

    # Refit on everything for use; the scores above come from the held-out split.
    final = _build_pipeline().fit(x_train + x_test, y_train + y_test)
    model_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(final, model_dir / MODEL_FILE)
    meta = {
        "model_version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_train": result.n_train,
        "n_test": result.n_test,
        "split": "time-ordered, newest 20% held out",
        "accuracy": result.accuracy,
        "macro_f1": result.macro_f1,
        "labels": result.labels,
    }
    (model_dir / META_FILE).write_text(json.dumps(meta, indent=2))
    return result


def load_meta(model_dir: Path) -> dict:
    """Model metadata only. Cheap: the web server needs this, not the model itself."""
    path = model_dir / META_FILE
    if not path.exists():
        raise FileNotFoundError(f"No model metadata at {path}. Run `avsafe train` first.")
    return json.loads(path.read_text())


def load_model(model_dir: Path) -> tuple[Pipeline, dict]:
    path = model_dir / MODEL_FILE
    if not path.exists():
        raise FileNotFoundError(f"No model at {path}. Run `avsafe train` first.")
    import joblib

    return joblib.load(path), json.loads((model_dir / META_FILE).read_text())


def predict_unlabeled(conn: sqlite3.Connection, model_dir: Path, threshold: float = 0.5,
                      source: str | None = None) -> int:
    """Classify reports with no ground-truth label (e.g. ASRS). Returns rows written."""
    model, meta = load_model(model_dir)
    version = meta["model_version"]
    query = ("SELECT report_id, narrative FROM reports r WHERE label IS NULL "
             "AND NOT EXISTS (SELECT 1 FROM predictions p WHERE p.report_id = r.report_id "
             "AND p.model_version = ?)")
    params: list = [version]
    if source:
        query += " AND source = ?"
        params.append(source)
    rows = conn.execute(query, params).fetchall()
    if not rows:
        return 0

    probs = model.predict_proba([r["narrative"] for r in rows])
    classes = model.classes_
    out = []
    for row, p in zip(rows, probs):
        best = int(p.argmax())
        conf = float(p[best])
        out.append((row["report_id"], version, str(classes[best]), conf, int(conf < threshold)))
    conn.executemany(
        "INSERT OR REPLACE INTO predictions (report_id, model_version, label, confidence, uncertain) "
        "VALUES (?, ?, ?, ?, ?)",
        out,
    )
    conn.commit()
    return len(out)
