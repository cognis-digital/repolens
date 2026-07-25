"""A dependency-free ``.gitignore`` matcher.

Implements the commonly used subset of gitignore semantics:

* ``#`` comments and blank lines are ignored.
* ``!`` negation re-includes a previously excluded path; last matching rule
  wins.
* A trailing ``/`` restricts the pattern to directories.
* A leading ``/`` (or an embedded ``/``) anchors the pattern to the directory
  containing the ``.gitignore``; otherwise it matches at any depth.
* ``*`` matches any run of non-``/`` characters, ``?`` matches one non-``/``
  character, ``[...]`` is a character class, and ``**`` matches across path
  separators.
* ``.git/`` is always ignored.

Patterns from nested ``.gitignore`` files can be layered by constructing one
:class:`GitignoreStack` per directory and consulting them from the repo root
downward -- but the single :class:`GitignoreSpec` here already handles a whole
repo's root ``.gitignore`` plus any collected patterns.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional


def _translate(pattern: str) -> str:
    """Translate a gitignore glob body into a regex (anchored by caller)."""
    i = 0
    n = len(pattern)
    out = []
    while i < n:
        c = pattern[i]
        if c == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                # '**'
                j = i + 2
                if i + 2 < n and pattern[i + 2] == "/":
                    # '**/' -> match zero or more leading path segments
                    out.append("(?:.*/)?")
                    i = j + 1
                    continue
                # trailing '**' or '**' in the middle -> match anything
                out.append(".*")
                i = j
                continue
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        elif c == "[":
            j = i + 1
            if j < n and pattern[j] == "!":
                j += 1
            if j < n and pattern[j] == "]":
                j += 1
            while j < n and pattern[j] != "]":
                j += 1
            if j >= n:
                # Unterminated class: treat '[' literally.
                out.append(re.escape("["))
                i += 1
            else:
                stuff = pattern[i + 1 : j]
                if stuff.startswith("!"):
                    stuff = "^" + stuff[1:]
                stuff = stuff.replace("\\", "\\\\")
                out.append("[" + stuff + "]")
                i = j + 1
        else:
            out.append(re.escape(c))
            i += 1
    return "".join(out)


@dataclass
class _Rule:
    negated: bool
    dir_only: bool
    regex: "re.Pattern[str]"
    source: str


class GitignoreSpec:
    """Compiled set of gitignore rules evaluated against repo-relative,
    forward-slash paths."""

    def __init__(self, rules: Optional[List[_Rule]] = None):
        self._rules: List[_Rule] = rules or []

    @classmethod
    def from_lines(cls, lines) -> "GitignoreSpec":
        rules: List[_Rule] = []
        for raw in lines:
            line = raw.rstrip("\n")
            # Trailing spaces are insignificant unless escaped.
            line = re.sub(r"(?<!\\)\s+$", "", line)
            if not line or line.startswith("#"):
                continue
            negated = False
            if line.startswith("!"):
                negated = True
                line = line[1:]
            if line.startswith("\\!") or line.startswith("\\#"):
                line = line[1:]
            dir_only = line.endswith("/")
            if dir_only:
                line = line[:-1]
            anchored = line.startswith("/")
            if anchored:
                line = line[1:]
            # An embedded slash (other than a trailing one) also anchors.
            has_internal_slash = "/" in line
            body = _translate(line)
            if anchored or has_internal_slash:
                regex = re.compile("^" + body + r"(?:/.*)?$")
            else:
                # Match the pattern against the final segment at any depth.
                regex = re.compile(r"(?:^|.*/)" + body + r"(?:/.*)?$")
            rules.append(_Rule(negated, dir_only, regex, raw.rstrip("\n")))
        return cls(rules)

    @classmethod
    def from_text(cls, text: str) -> "GitignoreSpec":
        return cls.from_lines(text.splitlines())

    def __len__(self) -> int:
        return len(self._rules)

    def is_ignored(self, path: str, is_dir: bool = False) -> bool:
        """Return True if ``path`` (repo-relative, ``/``-separated) is ignored.

        Follows gitignore's last-match-wins with negation.
        """
        path = path.strip("/")
        if not path:
            return False
        # .git is always ignored.
        first = path.split("/", 1)[0]
        if first == ".git":
            return True

        ignored = False
        for rule in self._rules:
            if rule.dir_only and not is_dir:
                # A dir-only rule can still match a file *inside* an ignored
                # directory; that is handled by directory pruning in the walker.
                # For a direct file test, skip dir-only rules.
                continue
            if rule.regex.search(path):
                ignored = not rule.negated
        return ignored


def load_repo_gitignore(root, extra_patterns=None) -> GitignoreSpec:
    """Load ``<root>/.gitignore`` (if present) plus any ``extra_patterns``.

    ``root`` is a path-like. Missing file yields a spec with only defaults.
    """
    import os

    lines: List[str] = []
    gi = os.path.join(str(root), ".gitignore")
    if os.path.isfile(gi):
        with open(gi, "r", encoding="utf-8", errors="replace") as fh:
            lines.extend(fh.read().splitlines())
    if extra_patterns:
        lines.extend(extra_patterns)
    return GitignoreSpec.from_lines(lines)
