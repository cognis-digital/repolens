"""Honest benchmark: repolens vs a naive find+cat baseline.

The baseline concatenates every text file in the tree (the "find + cat"
approach many context tools effectively reduce to). We compare bytes, estimated
tokens, and wall-clock time against a budgeted repolens pack, so the numbers
reflect real emitted size rather than a marketing claim.
"""

from __future__ import annotations

import time
from typing import Optional

from .formats import to_text
from .pack import pack_repo
from .tokenizer import get_tokenizer
from .walker import Walker, is_binary_bytes


def naive_find_cat(root: str, respect_gitignore: bool = True):
    """Return ``(text, wall_seconds)`` for the naive concatenation baseline."""
    start = time.perf_counter()
    walker = Walker(root, respect_gitignore=respect_gitignore)
    parts = []
    for df in walker.discover():
        try:
            with open(df.abspath, "rb") as fh:
                raw = fh.read()
        except OSError:
            continue
        if is_binary_bytes(raw):
            continue
        parts.append(f"===== {df.relpath} =====\n")
        parts.append(raw.decode("utf-8", errors="replace"))
        parts.append("\n")
    text = "".join(parts)
    return text, time.perf_counter() - start


def run_benchmark(
    root: str,
    budget: Optional[int] = None,
    query: Optional[str] = None,
    tokenizer_name: str = "heuristic",
) -> dict:
    """Run both approaches and return a structured comparison dict."""
    tok = get_tokenizer(tokenizer_name)

    baseline_text, baseline_secs = naive_find_cat(root)
    baseline_bytes = len(baseline_text.encode("utf-8"))
    baseline_tokens = tok.count(baseline_text)

    start = time.perf_counter()
    pack = pack_repo(
        root, query=query, budget=budget, tokenizer_name=tokenizer_name
    )
    pack_text = to_text(pack, include_manifest=False)
    pack_secs = time.perf_counter() - start
    pack_bytes = len(pack_text.encode("utf-8"))
    pack_tokens = tok.count(pack_text)

    def ratio(new, old):
        return round(new / old, 4) if old else None

    return {
        "root": pack.root,
        "budget": budget,
        "query": query,
        "tokenizer": tokenizer_name,
        "baseline": {
            "bytes": baseline_bytes,
            "tokens": baseline_tokens,
            "wall_seconds": round(baseline_secs, 6),
        },
        "repolens": {
            "bytes": pack_bytes,
            "tokens": pack_tokens,
            "wall_seconds": round(pack_secs, 6),
            "files_included": len(pack.included_files),
            "files_read": len(pack.manifest),
            "digest": pack.digest,
        },
        "ratios": {
            "bytes": ratio(pack_bytes, baseline_bytes),
            "tokens": ratio(pack_tokens, baseline_tokens),
        },
    }


def format_report(report: dict) -> str:
    b = report["baseline"]
    r = report["repolens"]
    ratios = report["ratios"]
    lines = [
        f"repolens benchmark for {report['root']}",
        f"  budget={report['budget']} query={report['query']} tokenizer={report['tokenizer']}",
        "",
        f"  {'metric':<14}{'baseline':>14}{'repolens':>14}{'ratio':>10}",
        f"  {'bytes':<14}{b['bytes']:>14}{r['bytes']:>14}{str(ratios['bytes']):>10}",
        f"  {'tokens':<14}{b['tokens']:>14}{r['tokens']:>14}{str(ratios['tokens']):>10}",
        f"  {'wall_seconds':<14}{b['wall_seconds']:>14}{r['wall_seconds']:>14}{'':>10}",
        "",
        f"  files: {r['files_included']} included / {r['files_read']} read",
        f"  digest: {r['digest']}",
    ]
    return "\n".join(lines)
