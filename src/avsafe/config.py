"""Configuration: database location and source column mappings.

Real export formats drift over time, so every source column the parsers read
is named here rather than hard-coded. Override any value in an `avsafe.toml`
file (see `avsafe.example.toml`) instead of editing code.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields, replace
from pathlib import Path


@dataclass(frozen=True)
class NTSBColumns:
    """Columns in CSVs exported from the NTSB avall.mdb with `mdb-export`.

    Tables are linked by `ev_id`. Findings and narratives are per aircraft
    (`Aircraft_Key`); this project rolls them up to one record per event.
    Column names are matched case-insensitively.
    """

    events_file: str = "events.csv"
    narratives_file: str = "narratives.csv"
    findings_file: str = "Findings.csv"
    aircraft_file: str = "aircraft.csv"

    event_id: str = "ev_id"
    event_date: str = "ev_date"
    event_type: str = "ev_type"
    narrative: str = "narr_accp"            # preliminary/factual narrative
    narrative_fallback: str = "narr_accf"   # used when the primary column is empty
    probable_cause: str = "narr_cause"      # stored as synopsis; never used as classifier input
    finding_number: str = "finding_no"
    finding_description: str = "finding_description"
    finding_in_probable_cause: str = "Cm_inPC"
    aircraft_make: str = "acft_make"
    aircraft_model: str = "acft_model"


@dataclass(frozen=True)
class ASRSColumns:
    """Columns in an ASRS Database Online CSV export.

    ASRS exports use a two-row header (a group row such as "Report 1" over a
    field row such as "Narrative"). The parser joins them as "Group | Field".
    """

    header_rows: int = 2
    report_id: str = "ACN"
    date: str = "Time | Date"
    narrative: str = "Report 1 | Narrative"
    synopsis: str = "Report 1 | Synopsis"
    aircraft: str = "Aircraft 1 | Make Model Name"


@dataclass(frozen=True)
class LabelConfig:
    """How NTSB finding descriptions become classifier labels.

    NTSB finding descriptions are hyphen-separated hierarchies, e.g.
    "Aircraft-Aircraft power plant-Engine (reciprocating)-...". `depth`
    keeps that many leading levels (2 gives labels like
    "Aircraft-Aircraft power plant").
    """

    depth: int = 2
    min_examples_per_label: int = 20


@dataclass(frozen=True)
class QualityConfig:
    min_narrative_chars: int = 40


@dataclass(frozen=True)
class Config:
    db_path: Path = Path("avsafe.db")
    model_dir: Path = Path("models")
    ntsb: NTSBColumns = field(default_factory=NTSBColumns)
    asrs: ASRSColumns = field(default_factory=ASRSColumns)
    labels: LabelConfig = field(default_factory=LabelConfig)
    quality: QualityConfig = field(default_factory=QualityConfig)


_SECTIONS = {
    "ntsb": NTSBColumns,
    "asrs": ASRSColumns,
    "labels": LabelConfig,
    "quality": QualityConfig,
}


def load_config(path: Path | None = None) -> Config:
    """Load defaults, then apply overrides from a TOML file if it exists."""
    cfg = Config()
    if path is None:
        path = Path("avsafe.toml")
    if not path.exists():
        return cfg

    with path.open("rb") as fh:
        raw = tomllib.load(fh)

    updates: dict = {}
    if "db_path" in raw:
        updates["db_path"] = Path(raw["db_path"])
    if "model_dir" in raw:
        updates["model_dir"] = Path(raw["model_dir"])
    for name, cls in _SECTIONS.items():
        if name in raw:
            known = {f.name for f in fields(cls)}
            unknown = set(raw[name]) - known
            if unknown:
                raise ValueError(f"Unknown keys in [{name}] of {path}: {sorted(unknown)}")
            updates[name] = replace(getattr(cfg, name), **raw[name])
    return replace(cfg, **updates)
