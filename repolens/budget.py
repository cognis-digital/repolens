"""Token budgeting with graceful degradation.

A pack must fit inside an exact token budget. repolens degrades each file
through four levels, cheapest-last:

    FULL        -> the complete (redacted) file body
    SIGNATURES  -> imports plus one line per symbol signature
    NAMES       -> imports plus a flat list of symbol names
    OMIT        -> nothing emitted (still recorded in provenance)

The budgeter walks files in priority order (relevance, then path) and assigns
each the richest level that still fits the remaining budget, continuing past
files that don't fit so smaller, lower-detail entries downstream can still be
included. The algorithm is greedy and fully deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Callable, Dict, List, Optional

from .languages.base import FileMap, Symbol


class Level(IntEnum):
    OMIT = 0
    NAMES = 1
    SIGNATURES = 2
    FULL = 3

    @property
    def label(self) -> str:
        return {
            Level.FULL: "full",
            Level.SIGNATURES: "signatures",
            Level.NAMES: "names",
            Level.OMIT: "omit",
        }[self]


# Levels considered, richest first.
_ORDER = [Level.FULL, Level.SIGNATURES, Level.NAMES]


def render_signatures(fmap: FileMap) -> str:
    """Render a file's imports and per-symbol signature lines."""
    lines: List[str] = []
    if fmap.imports:
        lines.append("imports: " + ", ".join(fmap.imports))
    # Indent nested symbols by parent depth for readability.
    for sym in fmap.symbols:
        depth = sym.parent.count(".") + 1 if sym.parent else 0
        lines.append("  " * depth + sym.signature)
    return "\n".join(lines)


def render_names(fmap: FileMap) -> str:
    """Render a file's imports plus a flat, qualified symbol-name list."""
    lines: List[str] = []
    if fmap.imports:
        lines.append("imports: " + ", ".join(fmap.imports))
    names = [s.qualname for s in fmap.symbols]
    if names:
        lines.append("symbols: " + ", ".join(names))
    return "\n".join(lines)


def render_level(level: Level, content: str, fmap: FileMap) -> str:
    if level == Level.FULL:
        return content
    if level == Level.SIGNATURES:
        return render_signatures(fmap)
    if level == Level.NAMES:
        return render_names(fmap)
    return ""


@dataclass
class BudgetItem:
    """One file's candidate renderings and per-level token costs."""

    relpath: str
    content: str
    fmap: FileMap
    priority: int  # lower = more important
    costs: Dict[Level, int] = field(default_factory=dict)
    assigned: Level = Level.OMIT

    def cost(self, level: Level) -> int:
        return self.costs.get(level, 0)


def compute_costs(item: BudgetItem, count_tokens: Callable[[str], int], overhead: int = 0) -> None:
    """Populate ``item.costs`` for every level using ``count_tokens``.

    ``overhead`` is a flat per-file token surcharge (e.g. for a header/fence a
    formatter adds) so budgeting reflects real emitted size.
    """
    for level in _ORDER:
        text = render_level(level, item.content, item.fmap)
        item.costs[level] = (count_tokens(text) + overhead) if (text or level == Level.FULL) else 0
    item.costs[Level.OMIT] = 0


@dataclass
class BudgetResult:
    items: List[BudgetItem]
    budget: Optional[int]
    used: int

    @property
    def included(self) -> List[BudgetItem]:
        return [i for i in self.items if i.assigned != Level.OMIT]


def allocate(
    items: List[BudgetItem],
    budget: Optional[int],
    count_tokens: Callable[[str], int],
    overhead: int = 0,
) -> BudgetResult:
    """Assign a level to each item so total cost stays within ``budget``.

    ``items`` must already be in priority order. When ``budget`` is ``None`` the
    budget is unlimited and every file is emitted at FULL. The result preserves
    the input order.
    """
    for item in items:
        compute_costs(item, count_tokens, overhead)

    if budget is None:
        for item in items:
            item.assigned = Level.FULL
        used = sum(i.cost(Level.FULL) for i in items)
        return BudgetResult(items, None, used)

    remaining = budget
    used = 0
    for item in items:
        chosen = Level.OMIT
        for level in _ORDER:
            cost = item.cost(level)
            # Only select a level that actually produces content (cost > 0) and
            # fits the remaining budget. A level whose rendering is empty (e.g.
            # signatures of a plain text file with no symbols) is skipped so a
            # file is never "included" with nothing to show.
            if cost > 0 and cost <= remaining:
                chosen = level
                break
        item.assigned = chosen
        spent = item.cost(chosen)
        remaining -= spent
        used += spent
    return BudgetResult(items, budget, used)
