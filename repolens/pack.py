"""The pack orchestrator: turn a repository into a deterministic context pack.

Pipeline (every step deterministic):

1. **Discover** files with the gitignore-aware :class:`~repolens.walker.Walker`
   in stable sorted order.
2. **Read + provenance**: read each file's raw bytes, append a hash-chained
   :class:`~repolens.provenance.Manifest` row in that order. This records
   exactly what was read, before any redaction or transformation.
3. **Redact** secrets from the decoded text.
4. **Map** the file with the language registry (AST for Python, heuristics for
   the rest).
5. **Rank** files against the query with BM25 (or keep path order when there is
   no query) to set budget priority and output order.
6. **Budget**: assign each file a detail level (full/signatures/names/omit) that
   fits the token budget.
7. Return a :class:`ContextPack` -- a pure data object a formatter renders.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from .budget import BudgetItem, Level, allocate, render_level
from .languages import FileMap, extract_map, language_for
from .provenance import Manifest
from .ranking import BM25, tokenize
from .redaction import RedactionFinding, redact
from .tokenizer import Tokenizer, get_tokenizer
from .walker import Walker, is_binary_bytes

#: Flat per-file token overhead a formatter spends on a header/fence. Budgeting
#: accounts for it so emitted packs respect the budget in practice.
_PER_FILE_OVERHEAD = 8


@dataclass
class PackedFile:
    """A single file's contribution to the pack."""

    relpath: str
    language: str
    level: str  # 'full' | 'signatures' | 'names' | 'omit'
    text: str
    tokens: int
    content_hash: str
    size: int
    is_binary: bool
    redactions: List[RedactionFinding] = field(default_factory=list)
    score: float = 0.0
    fmap: Optional[FileMap] = None

    @property
    def included(self) -> bool:
        return self.level != "omit"


@dataclass
class ContextPack:
    """The immutable result of packing a repository."""

    root: str
    files: List[PackedFile]
    manifest: Manifest
    query: Optional[str]
    budget: Optional[int]
    tokenizer_name: str
    used_tokens: int

    @property
    def digest(self) -> str:
        """Content address of the pack -- the head of the provenance chain.

        Because the chain commits to every file's bytes in read order, equal
        digests mean identical inputs were read in the same order.
        """
        return self.manifest.head

    @property
    def included_files(self) -> List[PackedFile]:
        return [f for f in self.files if f.included]

    def stats(self) -> dict:
        return {
            "root": self.root,
            "files_read": len(self.manifest),
            "files_included": len(self.included_files),
            "used_tokens": self.used_tokens,
            "budget": self.budget,
            "query": self.query,
            "tokenizer": self.tokenizer_name,
            "digest": self.digest,
            "provenance_ok": self.manifest.verify().ok,
            "redactions": sum(len(f.redactions) for f in self.files),
        }


def _read_bytes(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def pack_repo(
    root: str,
    query: Optional[str] = None,
    budget: Optional[int] = None,
    tokenizer: Optional[Tokenizer] = None,
    tokenizer_name: str = "heuristic",
    respect_gitignore: bool = True,
    follow_symlinks: bool = False,
    redact_secrets: bool = True,
    include_binary: bool = False,
    max_file_bytes: Optional[int] = None,
    extra_ignore: Optional[List[str]] = None,
) -> ContextPack:
    """Build a :class:`ContextPack` for the repository at ``root``.

    ``budget`` is a token count (``None`` = unlimited). ``query`` enables BM25
    ranking. Everything else has safe, deterministic defaults.
    """
    tok = tokenizer or get_tokenizer(tokenizer_name)
    count = tok.count

    walker = Walker(
        root,
        follow_symlinks=follow_symlinks,
        respect_gitignore=respect_gitignore,
        include_binary=include_binary,
        max_file_bytes=max_file_bytes,
        extra_ignore=extra_ignore,
    )
    discovered = walker.discover()

    manifest = Manifest()
    packed: List[PackedFile] = []

    # Steps 2-4: read (provenance), redact, map -- in stable discovery order.
    for df in discovered:
        try:
            raw = _read_bytes(df.abspath)
        except OSError:
            continue
        # Provenance is recorded on the exact bytes read, before any transform.
        manifest.add(df.relpath, raw)

        binary = is_binary_bytes(raw)
        if binary and not include_binary:
            packed.append(
                PackedFile(
                    relpath=df.relpath,
                    language="binary",
                    level="omit",
                    text="",
                    tokens=0,
                    content_hash=manifest.rows[-1].content_hash,
                    size=len(raw),
                    is_binary=True,
                )
            )
            continue

        text = raw.decode("utf-8", errors="replace")
        if max_file_bytes is not None and len(raw) > max_file_bytes:
            # Truncate the *body* for emission; provenance already hashed the
            # full bytes above.
            text = text[:max_file_bytes] + "\n… [truncated by max_file_bytes]\n"

        findings: List[RedactionFinding] = []
        if redact_secrets:
            text, findings = redact(text)

        fmap = extract_map(text, df.relpath)
        packed.append(
            PackedFile(
                relpath=df.relpath,
                language=language_for(df.relpath),
                level="omit",  # set by budgeter below
                text="",
                tokens=0,
                content_hash=manifest.rows[-1].content_hash,
                size=len(raw),
                is_binary=False,
                redactions=findings,
                fmap=fmap,
                score=0.0,
            )
        )
        # Stash the decoded/redacted content on the object for budgeting.
        packed[-1].text = text  # temporary full text; re-rendered per level

    # Candidate files for budgeting = non-binary text files.
    candidates = [p for p in packed if not p.is_binary]

    # Step 5: rank.
    if query:
        docs = [f"{p.relpath}\n{p.text}" for p in candidates]
        bm = BM25([tokenize(d) for d in docs])
        qtok = tokenize(query)
        for i, p in enumerate(candidates):
            p.score = bm.score(qtok, i)
        order = sorted(range(len(candidates)), key=lambda i: (-candidates[i].score, candidates[i].relpath))
    else:
        order = sorted(range(len(candidates)), key=lambda i: candidates[i].relpath)

    ordered = [candidates[i] for i in order]

    # Step 6: budget.
    items = [
        BudgetItem(relpath=p.relpath, content=p.text, fmap=p.fmap, priority=idx)
        for idx, p in enumerate(ordered)
    ]
    result = allocate(items, budget, count, overhead=_PER_FILE_OVERHEAD)

    # Apply assignments back to PackedFile objects, rendering final text.
    by_path = {p.relpath: p for p in ordered}
    final_order: List[PackedFile] = []
    for item in result.items:
        p = by_path[item.relpath]
        level = item.assigned
        rendered = render_level(level, item.content, item.fmap)
        p.level = level.label
        p.text = rendered
        p.tokens = count(rendered) if rendered else 0
        final_order.append(p)

    # Files list: included/ordered candidates first (in budget/priority order),
    # then omitted binaries appended in path order for a complete record.
    binaries = sorted((p for p in packed if p.is_binary), key=lambda p: p.relpath)
    files = final_order + binaries

    return ContextPack(
        root=os.path.abspath(root),
        files=files,
        manifest=manifest,
        query=query,
        budget=budget,
        tokenizer_name=tok.name,
        used_tokens=result.used,
    )
