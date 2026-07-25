"""Tests for the minimal JSON-RPC/stdio MCP server."""

import io
import json

import pytest

from repolens.mcp_server import (
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    PROTOCOL_VERSION,
    handle_message,
    serve_stdio,
)


def req(id_, method, params=None):
    m = {"jsonrpc": "2.0", "id": id_, "method": method}
    if params is not None:
        m["params"] = params
    return m


def test_initialize():
    resp = handle_message(req(1, "initialize"))
    assert resp["result"]["protocolVersion"] == PROTOCOL_VERSION
    assert resp["result"]["serverInfo"]["name"] == "repolens"


def test_initialize_has_capabilities():
    resp = handle_message(req(1, "initialize"))
    assert "tools" in resp["result"]["capabilities"]


def test_tools_list():
    resp = handle_message(req(2, "tools/list"))
    names = {t["name"] for t in resp["result"]["tools"]}
    assert "pack" in names
    assert "verify" in names


def test_tool_has_input_schema():
    resp = handle_message(req(2, "tools/list"))
    for tool in resp["result"]["tools"]:
        assert "inputSchema" in tool
        assert tool["inputSchema"]["type"] == "object"


def test_ping():
    resp = handle_message(req(3, "ping"))
    assert resp["result"] == {}


def test_unknown_method():
    resp = handle_message(req(4, "does/not/exist"))
    assert resp["error"]["code"] == METHOD_NOT_FOUND


def test_not_jsonrpc():
    resp = handle_message({"id": 1, "method": "x"})
    assert resp["error"]["code"] == INVALID_REQUEST


def test_notification_returns_none():
    assert handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_pack_tool_call(sample_repo):
    resp = handle_message(
        req(5, "tools/call", {"name": "pack", "arguments": {"path": sample_repo, "budget": 800}})
    )
    result = resp["result"]
    assert result["isError"] is False
    assert result["content"][0]["type"] == "text"
    assert result["structuredContent"]["digest"]


def test_pack_tool_returns_provenance(sample_repo):
    resp = handle_message(
        req(6, "tools/call", {"name": "pack", "arguments": {"path": sample_repo}})
    )
    prov = resp["result"]["structuredContent"]["provenance"]
    assert isinstance(prov, list)
    assert prov


@pytest.mark.parametrize("fmt", ["text", "json", "markdown", "xml"])
def test_pack_tool_formats(sample_repo, fmt):
    resp = handle_message(
        req(7, "tools/call", {"name": "pack", "arguments": {"path": sample_repo, "format": fmt, "budget": 600}})
    )
    assert resp["result"]["isError"] is False
    assert resp["result"]["content"][0]["text"]


def test_pack_tool_query(sample_repo):
    resp = handle_message(
        req(8, "tools/call", {"name": "pack", "arguments": {"path": sample_repo, "query": "server", "budget": 500}})
    )
    assert resp["result"]["structuredContent"]["stats"]["query"] == "server"


def test_pack_tool_missing_path():
    resp = handle_message(req(9, "tools/call", {"name": "pack", "arguments": {}}))
    assert resp["error"]["code"] == INVALID_PARAMS


def test_unknown_tool():
    resp = handle_message(req(10, "tools/call", {"name": "nope", "arguments": {}}))
    assert resp["error"]["code"] == INVALID_PARAMS


def test_verify_tool_ok(sample_repo):
    from repolens import pack_repo

    prov = pack_repo(sample_repo).manifest.to_list()
    resp = handle_message(req(11, "tools/call", {"name": "verify", "arguments": {"provenance": prov}}))
    assert resp["result"]["isError"] is False
    assert resp["result"]["structuredContent"]["ok"] is True


def test_verify_tool_detects_tamper(sample_repo):
    from repolens import pack_repo

    prov = pack_repo(sample_repo).manifest.to_list()
    prov[0]["content_hash"] = "tampered"
    resp = handle_message(req(12, "tools/call", {"name": "verify", "arguments": {"provenance": prov}}))
    assert resp["result"]["isError"] is True
    assert resp["result"]["structuredContent"]["ok"] is False


def test_verify_tool_missing_arg():
    resp = handle_message(req(13, "tools/call", {"name": "verify", "arguments": {}}))
    assert resp["error"]["code"] == INVALID_PARAMS


def test_response_has_matching_id():
    resp = handle_message(req(99, "tools/list"))
    assert resp["id"] == 99


def test_serve_stdio_loop(sample_repo):
    lines = [
        json.dumps(req(1, "initialize")),
        json.dumps(req(2, "tools/list")),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps(req(3, "tools/call", {"name": "pack", "arguments": {"path": sample_repo, "budget": 300}})),
    ]
    stdin = io.StringIO("\n".join(lines) + "\n")
    stdout = io.StringIO()
    serve_stdio(stdin=stdin, stdout=stdout)
    out_lines = [l for l in stdout.getvalue().splitlines() if l.strip()]
    # 3 requests get responses; the notification does not
    assert len(out_lines) == 3
    for l in out_lines:
        json.loads(l)


def test_serve_stdio_invalid_json():
    stdin = io.StringIO("not json\n")
    stdout = io.StringIO()
    serve_stdio(stdin=stdin, stdout=stdout)
    resp = json.loads(stdout.getvalue())
    assert resp["error"]["code"] == -32700


def test_serve_stdio_blank_lines_skipped():
    stdin = io.StringIO("\n\n" + json.dumps(req(1, "ping")) + "\n\n")
    stdout = io.StringIO()
    serve_stdio(stdin=stdin, stdout=stdout)
    out_lines = [l for l in stdout.getvalue().splitlines() if l.strip()]
    assert len(out_lines) == 1
