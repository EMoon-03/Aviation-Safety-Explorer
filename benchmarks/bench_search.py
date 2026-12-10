"""Compare the C++ and pure-Python BM25 engines on indexing and query speed.

    python benchmarks/bench_search.py                 # synthetic corpus
    python benchmarks/bench_search.py --db avsafe.db  # your real ingested reports

Report numbers from a run on real data, not the synthetic corpus.
"""

from __future__ import annotations

import argparse
import random
import statistics
import time

from avsafe import search
from avsafe.sample import CAUSES, FILLER


def synthetic_corpus(n: int, seed: int = 3) -> tuple[list[str], list[str]]:
    rng = random.Random(seed)
    phrases = [p for c in CAUSES.values() for p in c["phrases"]] + FILLER
    ids = [f"doc{i}" for i in range(n)]
    texts = [" ".join(rng.choices(phrases, k=rng.randint(4, 12))) for _ in range(n)]
    return ids, texts


def db_corpus(path: str) -> tuple[list[str], list[str]]:
    from avsafe.db import connect
    conn = connect(path)
    rows = conn.execute("SELECT report_id, narrative, synopsis, aircraft FROM reports").fetchall()
    return ([r["report_id"] for r in rows],
            [" ".join(filter(None, (r["narrative"], r["synopsis"], r["aircraft"]))) for r in rows])


QUERIES = [
    "engine lost power", "oil pressure dropped", "landing gear failed to extend",
    "fuel exhaustion", "structural icing in cloud", "crosswind gust runway excursion",
    "hydraulic pressure brakes", "stalled on approach", "turbine blade fracture",
    "density altitude climb performance",
]


def bench(name: str, engine, ids, texts, repeats: int) -> tuple[float, float]:
    t0 = time.perf_counter()
    engine.add_many(ids, texts)
    build = time.perf_counter() - t0
    times = []
    for _ in range(repeats):
        for q in QUERIES:
            t = time.perf_counter()
            engine.search(q, 10)
            times.append(time.perf_counter() - t)
    median_ms = statistics.median(times) * 1000
    print(f"{name:7} index {build:7.3f}s   median query {median_ms:8.3f} ms")
    return build, median_ms


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", type=int, default=50_000)
    ap.add_argument("--db", default=None)
    ap.add_argument("--repeats", type=int, default=5)
    args = ap.parse_args()

    ids, texts = db_corpus(args.db) if args.db else synthetic_corpus(args.docs)
    print(f"{len(ids):,} documents, {len(QUERIES)} queries x {args.repeats} repeats\n")
    py_build, py_q = bench("Python", search.PyBM25Index(), ids, texts, args.repeats)
    if not search.cpp_available():
        print("C++ extension not built; skipping.")
        return
    from avsafe import _bm25
    cpp_build, cpp_q = bench("C++", _bm25.BM25Index(), ids, texts, args.repeats)
    print(f"\nspeedup: indexing {py_build / cpp_build:.1f}x, queries {py_q / cpp_q:.1f}x")


if __name__ == "__main__":
    main()
