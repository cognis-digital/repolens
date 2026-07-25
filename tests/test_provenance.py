"""Tests for the hash-chained provenance manifest."""

import dataclasses

import pytest

from repolens.provenance import (
    GENESIS,
    Manifest,
    ProvenanceRow,
    sha256_hex,
)


def build(n):
    m = Manifest()
    for i in range(n):
        m.add(f"file{i}.txt", f"content-{i}".encode("utf-8"))
    return m


def test_empty_manifest_head_is_genesis():
    assert Manifest().head == GENESIS


def test_empty_manifest_verifies():
    assert Manifest().verify().ok


@pytest.mark.parametrize("n", [1, 2, 3, 5, 10, 25, 100])
def test_chain_verifies_for_various_sizes(n):
    assert build(n).verify().ok


@pytest.mark.parametrize("n", [1, 2, 3, 5, 10])
def test_length_matches(n):
    assert len(build(n)) == n


def test_first_prev_hash_is_genesis():
    m = build(3)
    assert m.rows[0].prev_hash == GENESIS


@pytest.mark.parametrize("n", [2, 3, 5, 8])
def test_prev_hash_links_to_previous_row_hash(n):
    m = build(n)
    rows = m.rows
    for i in range(1, n):
        assert rows[i].prev_hash == rows[i - 1].row_hash


def test_content_hash_matches_sha256():
    m = Manifest()
    row = m.add("x.txt", b"hello")
    assert row.content_hash == sha256_hex(b"hello")
    assert row.size == 5


def test_head_equals_last_row_hash():
    m = build(4)
    assert m.head == m.rows[-1].row_hash


def test_index_increments():
    m = build(6)
    assert [r.index for r in m.rows] == list(range(6))


def test_same_inputs_same_head():
    assert build(5).head == build(5).head


def test_different_content_different_head():
    a = Manifest()
    a.add("f", b"one")
    b = Manifest()
    b.add("f", b"two")
    assert a.head != b.head


def test_different_order_different_head():
    a = Manifest()
    a.add("f1", b"x")
    a.add("f2", b"y")
    b = Manifest()
    b.add("f2", b"y")
    b.add("f1", b"x")
    assert a.head != b.head


# --- tamper detection ------------------------------------------------------
def _rows_to_dicts(m):
    return [dict(r.to_dict()) for r in m.rows]


@pytest.mark.parametrize("field", ["path", "content_hash", "size"])
def test_tamper_field_detected(field):
    m = build(5)
    rows = _rows_to_dicts(m)
    if field == "size":
        rows[2]["size"] = rows[2]["size"] + 1
    else:
        rows[2][field] = "tampered"
    reloaded = Manifest.from_rows(rows)
    res = reloaded.verify()
    assert not res.ok
    assert res.first_bad_index == 2


def test_tamper_row_hash_detected():
    m = build(4)
    rows = _rows_to_dicts(m)
    rows[1]["row_hash"] = "0" * 64
    res = Manifest.from_rows(rows).verify()
    assert not res.ok
    assert res.first_bad_index == 1


def test_reorder_rows_detected():
    m = build(4)
    rows = _rows_to_dicts(m)
    rows[1], rows[2] = rows[2], rows[1]
    res = Manifest.from_rows(rows).verify()
    assert not res.ok


def test_deleted_row_detected():
    m = build(5)
    rows = _rows_to_dicts(m)
    del rows[2]
    res = Manifest.from_rows(rows).verify()
    assert not res.ok


def test_inserted_row_detected():
    m = build(3)
    rows = _rows_to_dicts(m)
    extra = dict(rows[0])
    extra["path"] = "evil.txt"
    rows.insert(1, extra)
    res = Manifest.from_rows(rows).verify()
    assert not res.ok


def test_wrong_index_detected():
    m = build(3)
    rows = _rows_to_dicts(m)
    rows[1]["index"] = 99
    res = Manifest.from_rows(rows).verify()
    assert not res.ok
    assert res.first_bad_index == 1


@pytest.mark.parametrize("bad_index", [0, 1, 2, 3, 4])
def test_tamper_reports_correct_first_bad_index(bad_index):
    m = build(5)
    rows = _rows_to_dicts(m)
    rows[bad_index]["content_hash"] = "deadbeef"
    res = Manifest.from_rows(rows).verify()
    assert res.first_bad_index == bad_index


def test_verifyresult_bool():
    assert bool(Manifest().verify()) is True


def test_row_is_frozen():
    m = build(1)
    with pytest.raises(dataclasses.FrozenInstanceError):
        m.rows[0].path = "new"  # type: ignore[misc]


def test_from_rows_accepts_row_objects():
    m = build(3)
    reloaded = Manifest.from_rows(m.rows)
    assert reloaded.verify().ok
    assert reloaded.head == m.head


def test_to_list_roundtrip():
    m = build(4)
    data = m.to_list()
    assert isinstance(data, list)
    assert all(isinstance(d, dict) for d in data)
    assert Manifest.from_rows(data).verify().ok


def test_empty_content_hashes():
    m = Manifest()
    row = m.add("empty", b"")
    assert row.size == 0
    assert row.content_hash == sha256_hex(b"")
    assert m.verify().ok


def test_iter_yields_rows():
    m = build(3)
    assert [r.index for r in m] == [0, 1, 2]


def test_provenancerow_to_dict_keys():
    m = build(1)
    d = m.rows[0].to_dict()
    assert set(d) == {"index", "path", "content_hash", "size", "prev_hash", "row_hash"}
