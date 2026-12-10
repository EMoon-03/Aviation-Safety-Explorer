from pathlib import Path

import pytest

from avsafe import ingest, sample
from avsafe.config import Config
from avsafe.db import connect


@pytest.fixture(scope="session")
def sample_dir(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("sample")
    sample.write_ntsb(d / "ntsb")
    sample.write_asrs(d / "asrs.csv")
    return d


@pytest.fixture
def cfg(tmp_path) -> Config:
    return Config(db_path=tmp_path / "test.db", model_dir=tmp_path / "models")


@pytest.fixture
def loaded(cfg, sample_dir):
    """A database with the sample NTSB and ASRS data ingested."""
    conn = connect(cfg.db_path)
    ingest.ingest_ntsb(conn, sample_dir / "ntsb", cfg)
    ingest.ingest_asrs(conn, sample_dir / "asrs.csv", cfg)
    return conn
