"""Download a published data build (database + model metadata) for the web server.

The Build data workflow publishes `avsafe.db.gz` and `cause_model.json` to the
repo's `data-latest` release. A server only needs those two files: predictions
are already in the database, so the 100 MB fitted model isn't downloaded.
"""

from __future__ import annotations

import gzip
import shutil
import urllib.request
from pathlib import Path

from .classify import META_FILE

DEFAULT_URL = "https://github.com/EMoon-03/Aviation-Safety-Explorer/releases/download/data-latest"


def _download(url: str, dest: Path, gunzip: bool = False) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "avsafe"})
    with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:
        src = gzip.GzipFile(fileobj=resp) if gunzip else resp
        shutil.copyfileobj(src, out, length=1 << 20)
    tmp.replace(dest)  # atomic: a half-downloaded file never looks complete


def fetch_build(db_path: Path, model_dir: Path, base_url: str = DEFAULT_URL) -> None:
    base = base_url.rstrip("/")
    _download(f"{base}/avsafe.db.gz", db_path, gunzip=True)
    _download(f"{base}/{META_FILE}", model_dir / META_FILE)
