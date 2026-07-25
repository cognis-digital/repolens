"""Command-line interface for repolens.

Subcommands:

* ``pack``   -- build and print a context pack for a path
* ``verify`` -- re-verify a provenance manifest inside a JSON pack
* ``bench``  -- benchmark repolens against a naive find+cat baseline
* ``mcp``    -- run the stdio MCP server

Run ``python -m repolens --help`` or ``repolens --help``.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from . import __version__
from .formats import available_formats, render
from .pack import pack_repo
from .provenance import Manifest
from .tokenizer import available_tokenizers


def _add_pack_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("path", help="repository or file path to pack")
    p.add_argument("-q", "--query", default=None, help="BM25 relevance query")
    p.add_argument(
        "-b",
        "--budget",
        type=int,
        default=None,
        help="exact token budget (omit for unlimited)",
    )
    p.add_argument(
        "-f",
        "--format",
        default="text",
        choices=available_formats(),
        help="output format (default: text)",
    )
    p.add_argument(
        "-t",
        "--tokenizer",
        default="heuristic",
        help=f"tokenizer name (available: {', '.join(available_tokenizers())}; or char:N)",
    )
    p.add_argument("-o", "--output", default=None, help="write to file instead of stdout")
    p.add_argument("--no-gitignore", action="store_true", help="do not honor .gitignore")
    p.add_argument("--follow-symlinks", action="store_true", help="follow symlinks")
    p.add_argument("--no-redact", action="store_true", help="disable secret redaction")
    p.add_argument("--include-binary", action="store_true", help="include binary files")
    p.add_argument("--no-manifest", action="store_true", help="omit the provenance manifest")
    p.add_argument(
        "--max-file-bytes",
        type=int,
        default=None,
        help="truncate file bodies larger than this many bytes",
    )
    p.add_argument("--stats", action="store_true", help="print pack stats to stderr")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repolens",
        description="Deterministic, token-budgeted, AST-aware context packs with hash-chained provenance.",
    )
    parser.add_argument("--version", action="version", version=f"repolens {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_pack = sub.add_parser("pack", help="build a context pack")
    _add_pack_args(p_pack)

    p_verify = sub.add_parser("verify", help="verify a JSON pack's provenance chain")
    p_verify.add_argument("json_path", help="path to a repolens JSON pack (or - for stdin)")

    p_bench = sub.add_parser("bench", help="benchmark vs naive find+cat")
    p_bench.add_argument("path", help="repository path")
    p_bench.add_argument("-b", "--budget", type=int, default=None)
    p_bench.add_argument("-q", "--query", default=None)
    p_bench.add_argument("-t", "--tokenizer", default="heuristic")
    p_bench.add_argument("--json", action="store_true", help="emit JSON")

    sub.add_parser("mcp", help="run the stdio MCP server")

    return parser


def _run_pack(args) -> int:
    pack = pack_repo(
        args.path,
        query=args.query,
        budget=args.budget,
        tokenizer_name=args.tokenizer,
        respect_gitignore=not args.no_gitignore,
        follow_symlinks=args.follow_symlinks,
        redact_secrets=not args.no_redact,
        include_binary=args.include_binary,
        max_file_bytes=args.max_file_bytes,
    )
    text = render(pack, args.format, include_manifest=not args.no_manifest)
    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)
    if args.stats:
        json.dump(pack.stats(), sys.stderr, indent=2, sort_keys=True)
        sys.stderr.write("\n")
    return 0


def _run_verify(args) -> int:
    if args.json_path == "-":
        data = json.load(sys.stdin)
    else:
        with open(args.json_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    rows = data.get("provenance")
    if rows is None:
        sys.stderr.write("no provenance section in pack\n")
        return 2
    manifest = Manifest.from_rows(rows)
    result = manifest.verify()
    if result.ok:
        sys.stdout.write(f"OK: {len(manifest)} rows, head {manifest.head}\n")
        return 0
    sys.stdout.write(
        f"TAMPERED: first bad row {result.first_bad_index}: {result.reason}\n"
    )
    return 1


def _run_bench(args) -> int:
    from .benchmark import run_benchmark, format_report

    report = run_benchmark(
        args.path, budget=args.budget, query=args.query, tokenizer_name=args.tokenizer
    )
    if args.json:
        sys.stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    else:
        sys.stdout.write(format_report(report) + "\n")
    return 0


def _run_mcp(_args) -> int:
    from .mcp_server import serve_stdio

    serve_stdio()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "pack":
        return _run_pack(args)
    if args.command == "verify":
        return _run_verify(args)
    if args.command == "bench":
        return _run_bench(args)
    if args.command == "mcp":
        return _run_mcp(args)
    parser.error(f"unknown command {args.command!r}")  # pragma: no cover
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
