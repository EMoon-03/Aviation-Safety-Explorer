from click.testing import CliRunner

from avsafe.cli import main


def test_cli_end_to_end(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # models default to ./models
    runner = CliRunner()
    db = str(tmp_path / "cli.db")
    data = tmp_path / "data"

    def run(*args):
        result = runner.invoke(main, ["--db", db, *args], catch_exceptions=False)
        assert result.exit_code == 0, result.output
        return result.output

    run("demo-data", str(data))
    assert "inserted 600" in run("ingest", "ntsb", str(data / "ntsb"))
    assert "skipped" in run("ingest", "ntsb", str(data / "ntsb"))
    assert "inserted 150" in run("ingest", "asrs", str(data / "asrs" / "asrs_export.csv"))
    assert "ntsb" in run("stats")
    assert "macro-F1" in run("train")
    assert "classified 150" in run("predict")
    assert "engine" in run("search", "engine lost power", "-k", "2").lower()
    assert "above limit" in run("trends", "Aircraft-Aircraft power plant", "--flagged-only")


def test_fetch_data_downloads_build(tmp_path, monkeypatch):
    """fetch-data gunzips the database and saves model metadata, from any URL."""
    import gzip
    import http.server
    import threading

    src = tmp_path / "release"
    src.mkdir()
    (src / "avsafe.db.gz").write_bytes(gzip.compress(b"SQLite format 3\x00fake"))
    (src / "cause_model.json").write_text('{"model_version": "x"}')
    handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=str(src), **k)  # noqa: E731
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        result = CliRunner().invoke(main, ["--db", str(tmp_path / "out.db"), "fetch-data",
                                           "--url", url, "--model-dir", str(tmp_path / "m")])
        assert result.exit_code == 0, result.output
        assert (tmp_path / "out.db").read_bytes().startswith(b"SQLite format 3")
        assert (tmp_path / "m" / "cause_model.json").exists()
        assert not list(tmp_path.glob("*.part"))
    finally:
        server.shutdown()
