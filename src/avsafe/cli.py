"""Command-line interface: `avsafe --help`."""

from __future__ import annotations

import textwrap
import time
from dataclasses import replace
from pathlib import Path

import click

from . import classify, fetch, ingest, sample, search, trends
from .config import Config, load_config
from .db import connect


@click.group()
@click.option("--config", "config_path", type=click.Path(path_type=Path), default=None,
              help="TOML config file (default: ./avsafe.toml if present).")
@click.option("--db", "db_path", type=click.Path(path_type=Path), default=None,
              help="SQLite database path (overrides config).")
@click.pass_context
def main(ctx: click.Context, config_path: Path | None, db_path: Path | None) -> None:
    """Aviation safety report explorer."""
    cfg = load_config(config_path)
    if db_path:
        cfg = replace(cfg, db_path=db_path)
    ctx.obj = cfg


def _conn(cfg: Config):
    return connect(cfg.db_path)


# ------------------------------------------------------------------ data


@main.command("demo-data")
@click.argument("out_dir", type=click.Path(path_type=Path), default=Path("data/sample"))
def demo_data(out_dir: Path) -> None:
    """Write synthetic NTSB and ASRS files shaped like the real exports."""
    sample.write_ntsb(out_dir / "ntsb")
    sample.write_asrs(out_dir / "asrs" / "asrs_export.csv")
    click.echo(f"Wrote {out_dir / 'ntsb'} and {out_dir / 'asrs' / 'asrs_export.csv'}")


@main.command("fetch-data")
@click.option("--url", default=fetch.DEFAULT_URL, show_default=True,
              help="Release folder holding avsafe.db.gz and cause_model.json.")
@click.option("--model-dir", type=click.Path(path_type=Path), default=None,
              help="Where to put the model metadata (default: the configured model_dir).")
@click.pass_obj
def fetch_data(cfg: Config, url: str, model_dir: Path | None) -> None:
    """Download a published data build (database + model metadata) for serving."""
    model_dir = model_dir or cfg.model_dir
    fetch.fetch_build(cfg.db_path, model_dir, url)
    click.echo(f"Downloaded {cfg.db_path} and {model_dir / classify.META_FILE}")


@main.group("ingest")
def ingest_group() -> None:
    """Load source data into the database (incremental and idempotent)."""


def _print_run(stats: ingest.RunStats) -> None:
    if stats.status == "skipped":
        click.echo(f"run {stats.run_id}: input unchanged since last load, skipped")
        return
    click.echo(f"run {stats.run_id}: read {stats.rows_read}, inserted {stats.inserted}, "
               f"updated {stats.updated}, unchanged {stats.unchanged}, rejected {stats.rejected}")


