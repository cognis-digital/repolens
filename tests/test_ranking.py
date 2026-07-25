"""Tests for BM25 relevance ranking."""

import pytest

from repolens.ranking import BM25, embedding_rank, rank_documents, tokenize


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Hello World", ["hello", "world"]),
        ("foo_bar baz", ["foo_bar", "baz"]),
        ("a.b.c", ["a", "b", "c"]),
        ("", []),
        ("CamelCase123", ["camelcase123"]),
        ("x+y=z", ["x", "y", "z"]),
    ],
)
def test_tokenize(text, expected):
    assert tokenize(text) == expected


DOCS = [
    "the quick brown fox",
    "the lazy dog sleeps",
    "quick foxes are quick and clever",
    "database connection pool settings",
]


def test_rank_returns_all_docs():
    result = rank_documents("quick", DOCS)
    assert len(result) == len(DOCS)


def test_rank_relevant_doc_first():
    result = rank_documents("quick fox", DOCS)
    top_index = result[0][0]
    assert top_index in (0, 2)


def test_rank_scores_descending():
    result = rank_documents("quick", DOCS)
    scores = [s for _, s in result]
    assert scores == sorted(scores, reverse=True)


def test_irrelevant_query_zero_scores():
    result = rank_documents("nonexistentterm", DOCS)
    assert all(s == 0.0 for _, s in result)


def test_deterministic_ranking():
    a = rank_documents("quick fox", DOCS)
    b = rank_documents("quick fox", DOCS)
    assert a == b


def test_tie_broken_by_index():
    docs = ["same words here", "same words here", "same words here"]
    result = rank_documents("same words", docs)
    indices = [i for i, _ in result]
    assert indices == [0, 1, 2]


def test_empty_corpus():
    bm = BM25([])
    assert bm.rank("anything") == []


def test_term_frequency_saturation():
    bm = BM25([tokenize(d) for d in DOCS])
    q = tokenize("quick")
    # doc 2 has "quick" twice, doc 0 once
    assert bm.score(q, 2) > bm.score(q, 0)


@pytest.mark.parametrize("k1", [0.5, 1.2, 1.5, 2.0])
def test_various_k1(k1):
    bm = BM25([tokenize(d) for d in DOCS], k1=k1)
    result = bm.rank("quick")
    assert len(result) == len(DOCS)


@pytest.mark.parametrize("b", [0.0, 0.25, 0.75, 1.0])
def test_various_b(b):
    bm = BM25([tokenize(d) for d in DOCS], b=b)
    result = bm.rank("dog")
    assert result[0][0] == 1


def test_idf_positive_for_rare_term():
    bm = BM25([tokenize(d) for d in DOCS])
    assert bm.idf("database") > 0


def test_idf_nonnegative_for_common_term():
    bm = BM25([["x"], ["x"], ["x"]])
    assert bm.idf("x") >= 0


def test_longer_relevant_over_short_irrelevant():
    result = rank_documents("database", DOCS)
    assert result[0][0] == 3


def test_score_zero_when_avgdl_zero():
    bm = BM25([[], [], []])
    assert bm.score(["x"], 0) == 0.0


def test_embedding_rank_requires_model():
    with pytest.raises(NotImplementedError):
        embedding_rank("q", DOCS)


@pytest.mark.parametrize("query", ["quick", "dog", "database", "fox clever"])
def test_rank_stable_length(query):
    assert len(rank_documents(query, DOCS)) == 4


def test_multi_term_query():
    result = rank_documents("quick clever foxes", DOCS)
    assert result[0][0] == 2
