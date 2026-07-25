"""Deterministic renderers for a :class:`~repolens.pack.ContextPack`.

Four formats, all byte-stable for identical input:

* ``text``     -- compact, human-scannable plain text
* ``json``     -- machine-readable, ``sort_keys`` + fixed separators
* ``markdown`` -- fenced code blocks with language hints
* ``xml``      -- XML-tagged prompt blocks (``<file>`` with CDATA bodies)

Every renderer includes the provenance digest and, on request, the full
hash-chained manifest so the emitted artifact is self-verifying.
"""

from __future__ import annotations

import json
from typing import List

from .pack import ContextPack, PackedFile

_FENCE_LANG = {
    "python": "python",
    "javascript": "javascript",
    "go": "go",
    "rust": "rust",
    "java": "java",
    "text": "",
    "binary": "",
}


def _newline_join(parts: List[str]) -> str:
    return "\n".join(parts)


# --------------------------------------------------------------------------
# text
# --------------------------------------------------------------------------
def to_text(pack: ContextPack, include_manifest: bool = True) -> str:
    out: List[str] = []
    out.append("# repolens context pack")
    out.append(f"# digest: {pack.digest}")
    out.append(
        f"# files: {len(pack.included_files)} included / {len(pack.manifest)} read"
    )
    budget = pack.budget if pack.budget is not None else "unlimited"
    out.append(f"# tokens: {pack.used_tokens} (budget {budget}, tokenizer {pack.tokenizer_name})")
    if pack.query:
        out.append(f"# query: {pack.query}")
    out.append("")

    for f in pack.files:
        if f.is_binary:
            out.append(f"===== {f.relpath} [binary, {f.size} bytes, omitted] =====")
            continue
        if not f.included:
            out.append(f"===== {f.relpath} ({f.language}, omitted) =====")
            continue
        red = f" redacted={len(f.redactions)}" if f.redactions else ""
        out.append(f"===== {f.relpath} ({f.language}, {f.level}, {f.tokens} tok{red}) =====")
        out.append(f.text)
        out.append("")

    if include_manifest:
        out.append("# provenance")
        out.append("# index  size  content_hash  path")
        for row in pack.manifest.rows:
            out.append(f"{row.index}\t{row.size}\t{row.content_hash}\t{row.path}")
        out.append(f"# head: {pack.manifest.head}")
    return _newline_join(out) + "\n"


# --------------------------------------------------------------------------
# json
# --------------------------------------------------------------------------
def to_dict(pack: ContextPack, include_manifest: bool = True) -> dict:
    files = []
    for f in pack.files:
        files.append(
            {
                "path": f.relpath,
                "language": f.language,
                "level": f.level,
                "tokens": f.tokens,
                "content_hash": f.content_hash,
                "size": f.size,
                "is_binary": f.is_binary,
                "score": round(f.score, 6),
                "redactions": [
                    {"kind": r.kind, "line": r.line} for r in f.redactions
                ],
                "text": f.text,
            }
        )
    data = {
        "repolens_version": 1,
        "digest": pack.digest,
        "query": pack.query,
        "budget": pack.budget,
        "tokenizer": pack.tokenizer_name,
        "used_tokens": pack.used_tokens,
        "files_read": len(pack.manifest),
        "files_included": len(pack.included_files),
        "files": files,
    }
    if include_manifest:
        data["provenance"] = pack.manifest.to_list()
        data["provenance_verified"] = pack.manifest.verify().ok
    return data


def to_json(pack: ContextPack, include_manifest: bool = True, indent: int = 2) -> str:
    data = to_dict(pack, include_manifest=include_manifest)
    return (
        json.dumps(
            data,
            sort_keys=True,
            indent=indent,
            ensure_ascii=False,
            separators=(",", ": "),
        )
        + "\n"
    )


