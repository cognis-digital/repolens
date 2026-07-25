"""Hash-chained provenance manifest.

Every file repolens reads produces one audit row:

    index, path, content_hash (sha256 of raw bytes), size (bytes)

Rows are chained: each row also stores the hash of the row before it, and its
own ``row_hash`` covers ``(index, path, content_hash, size, prev_hash)``. This
makes the manifest tamper-evident -- altering any field of any row, reordering
rows, inserting a row, or deleting a row breaks the chain from that point on,
which :meth:`Manifest.verify` detects and reports precisely.

The construction is deliberately simple and fully specified so an auditor can
recompute the chain by hand from the raw bytes of the repository.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, asdict
from typing import List, Optional

#: Sentinel used as the "previous hash" of the very first row. 64 zero hex
#: chars = the sha256 field width, so the chain is uniformly shaped.
GENESIS = "0" * 64


def sha256_hex(data: bytes) -> str:
    """Return the lowercase hex sha256 digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


def _row_hash(index: int, path: str, content_hash: str, size: int, prev_hash: str) -> str:
    """Compute the chained hash for a row.

    The pre-image is a newline-joined, unambiguous serialization of the row's
    fields plus the previous row's hash. Field order and separators are part of
    the on-disk contract and must not change without a format version bump.
    """
    preimage = "\n".join(
        [
            "repolens-provenance-v1",
            str(index),
            path,
            content_hash,
            str(size),
            prev_hash,
        ]
    ).encode("utf-8")
    return sha256_hex(preimage)


@dataclass(frozen=True)
class ProvenanceRow:
    """A single tamper-evident audit row."""

    index: int
    path: str
    content_hash: str
    size: int
    prev_hash: str
    row_hash: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class VerifyResult:
    """Outcome of :meth:`Manifest.verify`."""

    ok: bool
    #: Index of the first row that failed, or ``None`` when ``ok`` is True.
    first_bad_index: Optional[int] = None
    reason: str = ""

    def __bool__(self) -> bool:  # pragma: no cover - trivial
        return self.ok


class Manifest:
    """An append-only, hash-chained list of provenance rows."""

    def __init__(self) -> None:
        self._rows: List[ProvenanceRow] = []

    # -- construction -----------------------------------------------------
    def add(self, path: str, content: bytes) -> ProvenanceRow:
        """Hash ``content``, append a chained row for ``path``, return it."""
        index = len(self._rows)
        prev_hash = self._rows[-1].row_hash if self._rows else GENESIS
        content_hash = sha256_hex(content)
        size = len(content)
        rh = _row_hash(index, path, content_hash, size, prev_hash)
        row = ProvenanceRow(
            index=index,
            path=path,
            content_hash=content_hash,
            size=size,
            prev_hash=prev_hash,
            row_hash=rh,
        )
        self._rows.append(row)
        return row

    # -- access -----------------------------------------------------------
    @property
    def rows(self) -> List[ProvenanceRow]:
        return list(self._rows)

    def __len__(self) -> int:
        return len(self._rows)

    def __iter__(self):
        return iter(self._rows)

    @property
    def head(self) -> str:
        """Hash of the last row -- a single value that commits to the whole
        chain. Two manifests with the same head read identical byte streams in
        the same order."""
        return self._rows[-1].row_hash if self._rows else GENESIS

    # -- verification -----------------------------------------------------
    def verify(self) -> VerifyResult:
        """Recompute the chain and report the first inconsistency, if any."""
        prev = GENESIS
        for i, row in enumerate(self._rows):
            if row.index != i:
                return VerifyResult(False, i, f"row {i} has index {row.index}")
            if row.prev_hash != prev:
                return VerifyResult(False, i, f"row {i} prev_hash breaks the chain")
            expected = _row_hash(row.index, row.path, row.content_hash, row.size, prev)
            if expected != row.row_hash:
                return VerifyResult(False, i, f"row {i} row_hash does not match its fields")
            prev = row.row_hash
        return VerifyResult(True)

    # -- serialization ----------------------------------------------------
    def to_list(self) -> List[dict]:
        return [r.to_dict() for r in self._rows]

    @classmethod
    def from_rows(cls, rows) -> "Manifest":
        """Rebuild a manifest object from raw row dicts/objects *without*
        recomputing hashes -- used to load an untrusted manifest and then
        :meth:`verify` it."""
        m = cls()
        loaded: List[ProvenanceRow] = []
        for r in rows:
            if isinstance(r, ProvenanceRow):
                loaded.append(r)
            else:
                loaded.append(
                    ProvenanceRow(
                        index=int(r["index"]),
                        path=str(r["path"]),
                        content_hash=str(r["content_hash"]),
                        size=int(r["size"]),
                        prev_hash=str(r["prev_hash"]),
                        row_hash=str(r["row_hash"]),
                    )
                )
        m._rows = loaded
        return m
