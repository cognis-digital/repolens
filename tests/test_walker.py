"""Tests for the repository walker and binary detection."""

import os

import pytest

from repolens.walker import DiscoveredFile, Walker, is_binary_bytes, to_posix
from .conftest import write_file


@pytest.mark.parametrize(
    "data,binary",
    [
        (b"", False),
        (b"hello world", False),
        (b"def foo(): pass\n", False),
        (b"\x00", True),
        (b"abc\x00def", True),
        (b"\xff\xfe\x00\x00", True),
        ("café".encode("utf-8"), False),
        ("π≈3".encode("utf-8"), False),
        (b"\xff\xfe not utf8 \xff", True),
    ],
)
def test_is_binary_bytes(data, binary):
    assert is_binary_bytes(data) is binary


def test_to_posix_normalizes():
    assert to_posix("a\\b\\c") == "a/b/c"
    assert to_posix("a/b") == "a/b"


def test_discover_sorted(sample_repo):
    files = Walker(sample_repo).discover()
    rels = [f.relpath for f in files]
    assert rels == sorted(rels)


def test_discover_returns_discovered_file(sample_repo):
    files = Walker(sample_repo).discover()
    assert all(isinstance(f, DiscoveredFile) for f in files)


def test_gitignore_prunes(sample_repo):
    rels = [f.relpath for f in Walker(sample_repo).discover()]
    assert "app.log" not in rels
    assert "secret_ignored.txt" not in rels
    assert not any(r.startswith("build/") for r in rels)


def test_gitignore_keeps_source(sample_repo):
    rels = [f.relpath for f in Walker(sample_repo).discover()]
    assert "src/mod.py" in rels
    assert "pkg/server.go" in rels


def test_no_gitignore_includes_ignored(sample_repo):
    rels = [f.relpath for f in Walker(sample_repo, respect_gitignore=False).discover()]
    assert "app.log" in rels
    assert "build/artifact.txt" in rels


def test_git_dir_always_pruned(tmp_path):
    base = str(tmp_path)
    write_file(base, ".git/config", "[core]\n")
    write_file(base, "keep.py", "x=1\n")
    rels = [f.relpath for f in Walker(base, respect_gitignore=False).discover()]
    assert "keep.py" in rels
    assert not any(r.startswith(".git/") for r in rels)


def test_binary_file_discovered(sample_repo):
    rels = [f.relpath for f in Walker(sample_repo).discover()]
    assert "data.bin" in rels  # discovery includes it; packing omits it


def test_single_file_target(tmp_path):
    p = write_file(str(tmp_path), "solo.py", "x = 1\n")
    files = Walker(p).discover()
    assert len(files) == 1
    assert files[0].relpath == "solo.py"


def test_sizes_reported(tiny_repo):
    files = Walker(tiny_repo).discover()
    for f in files:
        assert f.size == os.path.getsize(f.abspath)


def test_deterministic_discovery(sample_repo):
    a = [f.relpath for f in Walker(sample_repo).discover()]
    b = [f.relpath for f in Walker(sample_repo).discover()]
    assert a == b


def test_extra_ignore(sample_repo):
    rels = [f.relpath for f in Walker(sample_repo, extra_ignore=["*.md"]).discover()]
    assert "README.md" not in rels


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlink support")
def test_symlink_not_followed_by_default(tmp_path):
    base = str(tmp_path)
    write_file(base, "real/data.py", "x=1\n")
    link = os.path.join(base, "link")
    try:
        os.symlink(os.path.join(base, "real"), link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation not permitted")
    rels = [f.relpath for f in Walker(base).discover()]
    assert "real/data.py" in rels
    assert not any(r.startswith("link/") for r in rels)


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlink support")
def test_file_symlink_skipped(tmp_path):
    base = str(tmp_path)
    target = write_file(base, "target.py", "x=1\n")
    link = os.path.join(base, "alias.py")
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation not permitted")
    rels = [f.relpath for f in Walker(base).discover()]
    assert "target.py" in rels
    assert "alias.py" not in rels


def test_nested_directories(tmp_path):
    base = str(tmp_path)
    write_file(base, "a/b/c/deep.py", "x=1\n")
    rels = [f.relpath for f in Walker(base).discover()]
    assert "a/b/c/deep.py" in rels


def test_empty_repo(tmp_path):
    assert Walker(str(tmp_path)).discover() == []