# --------------------------------------------------------------------------
# markdown
# --------------------------------------------------------------------------
def to_markdown(pack: ContextPack, include_manifest: bool = True) -> str:
    out: List[str] = []
    out.append("# repolens context pack")
    out.append("")
    out.append(f"- **digest:** `{pack.digest}`")
    out.append(f"- **files:** {len(pack.included_files)} included / {len(pack.manifest)} read")
    budget = pack.budget if pack.budget is not None else "unlimited"
    out.append(f"- **tokens:** {pack.used_tokens} (budget {budget})")
    out.append(f"- **tokenizer:** {pack.tokenizer_name}")
    if pack.query:
        out.append(f"- **query:** {pack.query}")
    out.append("")

    for f in pack.files:
        if f.is_binary:
            out.append(f"## `{f.relpath}` (binary, omitted)")
            out.append("")
            continue
        if not f.included:
            out.append(f"## `{f.relpath}` ({f.language}, omitted)")
            out.append("")
            continue
        out.append(f"## `{f.relpath}` ({f.language}, {f.level})")
        out.append("")
        fence = _FENCE_LANG.get(f.language, "")
        out.append(f"```{fence}")
        out.append(f.text)
        out.append("```")
        out.append("")

    if include_manifest:
        out.append("## provenance")
        out.append("")
        out.append("| index | size | content_hash | path |")
        out.append("| --- | --- | --- | --- |")
        for row in pack.manifest.rows:
            out.append(f"| {row.index} | {row.size} | `{row.content_hash}` | `{row.path}` |")
        out.append("")
        out.append(f"**head:** `{pack.manifest.head}`")
    return _newline_join(out) + "\n"


# --------------------------------------------------------------------------
# xml
# --------------------------------------------------------------------------
def _xml_attr(value: str) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _cdata(text: str) -> str:
    # Escape the CDATA terminator so bodies can contain ']]>'.
    safe = text.replace("]]>", "]]]]><![CDATA[>")
    return f"<![CDATA[{safe}]]>"


def to_xml(pack: ContextPack, include_manifest: bool = True) -> str:
    out: List[str] = []
    budget = "" if pack.budget is None else str(pack.budget)
    out.append(
        f'<context digest="{_xml_attr(pack.digest)}" '
        f'tokenizer="{_xml_attr(pack.tokenizer_name)}" '
        f'used_tokens="{pack.used_tokens}" budget="{_xml_attr(budget)}">'
    )
    if pack.query:
        out.append(f"  <query>{_cdata(pack.query)}</query>")
    for f in pack.files:
        if not f.included:
            out.append(
                f'  <file path="{_xml_attr(f.relpath)}" language="{_xml_attr(f.language)}" '
                f'level="{f.level}" binary="{str(f.is_binary).lower()}" omitted="true" />'
            )
            continue
        out.append(
            f'  <file path="{_xml_attr(f.relpath)}" language="{_xml_attr(f.language)}" '
            f'level="{f.level}" tokens="{f.tokens}" hash="{_xml_attr(f.content_hash)}">'
        )
        out.append("    " + _cdata(f.text))
        out.append("  </file>")
    if include_manifest:
        out.append("  <provenance>")
        for row in pack.manifest.rows:
            out.append(
                f'    <row index="{row.index}" size="{row.size}" '
                f'content_hash="{row.content_hash}" prev_hash="{row.prev_hash}" '
                f'row_hash="{row.row_hash}" path="{_xml_attr(row.path)}" />'
            )
        out.append(f'    <head>{pack.manifest.head}</head>')
        out.append("  </provenance>")
    out.append("</context>")
    return _newline_join(out) + "\n"


# --------------------------------------------------------------------------
# dispatch
# --------------------------------------------------------------------------
_RENDERERS = {
    "text": to_text,
    "json": to_json,
    "markdown": to_markdown,
    "md": to_markdown,
    "xml": to_xml,
}


def render(pack: ContextPack, fmt: str = "text", include_manifest: bool = True) -> str:
    fmt = fmt.lower()
    fn = _RENDERERS.get(fmt)
    if fn is None:
        raise ValueError(f"unknown format {fmt!r}; choose from {sorted(_RENDERERS)}")
    return fn(pack, include_manifest=include_manifest)


def available_formats() -> List[str]:
    return sorted(_RENDERERS)
