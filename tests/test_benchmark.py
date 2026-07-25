"""Tests for the benchmark harness."""

import pytest

from repolens.benchmark import format_report, naive_find_cat, run_benchmark


def test_naive_find_cat_returns_text(sample_repo):
    text, secs = naive_find_cat(sample_repo)
    assert isinstance(text, str)
    assert secs >= 0


def test_naive_excludes_binary(sample_repo):
    text, _ = naive_find_cat(sample_repo)
    assert "data.bin" not in text  # binary skipped


def test_naive_includes_source(sample_repo):
    text, _ = naive_find_cat(sample_repo)
    assert "src/mod.py" in text


def test_run_benchmark_structure(sample_repo):
    report = run_benchmark(sample_repo, budget=1000)
    assert "baseline" in report
    assert "repolens" in report
    assert "ratios" in report


@pytest.mark.parametrize("key", ["bytes", "tokens", "wall_seconds"])
def test_baseline_metrics(sample_repo, key):
    report = run_benchmark(sample_repo, budget=1000)
    assert key in report["baseline"]
    assert report["baseline"][key] >= 0


@pytest.mark.parametrize("key", ["bytes", "tokens", "wall_seconds", "files_included", "files_read", "digest"])
def test_repolens_metrics(sample_repo, key):
    report = run_benchmark(sample_repo, budget=1000)
    assert key in report["repolens"]


def test_budget_reduces_tokens(sample_repo):
    report = run_benchmark(sample_repo, budget=500)
    assert report["repolens"]["tokens"] <= report["baseline"]["tokens"]


def test_ratios_present(sample_repo):
    report = run_benchmark(sample_repo, budget=1000)
    assert report["ratios"]["bytes"] is not None
    assert report["ratios"]["tokens"] is not None


def test_format_report_string(sample_repo):
    report = run_benchmark(sample_repo, budget=1000)
    out = format_report(report)
    assert "repolens benchmark" in out
    assert "bytes" in out
    assert "tokens" in out


def test_benchmark_with_query(sample_repo):
    report = run_benchmark(sample_repo, budget=800, query="server")
    assert report["query"] == "server"


@pytest.mark.parametrize("tok", ["heuristic", "char"])
def test_benchmark_tokenizers(sample_repo, tok):
    report = run_benchmark(sample_repo, budget=1000, tokenizer_name=tok)
    assert report["tokenizer"] == tok


def test_benchmark_deterministic_digest(sample_repo):
    a = run_benchmark(sample_repo, budget=1000)
    b = run_benchmark(sample_repo, budget=1000)
    assert a["repolens"]["digest"] == b["repolens"]["digest"]


def test_benchmark_empty_repo(tmp_path):
    report = run_benchmark(str(tmp_path))
    assert report["baseline"]["bytes"] == 0
    assert report["repolens"]["files_read"] == 0
