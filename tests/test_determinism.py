"""Determinism guarantees: same repo bytes -> byte-identical pack."""

import pytest

from repolens import pack_repo, render
from repolens.formats import to_json, to_markdown, to_text, to_xml
from .conftest import write_file


def test_digest_stable(sample_repo):
    assert pack_repo(sample_repo).digest == pack_repo(sample_repo).digest


@pytest.mark.parametrize("fmt", ["text", "json", "markdown", "xml"])
def test_byte_identical_across_runs(sample_repo, fmt):
    a = render(pack_repo(sample_repo, budget=2000, query="server"), fmt)
    b = render(pack_repo(sample_repo, budget=2000, query="server"), fmt)
    assert a == b
    assert a.encode("utf-8") == b.encode("utf-8")


def test_byte_identical_full_pack(sample_repo):
    a = to_text(pack_repo(sample_repo))
    b = to_text(pack_repo(sample_repo))
    assert a.encode("utf-8") == b.encode("utf-8")


def test_same_content_different_dir_same_digest(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    for base in (a, b):
        base.mkdir()
        write_file(str(base), "x.py", "def f():\n    return 1\n")
        write_file(str(base), "y.py", "def g():\n    return 2\n")
    assert pack_repo(str(a)).digest == pack_repo(str(b)).digest


def test_different_content_different_digest(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    write_file(str(a), "x.py", "def f(): return 1\n")
    write_file(str(b), "x.py", "def f(): return 2\n")
    assert pack_repo(str(a)).digest != pack_repo(str(b)).digest


@pytest.mark.parametrize("budget", [100, 500, 1000, None])
def test_deterministic_across_budgets(sample_repo, budget):
    a = to_text(pack_repo(sample_repo, budget=budget))
    b = to_text(pack_repo(sample_repo, budget=budget))
    assert a == b


@pytest.mark.parametrize("query", [None, "server", "calculator", "database pool"])
def test_deterministic_across_queries(sample_repo, query):
    a = to_json(pack_repo(sample_repo, query=query, budget=1500))
    b = to_json(pack_repo(sample_repo, query=query, budget=1500))
    assert a == b


@pytest.mark.parametrize("tok", ["heuristic", "char"])
def test_deterministic_across_tokenizers(sample_repo, tok):
    a = to_text(pack_repo(sample_repo, tokenizer_name=tok, budget=800))
    b = to_text(pack_repo(sample_repo, tokenizer_name=tok, budget=800))
    assert a == b


def test_file_creation_order_irrelevant(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    # create in different order
    write_file(str(a), "1.py", "x=1\n")
    write_file(str(a), "2.py", "y=2\n")
    write_file(str(b), "2.py", "y=2\n")
    write_file(str(b), "1.py", "x=1\n")
    assert pack_repo(str(a)).digest == pack_repo(str(b)).digest


def test_provenance_order_is_path_sorted(sample_repo):
    pack = pack_repo(sample_repo)
    paths = [r.path for r in pack.manifest.rows]
    assert paths == sorted(paths)


@pytest.mark.parametrize("run", range(5))
def test_repeated_runs_identical(tiny_repo, run):
    baseline = to_json(pack_repo(tiny_repo))
    assert to_json(pack_repo(tiny_repo)) == baseline
