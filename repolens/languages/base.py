"""Shared data model for language-aware code maps.

An :class:`Extractor` turns source text into a :class:`FileMap`: an ordered set
of :class:`Symbol` definitions, the module's imports, and (where a real parser
is available) call edges between symbols. Heuristic extractors fill in as much
of this as regex reasonably can; the Python extractor -- backed by the stdlib
``ast`` module -- fills in all of it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Tuple


@dataclass(frozen=True)
class Symbol:
    """A top-level or nested definition.

    ``kind`` is a coarse category shared across languages (``function``,
    ``method``, ``class``, ``interface``, ``struct``, ``enum``, ``trait``,
    ``type``, ``const``, ``var``). ``signature`` is a single-line human-readable
    declaration. ``parent`` is the qualified name of the enclosing symbol, or
    ``""`` for top level. Line numbers are 1-based.
    """

    name: str
    kind: str
    signature: str
    lineno: int
    end_lineno: int
    parent: str = ""

    @property
    def qualname(self) -> str:
        return f"{self.parent}.{self.name}" if self.parent else self.name


@dataclass
class CallEdge:
    """A directed call relationship ``caller -> callee`` (by name)."""

    caller: str
    callee: str

    def as_tuple(self) -> Tuple[str, str]:
        return (self.caller, self.callee)


@dataclass
class FileMap:
    """The structured view of a single source file."""

    path: str
    language: str
    symbols: List[Symbol] = field(default_factory=list)
    imports: List[str] = field(default_factory=list)
    calls: List[CallEdge] = field(default_factory=list)
    #: True when the map came from a real parser (Python) rather than heuristics.
    exact: bool = False

    def symbol_names(self) -> List[str]:
        return [s.name for s in self.symbols]

    def top_level_symbols(self) -> List[Symbol]:
        return [s for s in self.symbols if not s.parent]


class Extractor:
    """Base class for language extractors."""

    language: str = "text"
    #: File extensions (lowercase, with leading dot) this extractor claims.
    extensions: Tuple[str, ...] = ()
    #: True for parser-backed extractors.
    exact: bool = False

    def extract(self, source: str, path: str) -> FileMap:  # pragma: no cover
        raise NotImplementedError

    def _empty(self, path: str) -> FileMap:
        return FileMap(path=path, language=self.language, exact=self.exact)
