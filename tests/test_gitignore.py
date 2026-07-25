"""Tests for the .gitignore matcher."""

import pytest

from repolens.gitignore import GitignoreSpec, load_repo_gitignore


def spec(*lines):
    return GitignoreSpec.from_lines(list(lines))


@pytest.mark.parametrize(
    "pattern,path,ignored",
    [
        ("*.log", "a.log", True),
        ("*.log", "dir/a.log", True),
        ("*.log", "a.txt", False),
        ("*.py", "mod.py", True),
        ("*.py", "mod.pyc", False),
        ("build/", "build/x.o", False),  # dir-only vs file path (see dir test)
        ("/root.txt", "root.txt", True),
        ("/root.txt", "sub/root.txt", False),
        ("sub/file.txt", "sub/file.txt", True),
        ("sub/file.txt", "other/file.txt", False),
        ("temp", "temp", True),
        ("temp", "a/temp", True),
        ("temp", "a/temp/b", True),
        ("?.txt", "a.txt", True),
        ("?.txt", "ab.txt", False),
        ("data-*.csv", "data-1.csv", True),
        ("data-*.csv", "data-.csv", True),
        ("data-*.csv", "data.csv", False),
    ],
)
def test_basic_patterns(pattern, path, ignored):
    assert spec(pattern).is_ignored(path) is ignored


def test_comment_and_blank_ignored():
    s = spec("# comment", "", "   ", "*.log")
    assert len(s) == 1
    assert s.is_ignored("x.log")


def test_negation_reincludes():
    s = spec("*.log", "!keep.log")
    assert s.is_ignored("debug.log")
    assert not s.is_ignored("keep.log")


def test_last_match_wins():
    s = spec("!keep.log", "*.log")
    # order reversed: *.log comes last so keep.log is ignored again
    assert s.is_ignored("keep.log")


def test_dir_only_matches_directory():
    s = spec("build/")
    assert s.is_ignored("build", is_dir=True)
    # As a plain file test, dir-only rule is skipped
    assert not s.is_ignored("build", is_dir=False)


def test_double_star_prefix():
    s = spec("**/node_modules")
    assert s.is_ignored("node_modules")
    assert s.is_ignored("a/node_modules")
    assert s.is_ignored("a/b/node_modules")


def test_double_star_suffix():
    s = spec("logs/**")
    assert s.is_ignored("logs/a")
    assert s.is_ignored("logs/a/b")


def test_git_dir_always_ignored():
    s = spec()
    assert s.is_ignored(".git/config")
    assert s.is_ignored(".git")


def test_empty_path_not_ignored():
    assert not spec("*").is_ignored("")


def test_character_class():
    s = spec("file[0-9].txt")
    assert s.is_ignored("file3.txt")
    assert not s.is_ignored("filex.txt")


def test_negated_character_class():
    s = spec("file[!0-9].txt")
    assert s.is_ignored("filex.txt")
    assert not s.is_ignored("file3.txt")


@pytest.mark.parametrize("name", ["a.log", "b.log", "deep/c.log"])
def test_star_extension_matches_many(name):
    assert spec("*.log").is_ignored(name)


@pytest.mark.parametrize("name", ["a.txt", "b.py", "c.md"])
def test_star_extension_excludes_others(name):
    assert not spec("*.log").is_ignored(name)


def test_anchored_star():
    s = spec("/*.tmp")
    assert s.is_ignored("a.tmp")
    assert not s.is_ignored("sub/a.tmp")


def test_from_text():
    s = GitignoreSpec.from_text("*.log\nbuild/\n")
    assert s.is_ignored("x.log")


def test_load_repo_gitignore_missing(tmp_path):
    s = load_repo_gitignore(str(tmp_path))
    # No file: only defaults; nothing user-defined ignored except .git
    assert s.is_ignored(".git/x")
    assert not s.is_ignored("anything.txt")


def test_load_repo_gitignore_reads_file(tmp_path):
    (tmp_path / ".gitignore").write_text("*.secret\n", encoding="utf-8")
    s = load_repo_gitignore(str(tmp_path))
    assert s.is_ignored("x.secret")


def test_load_repo_gitignore_extra_patterns(tmp_path):
    s = load_repo_gitignore(str(tmp_path), extra_patterns=["*.extra"])
    assert s.is_ignored("y.extra")


def test_len_reflects_rule_count():
    assert len(spec("a", "b", "c")) == 3


def test_trailing_whitespace_trimmed():
    s = spec("*.log   ")
    assert s.is_ignored("a.log")


def test_unterminated_class_literal():
    # '[' with no closing bracket is treated literally, should not crash
    s = spec("file[.txt")
    assert not s.is_ignored("filex.txt")


@pytest.mark.parametrize(
    "path",
    ["src/main.py", "README.md", "lib/util.js", "deep/nested/thing.go"],
)
def test_unlisted_paths_kept(path):
    s = spec("*.log", "build/")
    assert not s.is_ignored(path)


def test_star_does_not_cross_slash():
    s = spec("a*b")
    assert s.is_ignored("axxb")
    assert not s.is_ignored("a/b")
