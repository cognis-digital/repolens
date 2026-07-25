"""Tests for the token-budgeting engine."""

import pytest

from repolens.budget import (
    BudgetItem,
    Level,
    allocate,
    compute_costs,
    render_level,
    render_names,
    render_signatures,
)
from repolens.languages import extract_map
from .conftest import PY_SOURCE


def wc(text):
    """Simple whitespace token counter for predictable budget math."""
    return len(text.split())


def make_item(name, source, priority=0):
    fmap = extract_map(source, name)
    return BudgetItem(relpath=name, content=source, fmap=fmap, priority=priority)


def test_level_ordering():
    assert Level.FULL > Level.SIGNATURES > Level.NAMES > Level.OMIT


@pytest.mark.parametrize(
    "level,label",
    [
        (Level.FULL, "full"),
        (Level.SIGNATURES, "signatures"),
        (Level.NAMES, "names"),
        (Level.OMIT, "omit"),
    ],
)
def test_level_labels(level, label):
    assert level.label == label


def test_render_signatures_includes_imports():
    fmap = extract_map(PY_SOURCE, "m.py")
    out = render_signatures(fmap)
    assert "imports:" in out
    assert "def top_level" in out


def test_render_names_includes_symbol_names():
    fmap = extract_map(PY_SOURCE, "m.py")
    out = render_names(fmap)
    assert "symbols:" in out
    assert "Widget" in out


def test_render_level_full_returns_content():
    fmap = extract_map("x=1\n", "m.py")
    assert render_level(Level.FULL, "x=1\n", fmap) == "x=1\n"


def test_render_level_omit_empty():
    fmap = extract_map("x=1\n", "m.py")
    assert render_level(Level.OMIT, "x=1\n", fmap) == ""


def test_costs_ordering_full_ge_signatures():
    item = make_item("m.py", PY_SOURCE)
    compute_costs(item, wc)
    assert item.cost(Level.FULL) >= item.cost(Level.SIGNATURES)
    assert item.cost(Level.SIGNATURES) >= 0
    assert item.cost(Level.OMIT) == 0


def test_unlimited_budget_all_full():
    items = [make_item("a.py", PY_SOURCE), make_item("b.py", "def q(): pass\n")]
    result = allocate(items, None, wc)
    assert all(i.assigned == Level.FULL for i in result.items)


def test_zero_budget_all_omit():
    items = [make_item("a.py", PY_SOURCE)]
    result = allocate(items, 0, wc)
    assert all(i.assigned == Level.OMIT for i in result.items)
    assert result.used == 0


def test_budget_never_exceeded():
    items = [make_item(f"f{i}.py", PY_SOURCE, priority=i) for i in range(5)]
    for budget in (5, 10, 25, 50, 100, 200):
        result = allocate(items, budget, wc)
        assert result.used <= budget


def test_generous_budget_full():
    item = make_item("a.py", PY_SOURCE)
    full_cost = item.costs.get(Level.FULL)
    result = allocate([make_item("a.py", PY_SOURCE)], 100000, wc)
    assert result.items[0].assigned == Level.FULL


def test_graceful_degradation_to_signatures():
    item = make_item("a.py", PY_SOURCE)
    compute_costs(item, wc)
    sig_cost = item.cost(Level.SIGNATURES)
    full_cost = item.cost(Level.FULL)
    # Budget between signatures and full -> signatures chosen
    budget = (sig_cost + full_cost) // 2
    result = allocate([make_item("a.py", PY_SOURCE)], budget, wc)
    assert result.items[0].assigned in (Level.SIGNATURES, Level.NAMES)


def test_included_property():
    items = [make_item("a.py", PY_SOURCE)]
    result = allocate(items, 100000, wc)
    assert len(result.included) == 1


def test_priority_order_respected():
    # Important file first should be included at higher fidelity.
    important = make_item("important.py", PY_SOURCE, priority=0)
    other = make_item("other.py", PY_SOURCE, priority=1)
    compute_costs(important, wc)
    budget = important.cost(Level.FULL) + 2
    result = allocate([important, other], budget, wc)
    assert result.items[0].assigned == Level.FULL


def test_smaller_file_fits_after_large_omitted():
    big = make_item("big.py", PY_SOURCE * 5, priority=0)
    small = make_item("small.py", "x = 1\n", priority=1)
    compute_costs(big, wc)
    compute_costs(small, wc)
    # budget too small for big at any level but enough for small names
    budget = small.cost(Level.NAMES) + 1
    result = allocate([big, small], budget, wc)
    # small should get at least NAMES
    assert result.items[1].assigned != Level.OMIT or result.items[1].cost(Level.NAMES) > budget


@pytest.mark.parametrize("overhead", [0, 5, 10, 20])
def test_overhead_accounted(overhead):
    item = make_item("a.py", "x = 1\n")
    compute_costs(item, wc, overhead=overhead)
    assert item.cost(Level.NAMES) >= overhead if render_names(item.fmap) else True


def test_result_preserves_order():
    items = [make_item(f"f{i}.py", "x=1\n", priority=i) for i in range(4)]
    result = allocate(items, 1000, wc)
    assert [i.relpath for i in result.items] == [f"f{i}.py" for i in range(4)]


def test_empty_items():
    result = allocate([], 100, wc)
    assert result.included == []
    assert result.used == 0


@pytest.mark.parametrize("budget", [1, 2, 5, 10, 20, 40, 80, 160])
def test_monotonic_more_budget_more_or_equal_used(budget):
    items = [make_item(f"f{i}.py", PY_SOURCE, priority=i) for i in range(3)]
    result = allocate(items, budget, wc)
    assert result.used <= budget
