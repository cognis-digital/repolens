"""Tests for the heuristic JS/TS/Go/Rust/Java extractors."""

import pytest

from repolens.languages import extract_map, language_for, supported_extensions
from repolens.languages.registry import extractor_for
from .conftest import (
    GO_SOURCE,
    JAVA_SOURCE,
    JS_SOURCE,
    RUST_SOURCE,
    TS_SOURCE,
)


# --- extension / language mapping -----------------------------------------
@pytest.mark.parametrize(
    "path,lang",
    [
        ("a.py", "python"),
        ("a.pyi", "python"),
        ("a.js", "javascript"),
        ("a.jsx", "javascript"),
        ("a.mjs", "javascript"),
        ("a.ts", "javascript"),
        ("a.tsx", "javascript"),
        ("a.go", "go"),
        ("a.rs", "rust"),
        ("a.java", "java"),
        ("a.txt", "text"),
        ("a.md", "text"),
        ("noext", "text"),
    ],
)
def test_language_for(path, lang):
    assert language_for(path) == lang


def test_supported_extensions_nonempty():
    exts = supported_extensions()
    assert ".py" in exts and ".go" in exts and ".rs" in exts


def test_extractor_for_unknown_none():
    assert extractor_for("a.unknownext") is None


def test_unsupported_returns_text_map():
    fmap = extract_map("plain text", "notes.txt")
    assert fmap.language == "text"
    assert fmap.symbols == []


# --- JavaScript ------------------------------------------------------------
JS_EXPECTED = [
    ("Service", "class"),
    ("compute", "function"),
    ("main", "function"),
    ("arrow", "function"),
    ("loader", "function"),
]


@pytest.mark.parametrize("name,kind", JS_EXPECTED)
def test_js_symbols(name, kind):
    fmap = extract_map(JS_SOURCE, "app.js")
    matches = [s for s in fmap.symbols if s.name == name]
    assert matches, f"{name} missing"
    assert any(s.kind == kind for s in matches)


@pytest.mark.parametrize("mod", ["fs", "path", "lodash", "./thing"])
def test_js_imports(mod):
    fmap = extract_map(JS_SOURCE, "app.js")
    assert mod in fmap.imports


def test_js_not_exact():
    assert extract_map(JS_SOURCE, "app.js").exact is False


# --- TypeScript ------------------------------------------------------------
TS_EXPECTED = [
    ("Repo", "interface"),
    ("Id", "type"),
    ("Mode", "enum"),
    ("Store", "class"),
    ("build", "function"),
    ("handler", "function"),
]


@pytest.mark.parametrize("name,kind", TS_EXPECTED)
def test_ts_symbols(name, kind):
    fmap = extract_map(TS_SOURCE, "app.ts")
    matches = [s for s in fmap.symbols if s.name == name]
    assert matches, f"{name} missing"
    assert any(s.kind == kind for s in matches)


@pytest.mark.parametrize("mod", ["./config", "./api"])
def test_ts_imports(mod):
    fmap = extract_map(TS_SOURCE, "app.ts")
    assert mod in fmap.imports


# --- Go --------------------------------------------------------------------
GO_EXPECTED = [
    ("Server", "struct"),
    ("Handler", "interface"),
    ("New", "function"),
    ("Serve", "function"),
    ("generic", "function"),
]


@pytest.mark.parametrize("name,kind", GO_EXPECTED)
def test_go_symbols(name, kind):
    fmap = extract_map(GO_SOURCE, "server.go")
    matches = [s for s in fmap.symbols if s.name == name]
    assert matches, f"{name} missing"
    assert any(s.kind == kind for s in matches)


@pytest.mark.parametrize("mod", ["fmt", "net/http", "strings"])
def test_go_imports(mod):
    fmap = extract_map(GO_SOURCE, "server.go")
    assert mod in fmap.imports


def test_go_method_receiver():
    fmap = extract_map(GO_SOURCE, "server.go")
    assert any(s.name == "Serve" for s in fmap.symbols)


