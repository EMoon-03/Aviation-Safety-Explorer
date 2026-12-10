"""Record normalization and data-quality checks shared by every source."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M:%S",
    "%m/%d/%y %H:%M:%S",   # mdb-export default
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%y",
    "%m/%d/%Y",
)
_WS = re.compile(r"\s+")


@dataclass(frozen=True)
class Record:
    source: str
    source_id: str
    event_date: str | None
    aircraft: str | None
    narrative: str
    synopsis: str | None
    label: str | None

    @property
    def report_id(self) -> str:
        return f"{self.source}:{self.source_id}"

    def content_hash(self) -> str:
        parts = [self.event_date, self.aircraft, self.narrative, self.synopsis, self.label]
        joined = "\x1f".join(p or "" for p in parts)
        return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = _WS.sub(" ", value).strip()
    return text or None


def parse_date(value: str | None) -> str | None:
    """Return an ISO date string, or None if the value is empty or unparseable.

    ASRS dates are month-precision ("YYYYMM"); they become the first of the month.
    """
    value = (value or "").strip()
    if not value:
        return None
    if re.fullmatch(r"\d{6}", value):
        try:
            return date(int(value[:4]), int(value[4:]), 1).isoformat()
        except ValueError:
            return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def check(record: Record, raw_date: str | None, min_narrative_chars: int) -> str | None:
    """Return a rejection reason, or None if the record passes."""
    if not record.source_id:
        return "missing id"
    if len(record.narrative or "") < min_narrative_chars:
        return f"narrative shorter than {min_narrative_chars} chars"
    if raw_date and record.event_date is None:
        return f"unparseable date {raw_date!r}"
    if record.event_date and record.event_date > date.today().isoformat():
        return f"date in the future {record.event_date}"
    return None
