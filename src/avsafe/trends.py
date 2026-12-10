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
                    model_version: str | None) -> list[tuple[str, int, int]]:
    if source == "ntsb":
        sql = """
            SELECT substr(event_date, 1, 7) AS month, COUNT(*) AS n,
                   SUM(label = ?) AS k
            FROM reports WHERE source = 'ntsb' AND label IS NOT NULL AND event_date IS NOT NULL
            GROUP BY month ORDER BY month
        """
        params: tuple = (label,)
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
            model_version: str | None = None, min_month_n: int = 5) -> list[MonthPoint]:
    rows = [r for r in _monthly_counts(conn, label, source, model_version) if r[1] >= min_month_n]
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
