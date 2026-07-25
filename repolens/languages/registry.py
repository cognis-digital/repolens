"""Extractor registry: map a file path to the right language extractor."""

from __future__ import annotations

import os
from typing import Dict, List, Optional

from .base import Extractor, FileMap
from .heuristic import (
    GoExtractor,
    JavaExtractor,
    JavaScriptExtractor,
    RustExtractor,
)
from .python_ast import PythonExtractor

# Instantiate once; extractors are stateless.
_EXTRACTORS: List[Extractor] = [
    PythonExtractor(),
    JavaScriptExtractor(),
    GoExtractor(),
    RustExtractor(),
    JavaExtractor(),
]

_BY_EXT: Dict[str, Extractor] = {}
for _ex in _EXTRACTORS:
    for _e in _ex.extensions:
        _BY_EXT[_e] = _ex


def extractor_for(path: str) -> Optional[Extractor]:
    """Return the extractor for ``path`` by extension, or None if unsupported."""
    ext = os.path.splitext(path)[1].lower()
    return _BY_EXT.get(ext)


def language_for(path: str) -> str:
    """Return the language name for ``path`` (``"text"`` when unknown)."""
    ex = extractor_for(path)
    return ex.language if ex else "text"


def extract_map(source: str, path: str) -> FileMap:
    """Extract a :class:`FileMap` for ``path``; empty text map if unsupported."""
    ex = extractor_for(path)
    if ex is None:
        return FileMap(path=path, language="text")
    return ex.extract(source, path)


def supported_extensions() -> List[str]:
    return sorted(_BY_EXT)
