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
