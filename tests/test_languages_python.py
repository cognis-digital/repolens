"""Tests for the AST-backed Python extractor."""

import pytest

from repolens.languages import extract_map
from repolens.languages.python_ast import PythonExtractor
from .conftest import PY_SOURCE


@pytest.fixture
def pymap():
    return extract_map(PY_SOURCE, "mod.py")


def test_language_is_python(pymap):
    assert pymap.language == "python"


def test_exact_flag(pymap):
    assert pymap.exact is True


@pytest.mark.parametrize(
    "name,kind",
    [
        ("top_level", "function"),
        ("fetch", "function"),
        ("Widget", "class"),
        ("method", "method"),
        ("amethod", "method"),
        ("Inner", "class"),
        ("deep", "method"),
        ("CONST_VALUE", "const"),
    ],
)
def test_symbol_present(pymap, name, kind):
    matches = [s for s in pymap.symbols if s.name == name]
    assert matches, f"{name} not found"
    assert any(s.kind == kind for s in matches)


@pytest.mark.parametrize(
    "imp",
    ["os", "sys", "collections.OrderedDict", ".local.helper"],
)
def test_imports(pymap, imp):
    assert imp in pymap.imports


def test_async_signature():
    fmap = extract_map("async def go(x):\n    pass\n", "m.py")
    sig = fmap.symbols[0].signature
    assert sig.startswith("async def go(")


def test_return_annotation_in_signature(pymap):
    top = [s for s in pymap.symbols if s.name == "top_level"][0]
    assert "-> int" in top.signature


def test_class_bases_in_signature(pymap):
    widget = [s for s in pymap.symbols if s.name == "Widget"][0]
    assert "Base" in widget.signature and "Mixin" in widget.signature


def test_method_parent_qualname(pymap):
    method = [s for s in pymap.symbols if s.name == "method"][0]
    assert method.parent == "Widget"
    assert method.qualname == "Widget.method"


def test_nested_class_qualname(pymap):
    deep = [s for s in pymap.symbols if s.name == "deep"][0]
    assert deep.qualname == "Widget.Inner.deep"


def test_call_edges_present(pymap):
    edges = {(e.caller, e.callee) for e in pymap.calls}
    assert ("top_level", "helper") in edges
    assert ("Widget.method", "top_level") in edges


def test_call_edge_attribute_call(pymap):
    edges = {(e.caller, e.callee) for e in pymap.calls}
    assert ("Widget.method", "helper") in edges  # self.helper() -> helper


def test_line_numbers_positive(pymap):
    for s in pymap.symbols:
        assert s.lineno >= 1
        assert s.end_lineno >= s.lineno


def test_syntax_error_returns_empty():
    fmap = extract_map("def broken(:\n", "bad.py")
    assert fmap.symbols == []
    assert fmap.imports == []


def test_empty_source():
    fmap = extract_map("", "empty.py")
    assert fmap.symbols == []


def test_const_vs_var():
    fmap = extract_map("MAX = 1\nlower = 2\n", "m.py")
    kinds = {s.name: s.kind for s in fmap.symbols}
    assert kinds["MAX"] == "const"
    assert kinds["lower"] == "var"


def test_tuple_assignment():
    fmap = extract_map("a, b = 1, 2\n", "m.py")
    names = {s.name for s in fmap.symbols}
    assert {"a", "b"} <= names


def test_annotated_assignment():
    fmap = extract_map("count: int = 0\n", "m.py")
    assert any(s.name == "count" for s in fmap.symbols)


def test_from_import_relative_levels():
    fmap = extract_map("from ..pkg import thing\n", "m.py")
    assert any("thing" in i for i in fmap.imports)


def test_import_as():
    fmap = extract_map("import numpy as np\n", "m.py")
    assert "numpy" in fmap.imports


def test_extractor_extensions():
    ex = PythonExtractor()
    assert ".py" in ex.extensions


def test_symbol_names_helper(pymap):
    assert "Widget" in pymap.symbol_names()


def test_top_level_symbols_excludes_methods(pymap):
    tops = {s.name for s in pymap.top_level_symbols()}
    assert "Widget" in tops
    assert "method" not in tops


@pytest.mark.parametrize(
    "src,count",
    [
        ("def a(): pass\ndef b(): pass\n", 2),
        ("class C: pass\n", 1),
        ("x = 1\ny = 2\nz = 3\n", 3),
    ],
)
def test_symbol_counts(src, count):
    fmap = extract_map(src, "m.py")
    assert len(fmap.symbols) == count


def test_pyi_extension():
    fmap = extract_map("def stub() -> int: ...\n", "types.pyi")
    assert fmap.language == "python"
    assert any(s.name == "stub" for s in fmap.symbols)
