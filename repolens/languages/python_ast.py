"""Parser-backed Python extractor built on the standard-library ``ast``.

Produces exact symbols (functions, async functions, classes, methods, and
module-level constants), imports, and intra-module call edges. On a syntax
error it degrades to an empty map rather than raising, so a single unparseable
file never breaks a pack.
"""

from __future__ import annotations

import ast
from typing import List

from .base import CallEdge, Extractor, FileMap, Symbol


def _fmt_arguments(args: ast.arguments) -> str:
    try:
        return ast.unparse(args)
    except Exception:  # pragma: no cover - very old/edge nodes
        return ", ".join(a.arg for a in args.args)


def _returns(node) -> str:
    ann = getattr(node, "returns", None)
    if ann is None:
        return ""
    try:
        return " -> " + ast.unparse(ann)
    except Exception:  # pragma: no cover
        return ""


class PythonExtractor(Extractor):
    language = "python"
    extensions = (".py", ".pyi")
    exact = True

    def extract(self, source: str, path: str) -> FileMap:
        fmap = self._empty(path)
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return fmap

        symbols: List[Symbol] = []
        imports: List[str] = []
        calls: List[CallEdge] = []

        def end_line(node) -> int:
            return getattr(node, "end_lineno", None) or getattr(node, "lineno", 0)

        def func_signature(node, parent: str) -> str:
            prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
            return f"{prefix}{node.name}({_fmt_arguments(node.args)}){_returns(node)}"

        def collect_calls(node, caller_qual: str):
            for child in ast.walk(node):
                if isinstance(child, ast.Call):
                    callee = _call_name(child.func)
                    if callee:
                        calls.append(CallEdge(caller=caller_qual, callee=callee))

        def visit_body(body, parent: str):
            for node in body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    kind = "method" if parent else "function"
                    sym = Symbol(
                        name=node.name,
                        kind=kind,
                        signature=func_signature(node, parent),
                        lineno=node.lineno,
                        end_lineno=end_line(node),
                        parent=parent,
                    )
                    symbols.append(sym)
                    collect_calls(node, sym.qualname)
                    # Nested defs (closures / nested classes)
                    visit_body(node.body, sym.qualname)
                elif isinstance(node, ast.ClassDef):
                    bases = ", ".join(_safe_unparse(b) for b in node.bases)
                    sig = f"class {node.name}" + (f"({bases})" if bases else "")
                    sym = Symbol(
                        name=node.name,
                        kind="class",
                        signature=sig,
                        lineno=node.lineno,
                        end_lineno=end_line(node),
                        parent=parent,
                    )
                    symbols.append(sym)
                    visit_body(node.body, sym.qualname)
                elif isinstance(node, (ast.Assign, ast.AnnAssign)) and not parent:
                    for name in _assign_names(node):
                        symbols.append(
                            Symbol(
                                name=name,
                                kind="const" if name.isupper() else "var",
                                signature=name,
                                lineno=node.lineno,
                                end_lineno=end_line(node),
                                parent=parent,
                            )
                        )

        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                level = "." * (node.level or 0)
                base = f"{level}{module}" if module else level
                for alias in node.names:
                    imports.append(f"{base}.{alias.name}" if base else alias.name)

        visit_body(tree.body, "")

        fmap.symbols = symbols
        fmap.imports = imports
        fmap.calls = calls
        return fmap


def _safe_unparse(node) -> str:
    try:
        return ast.unparse(node)
    except Exception:  # pragma: no cover
        return getattr(node, "id", "?")


def _assign_names(node) -> List[str]:
    names: List[str] = []
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    for t in targets:
        if isinstance(t, ast.Name):
            names.append(t.id)
        elif isinstance(t, (ast.Tuple, ast.List)):
            for elt in t.elts:
                if isinstance(elt, ast.Name):
                    names.append(elt.id)
    return names


def _call_name(func) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""
