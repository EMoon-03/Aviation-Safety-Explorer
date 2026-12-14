# Aviation Safety Explorer

Search and analyze aviation accident and incident reports from the NTSB and
NASA's Aviation Safety Reporting System (ASRS): find similar past events,
classify reports by cause, and flag cause categories that are rising.

**Live site: https://aviation-safety-explorer-emoon.vercel.app** (website on Vercel, API on Google Cloud Run)

![Search results for "carburetor icing partial loss of power"](docs/images/search.png)

Currently loaded: **28,279 NTSB accident reports (2008 to November 2026)**,
rebuilt monthly from the NTSB's public database by the
[Build data](.github/workflows/build-data.yml) workflow.

```
NTSB avall.mdb ──mdb-export──► CSVs ─┐
                                     ├─► incremental ingest ─► SQLite ─┬─► cause classifier (TF-IDF + logistic regression)
ASRS Database Online ──► CSV export ─┘    quality checks              ├─► BM25 search (C++ via pybind11, Python fallback)
                                          reject log                  └─► trend detection (p-chart control limits)
                                                                                  │
                                         Next.js site (static) ◄── FastAPI (read-only API)
```

## The website

Anyone can use it from a browser: search reports in plain language, filter by
source, cause, aircraft and years, open a report to read the full narrative and
see similar ones, and view a trend chart for any cause.

- Causes found by NTSB investigators have a solid blue outline; causes
  predicted by the model have a dashed magenta outline with the model's
  confidence (styled after solid and dashed airspace lines on FAA charts).
- The API is read-only (the database is opened in read-only mode), inputs are
  length-limited, and interactive docs are at `/api/docs`.
- Filters run inside the C++ engine: SQL picks the allowed reports, and the
  engine only scores those, with the same scores as an unfiltered search.
- One container serves both the API and the static site, so deployment is a
  single `gcloud run deploy` ([docs/deploy.md](docs/deploy.md)).

| Report with similar incidents | Cause trend with control limits |
|---|---|
| ![Report page](docs/images/report.png) | ![Trends page](docs/images/trends.png) |

| Home | Phone |
|---|---|
| ![Home page](docs/images/home.png) | ![Search on a phone](docs/images/mobile.png) |

## Results on the real data

From the latest data build (28,279 NTSB reports, 24,402 with an official cause):

| What | Result |
|---|---|
| Rows rejected by quality checks | 3,272, all with narratives under 40 characters |
| Cause classifier, 17 categories, newest 20% held out | accuracy 0.41, macro-F1 0.38 |
| Best-predicted causes | power plant (F1 0.65), physical environment (0.60), aircraft systems (0.55) |
| Hardest causes | pilot decisions vs. task performance, which overlap heavily in the narratives |
| Open investigations classified by the model | 3,877 |

The classifier is a baseline; [docs/trade_study.md](docs/trade_study.md) is
where stronger models get compared against it.

The trend chart drops the newest months until one has an official cause for at
least 80% of its reports. Without that, recent months look artificially low on
slow-to-investigate causes like engine failures, because simple cases close first.

## Quick start (synthetic sample data)

Requires Python 3.12+, a C++17 compiler and CMake.

```bash
pip install -e ".[web,dev]"      # builds the C++ extension
avsafe demo-data data/sample
avsafe ingest ntsb data/sample/ntsb
avsafe ingest asrs data/sample/asrs/asrs_export.csv
avsafe train
avsafe predict --source asrs
avsafe search "engine lost power oil pressure"
avsafe trends "Aircraft-Aircraft power plant" --flagged-only
avsafe stats
pytest
```

The sample data is generated from templates so the pipeline runs end to end.
Model scores on it are meaningless; see [docs/data_sources.md](docs/data_sources.md)
to load the real datasets.

## Commands

| Command | What it does |
|---|---|
| `avsafe ingest ntsb DIR` | Load NTSB CSVs exported from `avall.mdb` |
| `avsafe ingest asrs FILE` | Load one ASRS CSV export (run once per file) |
| `avsafe stats` | Counts, label distribution, recent runs, reject reasons |
| `avsafe train` | Train the cause classifier on labeled NTSB narratives |
| `avsafe predict` | Classify unlabeled reports (ASRS), marking low-confidence ones uncertain |
| `avsafe search QUERY` | BM25 search over narratives, causes and aircraft (`--python` for the reference engine) |
| `avsafe trends LABEL` | Monthly share of a cause with 3-sigma control limits |

Column names for both sources live in `avsafe/config.py` and can be
overridden in `avsafe.toml` (copy `avsafe.example.toml`).

## Design decisions

**Incremental, idempotent ingestion.** Each run hashes its input files and
skips input it has already loaded. Each report has a content hash, so a
monthly NTSB refresh only inserts new events and updates changed ones.
Changed reports lose their old predictions so they get reclassified. Every
run is recorded in `ingest_runs`.

**Rejected rows are logged, not dropped.** Rows that fail quality checks
(missing id, unparseable or future date, narrative too short, duplicate id)
go to the `rejects` table with a reason.

**Labels come from NTSB's own coding.** Each NTSB event's label is the first
finding cited in its probable cause, cut to the top levels of NTSB's finding
hierarchy (e.g. `Aircraft-Aircraft power plant`). The model then labels ASRS
reports, which have narratives but no NTSB cause codes.

**No label leakage.** The classifier reads only the narrative. NTSB's
probable-cause text names the cause, so it is stored for search but never
used as model input.

**Time-ordered evaluation.** The test set is the newest 20% of events, not
a random sample, because the model is used on reports newer than its
training data.

**Control charts for trends.** A month is flagged when a cause's share of
reports exceeds `p̄ + 3·sqrt(p̄(1-p̄)/n)`. Limits widen for months with few
reports, which keeps small months from raising false alarms.

**C++ where it pays off.** Search is the hot path, so the BM25 index is C++
behind a pybind11 binding. It releases the GIL while indexing and searching.
A pure-Python implementation with the same tokenizer, formula and
tie-breaking is kept as a fallback and as the reference: tests check that
both return identical rankings.

## Benchmark

`python benchmarks/bench_search.py --db deploy/data/avsafe.db` on the
28,279 real NTSB reports (10 queries, 5 repeats, 2-core machine):

| Engine | Index build | Median query |
|---|---|---|
| Python | 7.21 s | 11.8 ms |
| C++ | 2.47 s | 0.18 ms |

C++ is 64x faster per query and 2.9x faster to index.

## Layout

```
cpp/                 BM25 engine (bm25.hpp/.cpp) and pybind11 bindings
src/avsafe/          config, db schema, ingest, quality checks, classifier, search, trends, CLI, web API
web/                 Next.js frontend (static export)
deploy/              container entrypoint; put the real database in deploy/data
tests/               pytest suite (ingest, quality, classifier, trends, C++/Python parity, API, CLI)
benchmarks/          search benchmark
docs/                data source guide, deployment guide, trade study, screenshots
scripts/             NTSB table export (mdbtools)
```

## Roadmap

- Trade study: TF-IDF vs. sentence embeddings vs. an LLM classifier ([docs/trade_study.md](docs/trade_study.md))
- Engine-failure view linking power-plant findings to the turbofan RUL project
- Persist the search index instead of rebuilding it at startup
- Automatic redeploy after each monthly data build
- Leave "Not determined" findings out of training
