"""repolens -- deterministic, token-budgeted, AST-aware context packs.

Public API::

    from repolens import pack_repo, render
    pack = pack_repo("path/to/repo", query="auth", budget=8000)
    print(render(pack, "markdown"))

Everything in the core is pure Python standard library.
"""

from __future__ import annotations

from .budget import Level, allocate
from .formats import (
    available_formats,
    render,
    to_dict,
    to_json,
    to_markdown,
    to_text,
    to_xml,
)
from .pack import ContextPack, PackedFile, pack_repo
from .provenance import Manifest, ProvenanceRow, VerifyResult, sha256_hex
from .ranking import BM25, rank_documents
from .redaction import RedactionFinding, has_secrets, redact
from .tokenizer import (
    CharTokenizer,
    HeuristicTokenizer,
    Tokenizer,
    get_tokenizer,
    register_tokenizer,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "pack_repo",
    "ContextPack",
    "PackedFile",
    "render",
    "to_text",
    "to_json",
    "to_markdown",
    "to_xml",
    "to_dict",
    "available_formats",
    "Manifest",
    "ProvenanceRow",
    "VerifyResult",
    "sha256_hex",
    "BM25",
    "rank_documents",
    "redact",
    "has_secrets",
    "RedactionFinding",
    "Tokenizer",
    "CharTokenizer",
    "HeuristicTokenizer",
    "get_tokenizer",
    "register_tokenizer",
    "Level",
    "allocate",
]
