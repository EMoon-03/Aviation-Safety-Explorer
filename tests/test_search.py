import pytest

from avsafe import search

cpp = pytest.importorskip("avsafe._bm25", reason="C++ extension not built")

QUERIES = [
    "engine lost power",
    "landing gear failed to extend",
    "fuel exhaustion empty tanks",
    "crosswind gust runway",
    "CESSNA 172S",
    "nonexistentword",
    "the the the",
    "",
]


@pytest.fixture
def engines(loaded):
    py_engine, cpp_engine = search.PyBM25Index(), cpp.BM25Index()
    search.build_index(loaded, py_engine)
    search.build_index(loaded, cpp_engine)
    return py_engine, cpp_engine


@pytest.mark.parametrize("query", QUERIES)
def test_cpp_matches_python(engines, query):
    py_engine, cpp_engine = engines
    py_hits = py_engine.search(query, 20)
    cpp_hits = cpp_engine.search(query, 20)
    assert [i for i, _ in cpp_hits] == [i for i, _ in py_hits]
    for (_, a), (_, b) in zip(cpp_hits, py_hits):
        assert a == pytest.approx(b, rel=1e-12)


@pytest.mark.parametrize("text", [
    "Engine LOST power!! 737-800 at 10,000ft",
    "café naïve İstanbul",  # non-ASCII is a separator in both tokenizers
    "",
    "   ---   ",
])
def test_tokenizers_agree(text):
    assert cpp.tokenize(text) == search.tokenize(text)


def test_relevant_doc_ranks_first():
    for engine in (search.PyBM25Index(), cpp.BM25Index()):
        engine.add_many(["a", "b", "c"], [
            "the landing gear failed to extend",
            "the engine lost oil pressure and power",
            "routine flight with no events",
        ])
        assert engine.search("oil pressure", 3)[0][0] == "b"
        assert engine.search("", 3) == []
        assert engine.search("gear", 0) == []
        assert len(engine) == 3


def test_empty_index_and_bad_params():
    assert cpp.BM25Index().search("anything", 5) == []
    with pytest.raises(ValueError):
        cpp.BM25Index(k1=-1)
    with pytest.raises(ValueError):
        search.PyBM25Index(b=2)
    with pytest.raises(ValueError):
        cpp.BM25Index().add_many(["a"], [])
    with pytest.raises(ValueError):
        cpp.BM25Index().search_masked("x", 5, [True])


@pytest.mark.parametrize("query", QUERIES[:5])
def test_masked_search_matches_python_and_filters(engines, loaded, query):
    py_engine, cpp_engine = engines
    ids = py_engine.ids
    asrs_only = [i.startswith("asrs:") for i in ids]
    py_hits = py_engine.search_masked(query, 15, asrs_only)
    cpp_hits = cpp_engine.search_masked(query, 15, asrs_only)
    assert [i for i, _ in cpp_hits] == [i for i, _ in py_hits]
    assert all(i.startswith("asrs:") for i, _ in cpp_hits)
    # Filtering hides documents but must not change the scores of the ones that remain.
    full = dict(cpp_engine.search(query, len(ids)))
    for rid, score in cpp_hits:
        assert score == pytest.approx(full[rid], rel=1e-12)