# --- Rust ------------------------------------------------------------------
RUST_EXPECTED = [
    ("Point", "struct"),
    ("Direction", "enum"),
    ("Shape", "trait"),
    ("distance", "function"),
    ("load", "function"),
    ("MAX_SIZE", "const"),
    ("GREETING", "const"),
]


@pytest.mark.parametrize("name,kind", RUST_EXPECTED)
def test_rust_symbols(name, kind):
    fmap = extract_map(RUST_SOURCE, "lib.rs")
    matches = [s for s in fmap.symbols if s.name == name]
    assert matches, f"{name} missing"
    assert any(s.kind == kind for s in matches)


def test_rust_imports():
    fmap = extract_map(RUST_SOURCE, "lib.rs")
    assert any("HashMap" in i for i in fmap.imports)
    assert any("Read" in i for i in fmap.imports)


# --- Java ------------------------------------------------------------------
JAVA_EXPECTED = [
    ("Calculator", "class"),
    ("add", "method"),
    ("create", "method"),
    ("Runnable2", "interface"),
    ("Level", "enum"),
]


@pytest.mark.parametrize("name,kind", JAVA_EXPECTED)
def test_java_symbols(name, kind):
    fmap = extract_map(JAVA_SOURCE, "Calculator.java")
    matches = [s for s in fmap.symbols if s.name == name]
    assert matches, f"{name} missing"
    assert any(s.kind == kind for s in matches)


@pytest.mark.parametrize("mod", ["java.util.List", "java.util.Map", "java.lang.Math.max"])
def test_java_imports(mod):
    fmap = extract_map(JAVA_SOURCE, "Calculator.java")
    assert mod in fmap.imports


# --- generic robustness ----------------------------------------------------
@pytest.mark.parametrize("path", ["a.js", "a.ts", "a.go", "a.rs", "a.java"])
def test_empty_source_no_crash(path):
    fmap = extract_map("", path)
    assert fmap.symbols == []
    assert fmap.imports == []


@pytest.mark.parametrize("path", ["a.js", "a.ts", "a.go", "a.rs", "a.java"])
def test_comment_only_no_symbols(path):
    fmap = extract_map("// just a comment\n// another\n", path)
    assert fmap.symbols == []


@pytest.mark.parametrize("path", ["a.js", "a.ts", "a.go", "a.rs", "a.java"])
def test_signatures_are_single_line(path):
    src = {"a.js": JS_SOURCE, "a.ts": TS_SOURCE, "a.go": GO_SOURCE, "a.rs": RUST_SOURCE, "a.java": JAVA_SOURCE}[path]
    fmap = extract_map(src, path)
    for s in fmap.symbols:
        assert "\n" not in s.signature


@pytest.mark.parametrize("path", ["a.js", "a.ts", "a.go", "a.rs", "a.java"])
def test_line_numbers_within_source(path):
    src = {"a.js": JS_SOURCE, "a.ts": TS_SOURCE, "a.go": GO_SOURCE, "a.rs": RUST_SOURCE, "a.java": JAVA_SOURCE}[path]
    n_lines = len(src.splitlines())
    fmap = extract_map(src, path)
    for s in fmap.symbols:
        assert 1 <= s.lineno <= n_lines


def test_imports_deduplicated_go():
    src = 'package m\nimport "fmt"\nimport "fmt"\n'
    fmap = extract_map(src, "m.go")
    assert fmap.imports.count("fmt") == 1


@pytest.mark.parametrize(
    "src,name",
    [
        ("export const x = () => 1;\n", "x"),
        ("const y = async () => {};\n", "y"),
        ("var z = function() {};\n", "z"),
        ("function* gen() {}\n", "gen"),
    ],
)
def test_js_function_forms(src, name):
    fmap = extract_map(src, "m.js")
    assert any(s.name == name for s in fmap.symbols)
