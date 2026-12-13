import csv
import shutil

import pytest

from avsafe import ingest
from avsafe.db import connect
from avsafe.quality import Record, check, parse_date


@pytest.mark.parametrize("raw, expected", [
    ("01/15/08 00:00:00", "2008-01-15"),
    ("2021-03-04", "2021-03-04"),
    ("202306", "2023-06-01"),
    ("13/45/99 00:00:00", None),
    ("", None),
    ("202313", None),
])
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_quality_reasons():
    ok = Record("ntsb", "1", "2020-01-01", None, "x" * 50, None, None)
    assert check(ok, "01/01/20", 40) is None
    assert "shorter" in check(Record("ntsb", "1", None, None, "short", None, None), "", 40)
    assert "missing id" in check(Record("ntsb", "", None, None, "x" * 50, None, None), "", 40)
    assert "unparseable" in check(Record("ntsb", "1", None, None, "x" * 50, None, None), "bad", 40)


@pytest.mark.parametrize("desc, depth, expected", [
    ("Aircraft-Aircraft power plant-Engine (reciprocating)-Crankshaft-Fatigue - C", 2,
     "Aircraft-Aircraft power plant"),
    ("Personnel issues-Task performance-Use of equip/info - C", 1, "Personnel issues"),
    ("", 2, None),
    (None, 2, None),
])
def test_label_from_finding(desc, depth, expected):
    assert ingest.label_from_finding(desc, depth) == expected


def test_ntsb_ingest_counts_and_rejects(loaded):
    counts = dict(loaded.execute("SELECT source, COUNT(*) FROM reports GROUP BY source").fetchall())
    assert counts == {"ntsb": 600, "asrs": 150}
    reasons = [r[0] for r in loaded.execute("SELECT reason FROM rejects")]
    assert len(reasons) == 2
    assert any("unparseable date" in r for r in reasons)
    assert any("shorter" in r for r in reasons)


def test_label_uses_probable_cause_finding_only(loaded, sample_dir):
    # Every sample event has exactly one in-PC finding; its label must win over the non-PC one.
    with (sample_dir / "ntsb" / "Findings.csv").open() as fh:
        pc = {r["ev_id"]: r["finding_description"] for r in csv.DictReader(fh) if r["Cm_inPC"] == "1"}
    for row in loaded.execute("SELECT source_id, label FROM reports WHERE source = 'ntsb'"):
        assert pc[row["source_id"]].startswith(row["label"])


def test_rerun_on_same_input_is_skipped(loaded, cfg, sample_dir):
    stats = ingest.ingest_ntsb(loaded, sample_dir / "ntsb", cfg)
    assert stats.status == "skipped"
    assert loaded.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 750


def test_changed_record_is_updated_not_duplicated(cfg, sample_dir, tmp_path):
    src = tmp_path / "ntsb"
    shutil.copytree(sample_dir / "ntsb", src)
    conn = connect(cfg.db_path)
    ingest.ingest_ntsb(conn, src, cfg)

    path = src / "narratives.csv"
    rows = list(csv.DictReader(path.open()))
    rows[0]["narr_accp"] += " An updated sentence was added by the NTSB."
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    stats = ingest.ingest_ntsb(conn, src, cfg)
    assert (stats.inserted, stats.updated, stats.unchanged) == (0, 1, 599)


def test_asrs_two_row_header(loaded):
    row = loaded.execute("SELECT * FROM reports WHERE source = 'asrs' ORDER BY source_id LIMIT 1").fetchone()
    assert row["source_id"] == "1500000"
    assert row["event_date"].endswith("-01")
    assert row["aircraft"] and row["narrative"] and row["synopsis"]
    assert row["label"] is None


def test_missing_column_fails_clearly_and_marks_run(cfg, sample_dir, tmp_path):
    src = tmp_path / "ntsb"
    shutil.copytree(sample_dir / "ntsb", src)
    text = (src / "narratives.csv").read_text().replace("narr_cause", "renamed_col", 1)
    (src / "narratives.csv").write_text(text)
    conn = connect(cfg.db_path)
    with pytest.raises(ValueError, match="narr_cause"):
        ingest.ingest_ntsb(conn, src, cfg)
    assert conn.execute("SELECT status FROM ingest_runs").fetchone()[0] == "failed"
    assert conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 0


def test_ntsb_columns_match_case_insensitively(cfg, sample_dir, tmp_path):
    src = tmp_path / "ntsb"
    shutil.copytree(sample_dir / "ntsb", src)
    for name, old, new in [("Findings.csv", "Cm_inPC", "CM_INPC"), ("events.csv", "ev_date", "EV_DATE")]:
        path = src / name
        path.write_text(path.read_text().replace(old, new, 1))
    conn = connect(cfg.db_path)
    stats = ingest.ingest_ntsb(conn, src, cfg)
    assert stats.inserted == 600
    assert conn.execute("SELECT COUNT(*) FROM reports WHERE label IS NOT NULL").fetchone()[0] == 600
