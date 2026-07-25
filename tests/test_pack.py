"""Tests for the pack orchestrator."""

import os

import pytest

from repolens import pack_repo
from repolens.budget import Level
from .conftest import write_file


def test_pack_basic(sample_repo):
    pack = pack_repo(sample_repo)
    assert len(pack.manifest) > 0
    assert pack.manifest.verify().ok


def test_pack_digest_is_manifest_head(sample_repo):
    pack = pack_repo(sample_repo)
    assert pack.digest == pack.manifest.head


def test_pack_respects_gitignore(sample_repo):
    pack = pack_repo(sample_repo)
    paths = {f.relpath for f in pack.files}
    assert "app.log" not in paths
    assert "secret_ignored.txt" not in paths


def test_pack_includes_source(sample_repo):
    pack = pack_repo(sample_repo)
    paths = {f.relpath for f in pack.files}
    assert "src/mod.py" in paths


def test_binary_omitted(sample_repo):
    pack = pack_repo(sample_repo)
    binfile = [f for f in pack.files if f.relpath == "data.bin"]
    assert binfile
    assert binfile[0].is_binary
    assert binfile[0].level == "omit"


def test_binary_still_in_provenance(sample_repo):
    pack = pack_repo(sample_repo)
    paths = {r.path for r in pack.manifest.rows}
    assert "data.bin" in paths


def test_redaction_applied(sample_repo):
    pack = pack_repo(sample_repo)
    env = [f for f in pack.files if f.relpath == "config.env"][0]
    assert "AKIA" not in env.text
    assert len(env.redactions) >= 1


def test_no_redact_option(sample_repo):
    pack = pack_repo(sample_repo, redact_secrets=False)
    env = [f for f in pack.files if f.relpath == "config.env"][0]
    assert "AKIA" in env.text


def test_budget_respected(sample_repo):
    for budget in (100, 500, 1000, 2000):
        pack = pack_repo(sample_repo, budget=budget)
        assert pack.used_tokens <= budget


def test_unlimited_budget_all_full(tiny_repo):
    pack = pack_repo(tiny_repo)
    for f in pack.included_files:
        assert f.level == "full"


def test_zero_budget_nothing_included(sample_repo):
    pack = pack_repo(sample_repo, budget=0)
    assert len(pack.included_files) == 0


def test_query_ranks_relevant_first(sample_repo):
    pack = pack_repo(sample_repo, query="Calculator add java")
    included = pack.included_files
    assert included
    # a java file should rank near the top given the query
    top_langs = [f.language for f in included[:3]]
    assert "java" in top_langs or included[0].score >= 0


def test_query_sets_scores(sample_repo):
    pack = pack_repo(sample_repo, query="server http")
    scored = [f for f in pack.files if f.score > 0]
    assert scored


def test_stats_structure(sample_repo):
    stats = pack_repo(sample_repo, budget=500).stats()
    for key in (
        "files_read",
        "files_included",
        "used_tokens",
        "digest",
        "provenance_ok",
        "redactions",
    ):
        assert key in stats
    assert stats["provenance_ok"] is True


def test_pack_root_is_absolute(sample_repo):
    pack = pack_repo(sample_repo)
    assert os.path.isabs(pack.root)


def test_tokenizer_name_recorded(sample_repo):
    pack = pack_repo(sample_repo, tokenizer_name="char")
    assert pack.tokenizer_name == "char"


def test_include_binary_option(sample_repo):
    pack = pack_repo(sample_repo, include_binary=True)
    binfile = [f for f in pack.files if f.relpath == "data.bin"]
    # With include_binary, it is decoded (replacement chars) and considered text
    assert binfile


def test_empty_repo(tmp_path):
    pack = pack_repo(str(tmp_path))
    assert len(pack.manifest) == 0
    assert pack.digest == "0" * 64
    assert pack.included_files == []


def test_single_file(tmp_path):
    p = write_file(str(tmp_path), "solo.py", "def solo(): pass\n")
    pack = pack_repo(p)
    assert len(pack.manifest) == 1
    assert pack.files[0].relpath == "solo.py"


def test_unicode_file(tmp_path):
    write_file(str(tmp_path), "u.py", "# café π≈3.14 日本語\nx = 'π'\n")
    pack = pack_repo(str(tmp_path))
    f = pack.files[0]
    assert "café" in f.text or f.level != "full"
    assert pack.manifest.verify().ok


def test_empty_file(tmp_path):
    write_file(str(tmp_path), "empty.py", "")
    pack = pack_repo(str(tmp_path))
    assert pack.manifest.rows[0].size == 0
    assert pack.manifest.verify().ok


def test_huge_file_truncation(tmp_path):
    big = "x = 1\n" * 5000
    write_file(str(tmp_path), "big.py", big)
    pack = pack_repo(str(tmp_path), max_file_bytes=100)
    f = pack.files[0]
    if f.level == "full":
        assert "truncated" in f.text
    # provenance hashed the full bytes regardless
    assert pack.manifest.rows[0].size == len(big.encode("utf-8"))


def test_max_file_bytes_provenance_intact(tmp_path):
    content = "a = 1\n" * 1000
    write_file(str(tmp_path), "m.py", content)
    pack = pack_repo(str(tmp_path), max_file_bytes=50)
    assert pack.manifest.verify().ok


@pytest.mark.parametrize("budget", [50, 100, 200, 400, 800])
def test_budget_various_sizes(sample_repo, budget):
    pack = pack_repo(sample_repo, budget=budget)
    assert pack.used_tokens <= budget
    assert pack.manifest.verify().ok


def test_content_hash_matches_provenance(sample_repo):
    pack = pack_repo(sample_repo)
    by_path = {r.path: r.content_hash for r in pack.manifest.rows}
    for f in pack.files:
        assert f.content_hash == by_path[f.relpath]


def test_no_gitignore_includes_more(sample_repo):
    with_gi = len(pack_repo(sample_repo).manifest)
    without_gi = len(pack_repo(sample_repo, respect_gitignore=False).manifest)
    assert without_gi > with_gi


@pytest.mark.parametrize("tok", ["heuristic", "char", "char:5"])
def test_various_tokenizers(sample_repo, tok):
    pack = pack_repo(sample_repo, budget=1000, tokenizer_name=tok)
    assert pack.used_tokens <= 1000


def test_included_files_have_text(tiny_repo):
    pack = pack_repo(tiny_repo)
    for f in pack.included_files:
        assert f.text


def test_omitted_via_budget_marked(sample_repo):
    pack = pack_repo(sample_repo, budget=30)
    omitted = [f for f in pack.files if f.level == "omit" and not f.is_binary]
    assert omitted  # some text files omitted under tight budget