@ingest_group.command("ntsb")
@click.argument("directory", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.pass_obj
def ingest_ntsb(cfg: Config, directory: Path) -> None:
    """Load NTSB CSVs exported from avall.mdb (events, narratives, Findings, aircraft)."""
    _print_run(ingest.ingest_ntsb(_conn(cfg), directory, cfg))


@ingest_group.command("asrs")
@click.argument("csv_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.pass_obj
def ingest_asrs(cfg: Config, csv_file: Path) -> None:
    """Load one ASRS Database Online CSV export."""
    _print_run(ingest.ingest_asrs(_conn(cfg), csv_file, cfg))


@main.command()
@click.pass_obj
def stats(cfg: Config) -> None:
    """Show what's in the database."""
    conn = _conn(cfg)
    click.echo("Reports by source:")
    for r in conn.execute("SELECT source, COUNT(*) n, SUM(label IS NOT NULL) labeled, "
                          "MIN(event_date) first, MAX(event_date) last FROM reports GROUP BY source"):
        click.echo(f"  {r['source']:5} {r['n']:>8} reports, {r['labeled']:>8} labeled, "
                   f"{r['first']} to {r['last']}")
    click.echo("\nTop labels (NTSB):")
    for r in conn.execute("SELECT label, COUNT(*) n FROM reports WHERE label IS NOT NULL "
                          "GROUP BY label ORDER BY n DESC LIMIT 10"):
        click.echo(f"  {r['n']:>8}  {r['label']}")
    click.echo("\nRecent runs:")
    for r in conn.execute("SELECT * FROM ingest_runs ORDER BY run_id DESC LIMIT 5"):
        click.echo(f"  #{r['run_id']} {r['source']} {r['status']:8} {r['started_at']}  "
                   f"+{r['inserted']} ~{r['updated']} ={r['unchanged']} x{r['rejected']}")
    click.echo("\nReject reasons:")
    for r in conn.execute("SELECT reason, COUNT(*) n FROM rejects GROUP BY reason ORDER BY n DESC LIMIT 10"):
        click.echo(f"  {r['n']:>8}  {r['reason']}")


# ------------------------------------------------------------------ ML


@main.command()
@click.pass_obj
def train(cfg: Config) -> None:
    """Train the cause classifier on labeled NTSB narratives."""
    result = classify.train(_conn(cfg), cfg.model_dir, cfg.labels.min_examples_per_label)
    click.echo(f"model {result.model_version}: {result.n_train} train / {result.n_test} test "
               f"(newest events held out)")
    click.echo(f"accuracy {result.accuracy:.3f}   macro-F1 {result.macro_f1:.3f}\n")
    click.echo(result.report)


@main.command()
@click.option("--threshold", default=0.5, show_default=True,
              help="Predictions below this confidence are marked uncertain.")
@click.option("--source", default=None, help="Only classify this source (e.g. asrs).")
@click.pass_obj
def predict(cfg: Config, threshold: float, source: str | None) -> None:
    """Classify reports that have no ground-truth label (e.g. ASRS)."""
    n = classify.predict_unlabeled(_conn(cfg), cfg.model_dir, threshold, source)
    click.echo(f"classified {n} reports")


# ------------------------------------------------------------------ search & trends


@main.command("search")
@click.argument("query")
@click.option("-k", default=10, show_default=True)
@click.option("--source", default=None, help="Limit to one source.")
@click.option("--python", "use_python", is_flag=True, help="Use the pure-Python engine.")
@click.pass_obj
def search_cmd(cfg: Config, query: str, k: int, source: str | None, use_python: bool) -> None:
    """Full-text BM25 search over narratives, causes and aircraft."""
    conn = _conn(cfg)
    engine = search.make_engine(prefer_cpp=not use_python)
    t0 = time.perf_counter()
    n = len(search.build_index(conn, engine, source))
    t1 = time.perf_counter()
    hits = engine.search(query, k)
    t2 = time.perf_counter()
    kind = "Python" if isinstance(engine, search.PyBM25Index) else "C++"
    click.echo(f"[{kind}] indexed {n} reports in {t1 - t0:.2f}s, searched in {(t2 - t1) * 1000:.2f} ms\n")
    for rid, score in hits:
        row = conn.execute(
            "SELECT r.*, p.label AS pred, p.confidence FROM reports r "
            "LEFT JOIN predictions p ON p.report_id = r.report_id WHERE r.report_id = ? "
            "ORDER BY p.rowid DESC LIMIT 1", (rid,)).fetchone()
        cause = row["label"] or (f"predicted: {row['pred']} ({row['confidence']:.2f})" if row["pred"] else "-")
        click.echo(f"{score:6.2f}  {rid}  {row['event_date'] or '?'}  {row['aircraft'] or ''}")
        click.echo(f"        cause: {cause}")
        click.echo(textwrap.indent(textwrap.shorten(row["narrative"], 220), "        ") + "\n")


@main.command("trends")
@click.argument("label")
@click.option("--source", default="ntsb", show_default=True,
              help="ntsb uses ground-truth labels; other sources use model predictions.")
@click.option("--flagged-only", is_flag=True)
@click.option("--min-n", default=5, show_default=True, help="Skip months with fewer reports than this.")
@click.pass_obj
def trends_cmd(cfg: Config, label: str, source: str, flagged_only: bool, min_n: int) -> None:
    """Flag months where LABEL's share of reports exceeds its control limit."""
    conn = _conn(cfg)
    version = None
    if source != "ntsb":
        _, meta = classify.load_model(cfg.model_dir)
        version = meta["model_version"]
    points = trends.p_chart(conn, label, source, version, min_month_n=min_n)
    if not points:
        click.echo("No data for that label/source.")
        return
    click.echo(f"{'month':8} {'n':>5} {'count':>6} {'share':>7} {'UCL':>7}")
    for p in points:
        if flagged_only and not p.flagged:
            continue
        flag = "  <-- above limit" if p.flagged else ""
        click.echo(f"{p.month:8} {p.n:>5} {p.count:>6} {p.share:>7.1%} {p.ucl:>7.1%}{flag}")
    click.echo(f"\n{sum(p.flagged for p in points)} of {len(points)} months flagged")


if __name__ == "__main__":
    main()
