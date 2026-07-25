"""Tokenizer abstraction for exact, deterministic token budgeting.

repolens never depends on a network tokenizer. It ships a small, pluggable
tokenizer interface with two deterministic built-ins:

* :class:`CharTokenizer` -- a pure character-ratio estimator. Given a
  ``chars_per_token`` ratio it reports ``ceil(len(text) / ratio)`` tokens.
  Cheap, stable, and language-agnostic.
* :class:`HeuristicTokenizer` (the default) -- a word/punctuation splitter
  that approximates sub-word tokenization far better than a flat ratio while
  remaining 100% deterministic and dependency-free.

Real model tokenizers (e.g. a BPE vocabulary) can be dropped in by
subclassing :class:`Tokenizer` and registering the instance with
:func:`register_tokenizer`. Nothing in the core assumes a specific vocabulary.
"""

from __future__ import annotations

import math
import re
from typing import Callable, Dict


class Tokenizer:
    """Base class for all tokenizers.

    Subclasses must implement :meth:`count`. :meth:`encode` is optional and
    only used by callers that need the token pieces themselves; by default it
    is derived from the same splitting logic used for counting where possible.
    """

    #: Stable, human-readable name used for registration and manifests.
    name: str = "base"

    def count(self, text: str) -> int:
        """Return the number of tokens in ``text``. Must be deterministic."""
        raise NotImplementedError

    def encode(self, text: str):  # pragma: no cover - optional API
        """Return the list of token pieces. Default: not supported."""
        raise NotImplementedError(f"{self.name} does not implement encode()")

    def __repr__(self) -> str:  # pragma: no cover - trivial
        return f"<Tokenizer {self.name!r}>"


class CharTokenizer(Tokenizer):
    """Estimate tokens as a fixed ratio of characters.

    The empty string is always zero tokens. Otherwise the count is
    ``ceil(len(text) / chars_per_token)`` and therefore never drops below 1
    for non-empty input.
    """

    name = "char"

    def __init__(self, chars_per_token: float = 4.0):
        if chars_per_token <= 0:
            raise ValueError("chars_per_token must be positive")
        self.chars_per_token = float(chars_per_token)

    def count(self, text: str) -> int:
        if not text:
            return 0
        return int(math.ceil(len(text) / self.chars_per_token))


# One regex, compiled once, shared by every HeuristicTokenizer instance.
# Order matters: multi-char operators, then words, then any single non-space
# character. This yields a stable, sub-word-ish token stream.
_HEURISTIC_RE = re.compile(
    r"""
      [A-Za-z0-9_]+        # identifiers / words / numbers
    | \s+                  # runs of whitespace (counted, see below)
    | [^\sA-Za-z0-9_]      # any single punctuation / symbol char
    """,
    re.VERBOSE,
)

# Long identifiers are split by real tokenizers into sub-word pieces. We model
# that deterministically: every CHUNK characters of a word counts as one more
# token. This keeps the estimator honest on very long identifiers/URLs.
_WORD_CHUNK = 4


class HeuristicTokenizer(Tokenizer):
    """Deterministic word/punctuation tokenizer (the default estimator).

    Counting rules:

    * A run of whitespace contributes **0** tokens (whitespace is free, matching
      how most BPE vocabularies fold spaces into adjacent pieces).
    * Each punctuation/symbol character contributes **1** token.
    * A word of length ``n`` contributes ``ceil(n / 4)`` tokens, approximating
      sub-word splitting of long identifiers.
    """

    name = "heuristic"

    def count(self, text: str) -> int:
        if not text:
            return 0
        total = 0
        for match in _HEURISTIC_RE.finditer(text):
            piece = match.group(0)
            if piece.isspace():
                continue
            first = piece[0]
            if first.isalnum() or first == "_":
                total += int(math.ceil(len(piece) / _WORD_CHUNK))
            else:
                total += 1
        return total

    def encode(self, text: str):
        pieces = []
        for match in _HEURISTIC_RE.finditer(text):
            piece = match.group(0)
            if piece.isspace():
                continue
            first = piece[0]
            if first.isalnum() or first == "_":
                for i in range(0, len(piece), _WORD_CHUNK):
                    pieces.append(piece[i : i + _WORD_CHUNK])
            else:
                pieces.append(piece)
        return pieces


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------

_REGISTRY: Dict[str, Callable[[], Tokenizer]] = {}


def register_tokenizer(name: str, factory: Callable[[], Tokenizer]) -> None:
    """Register a zero-arg factory that builds a tokenizer under ``name``."""
    if not name:
        raise ValueError("tokenizer name must be non-empty")
    _REGISTRY[name] = factory


def available_tokenizers():
    """Return the sorted list of registered tokenizer names."""
    return sorted(_REGISTRY)


def get_tokenizer(name: str = "heuristic") -> Tokenizer:
    """Return a fresh tokenizer instance for ``name``.

    ``name`` may also be of the form ``char:5`` to build a :class:`CharTokenizer`
    with a custom ratio.
    """
    if name.startswith("char:"):
        ratio = float(name.split(":", 1)[1])
        return CharTokenizer(ratio)
    factory = _REGISTRY.get(name)
    if factory is None:
        raise KeyError(
            f"unknown tokenizer {name!r}; available: {available_tokenizers()}"
        )
    return factory()


register_tokenizer("heuristic", HeuristicTokenizer)
register_tokenizer("char", lambda: CharTokenizer(4.0))
