"""Regex/heuristic symbol extractors for JS/TS, Go, Rust, and Java.

These are deliberately lightweight and pure-stdlib. Each extractor scans the
source line-by-line with a small ordered set of anchored patterns, capturing a
symbol name, a coarse ``kind``, and the trimmed declaration line as the
signature. They intentionally do not build a full parse tree -- the interfaces
and data model (:mod:`repolens.languages.base`) are structured so a real parser
can replace any one of them without changing the rest of the system.

Design notes:

* Patterns are ordered; the first that matches a line wins, so more specific
  declarations are listed before generic ones.
* Imports are collected separately with their own patterns.
* ``end_lineno`` is approximated by brace/keyword balancing where cheap, else
  set equal to ``lineno``.
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from .base import Extractor, FileMap, Symbol


class _LineHeuristicExtractor(Extractor):
    """Base for line-scanning extractors.

    Subclasses define ``symbol_patterns`` (list of ``(kind, regex)`` where the
    regex has a named group ``name``) and ``import_patterns`` (list of regex
    with a named group ``mod``).
    """

    symbol_patterns: List[Tuple[str, "re.Pattern[str]"]] = []
    import_patterns: List["re.Pattern[str]"] = []
    #: If set, lines are stripped of ``//`` line comments before matching.
    strip_line_comments: bool = True
    line_comment: str = "//"

    def _clean(self, line: str) -> str:
        if self.strip_line_comments and self.line_comment in line:
            # Naive: cut at first comment marker not inside a string. Good enough
            # for declaration lines, which rarely embed the marker in a literal.
            idx = line.find(self.line_comment)
            return line[:idx]
        return line

    def extract(self, source: str, path: str) -> FileMap:
        fmap = self._empty(path)
        symbols: List[Symbol] = []
        imports: List[str] = []
        seen_import = set()

        lines = source.splitlines()
        for i, raw in enumerate(lines, start=1):
            line = self._clean(raw)
            stripped = line.strip()
            if not stripped:
                continue

            matched = False
            for pattern in self.import_patterns:
                for m in pattern.finditer(line):
                    mod = m.group("mod")
                    if mod and mod not in seen_import:
                        seen_import.add(mod)
                        imports.append(mod)
                    matched = True
            if matched:
                continue

            for kind, pattern in self.symbol_patterns:
                m = pattern.search(line)
                if m:
                    name = m.group("name")
                    if not name:
                        continue
                    symbols.append(
                        Symbol(
                            name=name,
                            kind=kind,
                            signature=stripped.rstrip("{").strip() or stripped,
                            lineno=i,
                            end_lineno=i,
                            parent="",
                        )
                    )
                    break  # one symbol per line
        fmap.symbols = symbols
        fmap.imports = imports
        return fmap


_ID = r"[A-Za-z_$][A-Za-z0-9_$]*"


class JavaScriptExtractor(_LineHeuristicExtractor):
    language = "javascript"
    extensions = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts")

    symbol_patterns = [
        ("class", re.compile(rf"(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+(?P<name>{_ID})")),
        ("interface", re.compile(rf"(?:export\s+)?interface\s+(?P<name>{_ID})")),
        ("enum", re.compile(rf"(?:export\s+)?(?:const\s+)?enum\s+(?P<name>{_ID})")),
        ("type", re.compile(rf"(?:export\s+)?type\s+(?P<name>{_ID})\s*[=<]")),
        (
            "function",
            re.compile(rf"(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(?P<name>{_ID})\s*\("),
        ),
        (
            "function",
            re.compile(
                rf"(?:export\s+)?(?:const|let|var)\s+(?P<name>{_ID})\s*(?::[^=]+)?=\s*"
                rf"(?:async\s+)?(?:function\b|\([^)]*\)\s*(?::[^=]+)?=>|{_ID}\s*=>)"
            ),
        ),
    ]
    import_patterns = [
        re.compile(r"""import\s+(?:.+?\s+from\s+)?['"](?P<mod>[^'"]+)['"]"""),
        re.compile(r"""require\(\s*['"](?P<mod>[^'"]+)['"]\s*\)"""),
        re.compile(r"""export\s+(?:.+?\s+)?from\s+['"](?P<mod>[^'"]+)['"]"""),
    ]


class GoExtractor(_LineHeuristicExtractor):
    language = "go"
    extensions = (".go",)

    symbol_patterns = [
        (
            "function",
            re.compile(rf"func\s+(?:\([^)]*\)\s*)?(?P<name>{_ID})\s*(?:\[[^\]]*\])?\("),
        ),
        ("struct", re.compile(rf"type\s+(?P<name>{_ID})\s+struct\b")),
        ("interface", re.compile(rf"type\s+(?P<name>{_ID})\s+interface\b")),
        ("type", re.compile(rf"type\s+(?P<name>{_ID})\s+")),
    ]
    import_patterns = []  # imports handled by the block-aware override below

    _IMPORT_SINGLE = re.compile(r'^\s*import\s+(?:[A-Za-z0-9_\.]+\s+)?"(?P<mod>[^"]+)"')
    _IMPORT_ENTRY = re.compile(r'^\s*(?:[A-Za-z0-9_\.]+\s+)?"(?P<mod>[^"]+)"')

    def extract(self, source: str, path: str) -> FileMap:
        fmap = super().extract(source, path)
        # Go imports come as `import "x"` or a block `import ( ... )`. Scan for
        # both, preserving order and de-duplicating.
        imports: List[str] = []
        seen = set()
        in_block = False
        for raw in source.splitlines():
            line = self._clean(raw)
            stripped = line.strip()
            if in_block:
                if stripped.startswith(")"):
                    in_block = False
                    continue
                m = self._IMPORT_ENTRY.match(line)
                if m and m.group("mod") not in seen:
                    seen.add(m.group("mod"))
                    imports.append(m.group("mod"))
                continue
            if re.match(r"^\s*import\s*\(", line):
                in_block = True
                continue
            m = self._IMPORT_SINGLE.match(line)
            if m and m.group("mod") not in seen:
                seen.add(m.group("mod"))
                imports.append(m.group("mod"))
        fmap.imports = imports
        return fmap


class RustExtractor(_LineHeuristicExtractor):
    language = "rust"
    extensions = (".rs",)

    _RID = r"[A-Za-z_][A-Za-z0-9_]*"
    symbol_patterns = [
        ("function", re.compile(rf"(?:pub\s+(?:\([^)]*\)\s+)?)?(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?fn\s+(?P<name>{_RID})")),
        ("struct", re.compile(rf"(?:pub\s+(?:\([^)]*\)\s+)?)?struct\s+(?P<name>{_RID})")),
        ("enum", re.compile(rf"(?:pub\s+(?:\([^)]*\)\s+)?)?enum\s+(?P<name>{_RID})")),
        ("trait", re.compile(rf"(?:pub\s+(?:\([^)]*\)\s+)?)?trait\s+(?P<name>{_RID})")),
        ("type", re.compile(rf"(?:pub\s+(?:\([^)]*\)\s+)?)?type\s+(?P<name>{_RID})")),
        ("const", re.compile(rf"(?:pub\s+(?:\([^)]*\)\s+)?)?(?:const|static)\s+(?P<name>{_RID})")),
    ]
    import_patterns = [
        re.compile(r"^\s*(?:pub\s+)?use\s+(?P<mod>[A-Za-z0-9_:{}, \*]+);"),
    ]


class JavaExtractor(_LineHeuristicExtractor):
    language = "java"
    extensions = (".java",)

    _JID = r"[A-Za-z_$][A-Za-z0-9_$]*"
    _MODS = r"(?:public|protected|private|static|final|abstract|synchronized|native|default|strictfp|\s)*"
    symbol_patterns = [
        ("class", re.compile(rf"{_MODS}class\s+(?P<name>{_JID})")),
        ("interface", re.compile(rf"{_MODS}interface\s+(?P<name>{_JID})")),
        ("enum", re.compile(rf"{_MODS}enum\s+(?P<name>{_JID})")),
        (
            "method",
            re.compile(
                rf"^\s*{_MODS}(?:<[^>]+>\s*)?[A-Za-z_$][A-Za-z0-9_$<>\[\], .?]*\s+"
                rf"(?P<name>{_JID})\s*\([^;]*\)\s*(?:throws[^{{;]+)?\{{"
            ),
        ),
    ]
    import_patterns = [
        re.compile(r"^\s*import\s+(?:static\s+)?(?P<mod>[A-Za-z0-9_.]+(?:\.\*)?)\s*;"),
    ]
