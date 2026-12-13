"""Trend detection with a p-chart (statistical process control for proportions).

For a cause label, each month's share of reports is compared with the
long-run share p̄. The upper control limit is p̄ + 3·sqrt(p̄(1-p̄)/n), where n
is that month's report count, so small months get wider limits and don't
raise false alarms.
"""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class MonthPoint:
    month: str          # "YYYY-MM"
    n: int              # reports that month
    count: int          # reports with the label
    share: float
    ucl: float
    flagged: bool


def _monthly_counts(conn: sqlite3.Connection, label: str, source: str,
                    model_version: str | None, min_coverage: float) -> list[tuple[str, int, int]]:
    if source == "ntsb":
        # The newest months are mostly open investigations with no cause yet, and
        # the few closed ones are a biased sample (simple cases close first). Trim
        # those trailing months until reaching one where most reports have a cause.
        sql = """
            SELECT substr(event_date, 1, 7) AS month,
                   SUM(label IS NOT NULL) AS n,
                   SUM(label = ?) AS k,
                   COUNT(*) AS total
            FROM reports WHERE source = 'ntsb' AND event_date IS NOT NULL
            GROUP BY month ORDER BY month
        """
        rows = conn.execute(sql, (label,)).fetchall()
        end = len(rows)
        while end > 0 and rows[end - 1]["n"] < min_coverage * rows[end - 1]["total"]:
            end -= 1
        return [(r["month"], r["n"], r["k"] or 0) for r in rows[:end]]
    else:
        # Sources without ground truth use the latest model's confident predictions.
        sql = """
            SELECT substr(r.event_date, 1, 7) AS month, COUNT(*) AS n,
                   SUM(p.label = ?) AS k
            FROM reports r JOIN predictions p ON p.report_id = r.report_id
            WHERE r.source = ? AND p.model_version = ? AND p.uncertain = 0
              AND r.event_date IS NOT NULL
            GROUP BY month ORDER BY month
        """
        params = (label, source, model_version)
    return [(r["month"], r["n"], r["k"] or 0) for r in conn.execute(sql, params)]


def p_chart(conn: sqlite3.Connection, label: str, source: str = "ntsb",
            model_version: str | None = None, min_month_n: int = 5,
            min_coverage: float = 0.8) -> list[MonthPoint]:
    """min_coverage: for NTSB, the most recent months are dropped until one has at
    least this share of its reports with an official cause."""
    rows = [r for r in _monthly_counts(conn, label, source, model_version, min_coverage)
            if r[1] >= min_month_n]
    total_n = sum(n for _, n, _ in rows)
    if total_n == 0:
        return []
    p_bar = sum(k for _, _, k in rows) / total_n
    points = []
    for month, n, k in rows:
        share = k / n
        ucl = min(1.0, p_bar + 3 * math.sqrt(p_bar * (1 - p_bar) / n))
        points.append(MonthPoint(month, n, k, share, ucl, share > ucl))
    return points
