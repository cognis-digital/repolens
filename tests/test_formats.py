"""Tests for the output formatters."""

import json
import xml.dom.minidom as minidom

import pytest

from repolens import pack_repo, render
from repolens.formats import (
    available_formats,
    to_dict,
    to_json,
    to_markdown,
    to_text,
    to_xml,
)


@pytest.fixture
def pack(sample_repo):
    return pack_repo(sample_repo, budget=1500, query="server")


ALL_FORMATS = ["text", "json", "markdown", "md", "xml"]


@pytest.mark.parametrize("fmt", ALL_FORMATS)
def test_render_nonempty(pack, fmt):
    out = render(pack, fmt)
    assert isinstance(out, str)
    assert out


@pytest.mark.parametrize("fmt", ALL_FORMATS)
def test_render_ends_with_newline(pack, fmt):
    assert render(pack, fmt).endswith("\n")


@pytest.mark.parametrize("fmt", ALL_FORMATS)
def test_render_includes_digest(pack, fmt):
    assert pack.digest in render(pack, fmt)


def test_unknown_format_raises(pack):
    with pytest.raises(ValueError):
        render(pack, "yaml")


def test_available_formats():
    fmts = available_formats()
    assert "text" in fmts and "json" in fmts and "xml" in fmts


# --- JSON ------------------------------------------------------------------
def test_json_parses(pack):
    data = json.loads(to_json(pack))
    assert data["digest"] == pack.digest


def test_json_sorted_keys(pack):
    out = to_json(pack)
    data = json.loads(out)
    # reserialize with sort and compare
    assert out == json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False, separators=(",", ": ")) + "\n"


def test_json_has_files(pack):
    data = json.loads(to_json(pack))
    assert isinstance(data["files"], list)
    assert data["files"]


def test_json_file_fields(pack):
    data = json.loads(to_json(pack))
    f = data["files"][0]
    for key in ("path", "language", "level", "tokens", "content_hash", "size"):
        assert key in f


def test_json_provenance_included(pack):
    data = json.loads(to_json(pack))
    assert "provenance" in data
    assert data["provenance_verified"] is True


def test_json_no_manifest(pack):
    data = json.loads(to_json(pack, include_manifest=False))
    assert "provenance" not in data


def test_to_dict_structure(pack):
    d = to_dict(pack)
    assert d["repolens_version"] == 1
    assert "files" in d


# --- text ------------------------------------------------------------------
def test_text_has_header(pack):
    out = to_text(pack)
    assert out.startswith("# repolens context pack")


def test_text_provenance_section(pack):
    out = to_text(pack)
    assert "# provenance" in out
    assert "# head:" in out


def test_text_no_manifest(pack):
    out = to_text(pack, include_manifest=False)
    assert "# provenance" not in out


# --- markdown --------------------------------------------------------------
def test_markdown_headers(pack):
    out = to_markdown(pack)
    assert out.startswith("# repolens context pack")
    assert "## " in out


def test_markdown_code_fences(pack):
    out = to_markdown(pack)
    assert "```" in out


def test_markdown_provenance_table(pack):
    out = to_markdown(pack)
    assert "| index | size | content_hash | path |" in out


# --- xml -------------------------------------------------------------------
def test_xml_well_formed(pack):
    out = to_xml(pack)
    # Should parse without error
    minidom.parseString(out)


def test_xml_root_element(pack):
    out = to_xml(pack)
    assert out.lstrip().startswith("<context")


def test_xml_file_elements(pack):
    out = to_xml(pack)
    assert "<file " in out


def test_xml_provenance(pack):
    out = to_xml(pack)
    assert "<provenance>" in out
    assert "<head>" in out


def test_xml_escapes_special_chars(tmp_path):
    from .conftest import write_file

    write_file(str(tmp_path), "a.py", "x = '<tag> & \"quote\"'\n")
    pack = pack_repo(str(tmp_path))
    out = to_xml(pack)
    minidom.parseString(out)  # must still be valid


def test_xml_cdata_terminator_safe(tmp_path):
    from .conftest import write_file

    write_file(str(tmp_path), "a.py", "s = ']]>'\n")
    pack = pack_repo(str(tmp_path))
    out = to_xml(pack)
    minidom.parseString(out)


# --- cross-format determinism ---------------------------------------------
@pytest.mark.parametrize("fmt", ALL_FORMATS)
def test_render_deterministic(sample_repo, fmt):
    a = render(pack_repo(sample_repo, budget=1000), fmt)
    b = render(pack_repo(sample_repo, budget=1000), fmt)
    assert a == b


def test_omitted_file_shown_in_text(sample_repo):
    pack = pack_repo(sample_repo, budget=40)
    out = to_text(pack)
    assert "omitted" in out


def test_binary_shown_in_text(sample_repo):
    out = to_text(pack_repo(sample_repo))
    assert "binary" in out.lower()
