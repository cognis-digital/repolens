"""A minimal, self-contained MCP server over stdio.

This is a small JSON-RPC 2.0 implementation -- no external MCP SDK. It speaks
the newline-delimited-JSON stdio transport: one JSON object per line on stdin,
one JSON response object per line on stdout.

Supported methods:

* ``initialize``      -- capability handshake
* ``tools/list``      -- advertises the ``pack`` and ``verify`` tools
* ``tools/call``      -- invokes a tool by name with arguments

The ``pack`` tool builds a budgeted context pack for a path/query and returns
both the rendered pack and its provenance manifest, so an agent gets back
exactly what was produced and can audit it. The handler
(:func:`handle_message`) is a pure function of ``(message_dict) -> response_dict``
so the whole protocol surface is unit-testable without any I/O.
"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, Optional

from . import __version__
from .formats import available_formats, render, to_dict
from .pack import pack_repo

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "repolens"

# JSON-RPC error codes.
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


def _error(id_: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def _result(id_: Any, result: Any) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "result": result}


_PACK_TOOL = {
    "name": "pack",
    "description": (
        "Build a deterministic, token-budgeted, AST-aware context pack for a "
        "repository path or query and return it with a hash-chained provenance "
        "manifest of exactly what was read."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "repository or file path"},
            "query": {"type": "string", "description": "optional BM25 relevance query"},
            "budget": {"type": "integer", "description": "exact token budget"},
            "format": {
                "type": "string",
                "enum": available_formats(),
                "description": "output format (default text)",
            },
            "tokenizer": {"type": "string", "description": "tokenizer name (default heuristic)"},
            "redact": {"type": "boolean", "description": "redact secrets (default true)"},
            "respect_gitignore": {"type": "boolean"},
        },
        "required": ["path"],
    },
}

_VERIFY_TOOL = {
    "name": "verify",
    "description": "Verify a provenance manifest (list of rows) is an unbroken hash chain.",
    "inputSchema": {
        "type": "object",
        "properties": {"provenance": {"type": "array"}},
        "required": ["provenance"],
    },
}

_TOOLS = [_PACK_TOOL, _VERIFY_TOOL]


def _call_pack(args: Dict[str, Any]) -> Dict[str, Any]:
    path = args.get("path")
    if not path:
        raise ValueError("missing required argument 'path'")
    fmt = args.get("format", "text")
    pack = pack_repo(
        path,
        query=args.get("query"),
        budget=args.get("budget"),
        tokenizer_name=args.get("tokenizer", "heuristic"),
        respect_gitignore=args.get("respect_gitignore", True),
        redact_secrets=args.get("redact", True),
        include_binary=args.get("include_binary", False),
    )
    rendered = render(pack, fmt, include_manifest=True)
    return {
        "content": [{"type": "text", "text": rendered}],
        "structuredContent": {
            "digest": pack.digest,
            "stats": pack.stats(),
            "provenance": pack.manifest.to_list(),
        },
        "isError": False,
    }


def _call_verify(args: Dict[str, Any]) -> Dict[str, Any]:
    from .provenance import Manifest

    rows = args.get("provenance")
    if rows is None:
        raise ValueError("missing required argument 'provenance'")
    manifest = Manifest.from_rows(rows)
    res = manifest.verify()
    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"OK: {len(manifest)} rows"
                    if res.ok
                    else f"TAMPERED at row {res.first_bad_index}: {res.reason}"
                ),
            }
        ],
        "structuredContent": {
            "ok": res.ok,
            "first_bad_index": res.first_bad_index,
            "reason": res.reason,
            "head": manifest.head,
        },
        "isError": not res.ok,
    }


_TOOL_DISPATCH = {"pack": _call_pack, "verify": _call_verify}


def handle_message(msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Handle one JSON-RPC message; return a response dict or None for a
    notification (a request without an ``id``)."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return _error(msg.get("id") if isinstance(msg, dict) else None, INVALID_REQUEST, "not a JSON-RPC 2.0 message")

    id_ = msg.get("id")
    method = msg.get("method")
    is_notification = "id" not in msg

    if method == "initialize":
        return _result(
            id_,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "serverInfo": {"name": SERVER_NAME, "version": __version__},
                "capabilities": {"tools": {}},
            },
        )

    if method == "notifications/initialized" or (is_notification and method and method.startswith("notifications/")):
        return None

    if method == "tools/list":
        return _result(id_, {"tools": _TOOLS})

    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        fn = _TOOL_DISPATCH.get(name)
        if fn is None:
            return _error(id_, INVALID_PARAMS, f"unknown tool {name!r}")
        try:
            result = fn(arguments)
        except ValueError as exc:
            return _error(id_, INVALID_PARAMS, str(exc))
        except Exception as exc:  # pragma: no cover - defensive
            return _error(id_, INTERNAL_ERROR, f"{type(exc).__name__}: {exc}")
        return _result(id_, result)

    if method == "ping":
        return _result(id_, {})

    if is_notification:
        return None
    return _error(id_, METHOD_NOT_FOUND, f"unknown method {method!r}")


def serve_stdio(stdin=None, stdout=None) -> None:  # pragma: no cover - I/O loop
    """Run the newline-delimited JSON-RPC loop until stdin closes."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = _error(None, PARSE_ERROR, "invalid JSON")
            stdout.write(json.dumps(resp) + "\n")
            stdout.flush()
            continue
        resp = handle_message(msg)
        if resp is not None:
            stdout.write(json.dumps(resp) + "\n")
            stdout.flush()
