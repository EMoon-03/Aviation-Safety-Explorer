from pathlib import Path

import pytest

from avsafe.config import load_config

ROOT = Path(__file__).resolve().parents[1]


def test_example_config_loads():
    cfg = load_config(ROOT / "avsafe.example.toml")
    assert cfg.labels.depth == 2
    assert cfg.asrs.report_id == "ACN"


def test_overrides_and_unknown_keys(tmp_path):
    path = tmp_path / "avsafe.toml"
    path.write_text('db_path = "x.db"\n[ntsb]\nnarrative = "narr_accf"\n')
    cfg = load_config(path)
    assert cfg.db_path == Path("x.db")
    assert cfg.ntsb.narrative == "narr_accf"
    assert cfg.ntsb.event_id == "ev_id"  # untouched defaults survive

    path.write_text("[ntsb]\nnarative = 'typo'\n")
    with pytest.raises(ValueError, match="narative"):
        load_config(path)


def test_missing_file_gives_defaults(tmp_path):
    assert load_config(tmp_path / "nope.toml").db_path == Path("avsafe.db")
