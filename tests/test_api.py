import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from avsafe import classify  # noqa: E402
from avsafe.api import create_app  # noqa: E402


@pytest.fixture
def client(loaded, cfg, tmp_path):
    classify.train(loaded, cfg.model_dir, 20)
    classify.predict_unlabeled(loaded, cfg.model_dir, source="asrs")
    loaded.close()
    app = create_app(db_path=cfg.db_path, model_dir=cfg.model_dir, web_dir=tmp_path / "no-web", demo=True)
    with TestClient(app) as c:
        yield c


def test_meta(client):
    m = client.get("/api/meta").json()
    assert m["demo"] is True
    assert m["reports"] == {"ntsb": 600, "asrs": 150}
    assert m["model"]["model_version"].startswith("tfidf-logreg-")


def test_causes_count_official_and_predicted(client):
    causes = client.get("/api/causes").json()
    assert sum(c["official"] for c in causes) == 600
    assert sum(c["predicted"] for c in causes) == 150


def test_search_ranks_and_returns_causes(client):
    r = client.get("/api/search", params={"q": "crankshaft fracture oil pressure", "limit": 5}).json()
    assert len(r["results"]) == 5
    top = r["results"][0]
    assert top["cause"] == "Aircraft-Aircraft power plant"
    scores = [x["score"] for x in r["results"]]
    assert scores == sorted(scores, reverse=True)


def test_search_filters(client):
    r = client.get("/api/search", params={"q": "landing gear", "source": "asrs", "limit": 10}).json()
    assert r["results"] and all(x["source"] == "asrs" for x in r["results"])
    assert all(x["cause_kind"] == "predicted" for x in r["results"])

    cause = "Environmental issues-Conditions/weather/phenomena"
    r = client.get("/api/search", params={"q": "gust icing fog", "cause": cause, "year_from": 2020,
                                          "year_to": 2021}).json()
    assert r["results"]
    for x in r["results"]:
        assert x["cause"] == cause and "2020" <= x["event_date"][:4] <= "2021"

    r = client.get("/api/search", params={"q": "engine", "aircraft": "cirrus"}).json()
    assert r["results"] and all("CIRRUS" in x["aircraft"] for x in r["results"])


def test_browse_and_pagination(client):
    first = client.get("/api/search", params={"limit": 10}).json()
    second = client.get("/api/search", params={"limit": 10, "offset": 10}).json()
    assert first["has_more"] and len(first["results"]) == 10
    dates = [x["event_date"] for x in first["results"] + second["results"]]
    assert dates == sorted(dates, reverse=True)
    ids = {x["report_id"] for x in first["results"]} & {x["report_id"] for x in second["results"]}
    assert not ids


def test_report_detail_and_similar(client):
    rid = client.get("/api/search", params={"q": "fuel exhaustion"}).json()["results"][0]["report_id"]
    d = client.get(f"/api/reports/{rid}").json()
    assert d["narrative"] and len(d["similar"]) == 5
    assert rid not in {s["report_id"] for s in d["similar"]}
    assert client.get("/api/reports/ntsb:nope").status_code == 404


def test_trends(client):
    t = client.get("/api/trends", params={"cause": "Aircraft-Aircraft power plant"}).json()
    flagged = {p["month"] for p in t["points"] if p["flagged"]}
    assert {"2023-06", "2023-07", "2023-08"} <= flagged
    assert 0 < t["baseline"] < 1


def test_input_limits(client):
    assert client.get("/api/search", params={"q": "x" * 301}).status_code == 422
    assert client.get("/api/search", params={"limit": 500}).status_code == 422
    assert client.get("/api/search", params={"source": "faa"}).status_code == 422


def test_trailing_slash_is_accepted_without_redirect(client):
    for path in ["/api/meta/", "/api/search/?q=engine", "/api/causes/"]:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 200, (path, r.status_code)
