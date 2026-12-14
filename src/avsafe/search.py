"""BM25 search over reports: the C++ engine when built, with a pure-Python reference.

The Python class exists for two reasons: it is the fallback when the C++
extension isn't compiled, and it is the baseline the tests and benchmark
compare against (same tokenizer, same formula, same tie-breaking).
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter
from typing import Protocol

_TOKEN = re.compile(r"[A-Za-z0-9]+")


def tokenize(text: str) -> list[str]:
    # ASCII-only on purpose: matches the C++ tokenizer byte for byte.
    return [t.lower() for t in _TOKEN.findall(text)]


class SearchEngine(Protocol):
    def add(self, id: str, text: str) -> None: ...
    def add_many(self, ids: list[str], texts: list[str]) -> None: ...
    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]: ...
    def search_masked(self, query: str, k: int, allowed: list[bool]) -> list[tuple[str, float]]: ...
    def compact(self) -> None: ...
    def __len__(self) -> int: ...


class PyBM25Index:
    def __init__(self, k1: float = 1.2, b: float = 0.75) -> None:
        if k1 < 0 or not 0 <= b <= 1:
            raise ValueError("k1 must be >= 0 and b in [0, 1]")
        self.k1, self.b = k1, b
        self.ids: list[str] = []
        self.doc_len: list[int] = []
        self.total_len = 0
        self.postings: dict[str, list[tuple[int, int]]] = {}

    def add(self, id: str, text: str) -> None:
        doc = len(self.ids)
        tokens = tokenize(text)
        for term, tf in Counter(tokens).items():
            self.postings.setdefault(term, []).append((doc, tf))
        self.ids.append(id)
        self.doc_len.append(len(tokens))
        self.total_len += len(tokens)

    def add_many(self, ids: list[str], texts: list[str]) -> None:
        if len(ids) != len(texts):
            raise ValueError("ids and texts must have the same length")
        for i, t in zip(ids, texts):
            self.add(i, t)

    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        return self._search(query, k, None)

    def search_masked(self, query: str, k: int, allowed: list[bool]) -> list[tuple[str, float]]:
        if len(allowed) != len(self.ids):
            raise ValueError("mask length must equal the number of documents")
        return self._search(query, k, allowed)

    def _search(self, query: str, k: int, allowed: list[bool] | None) -> list[tuple[str, float]]:
        n = len(self.ids)
        if n == 0 or k == 0:
            return []
        avgdl = self.total_len / n
        scores: dict[int, float] = {}
        for term in dict.fromkeys(tokenize(query)):  # distinct terms, order kept
            plist = self.postings.get(term)
            if not plist:
                continue
            df = len(plist)
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            for doc, tf in plist:
                if allowed is not None and not allowed[doc]:
                    continue
                norm = self.k1 * (1 - self.b + self.b * self.doc_len[doc] / avgdl)
                scores[doc] = scores.get(doc, 0.0) + idf * tf * (self.k1 + 1) / (tf + norm)
        top = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
        return [(self.ids[doc], score) for doc, score in top]

    def compact(self) -> None:
        pass  # Python lists have no reserve to release; kept for API parity with C++.

    def __len__(self) -> int:
        return len(self.ids)


def cpp_available() -> bool:
    try:
        from . import _bm25  # noqa: F401
    except ImportError:
        return False
    return True


def make_engine(prefer_cpp: bool = True, k1: float = 1.2, b: float = 0.75) -> SearchEngine:
    if prefer_cpp and cpp_available():
        from . import _bm25
        return _bm25.BM25Index(k1, b)
    return PyBM25Index(k1, b)


def build_index(conn: sqlite3.Connection, engine: SearchEngine, source: str | None = None,
                batch: int = 2000) -> list[str]:
    """Index reports in rowid order and return their ids in insertion order.

    Rows are streamed in batches so the full text of every report is never held
    in Python memory at once; only the index keeps what it needs.
    """
    sql = "SELECT report_id, narrative, synopsis, aircraft FROM reports"
    params: tuple = ()
    if source:
        sql += " WHERE source = ?"
        params = (source,)
    sql += " ORDER BY rowid"
    all_ids: list[str] = []
    cur = conn.execute(sql, params)
    while rows := cur.fetchmany(batch):
        ids = [r["report_id"] for r in rows]
        texts = [" ".join(filter(None, (r["narrative"], r["synopsis"], r["aircraft"]))) for r in rows]
        engine.add_many(ids, texts)
        all_ids.extend(ids)
    engine.compact()
    _release_freed_memory()
    return all_ids


def _release_freed_memory() -> None:
    """Ask glibc to hand freed heap pages back to the OS (no-op elsewhere)."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass
