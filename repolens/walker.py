"""Repository walking, binary detection, and deterministic file discovery.

The walker yields repo-relative, forward-slash paths in a stable sorted order
so the same tree always produces the same sequence -- a prerequisite for
byte-identical packs. It is ``.gitignore``-aware (directories matched by
dir-only rules are pruned) and, by default, does not follow symlinks so a pack
can never escape the repository root.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Iterator, List, Optional

from .gitignore import GitignoreSpec, load_repo_gitignore

#: Bytes sampled from the head of a file for binary sniffing.
_SNIFF_BYTES = 8192


@dataclass
class DiscoveredFile:
    """A file selected by the walker."""

    relpath: str  # repo-relative, '/'-separated
    abspath: str
    size: int
    is_symlink: bool


def is_binary_bytes(data: bytes) -> bool:
    """Heuristically decide whether ``data`` is binary.

    A NUL byte in the sample is a strong binary signal. Otherwise we attempt a
    UTF-8 decode of the sample; if that fails, treat as binary. Empty input is
    considered text.
    """
    if not data:
        return False
    sample = data[:_SNIFF_BYTES]
    if b"\x00" in sample:
        return True
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError:
        # Allow a truncated multibyte char at the very end of the sample.
        try:
            sample[:-3].decode("utf-8")
            return False
        except UnicodeDecodeError:
            return True
    return False


def to_posix(path: str) -> str:
    return path.replace(os.sep, "/").replace("\\", "/")


class Walker:
    """Deterministic, gitignore-aware repository walker."""

    def __init__(
        self,
        root: str,
        spec: Optional[GitignoreSpec] = None,
        follow_symlinks: bool = False,
        respect_gitignore: bool = True,
        max_file_bytes: Optional[int] = None,
        include_binary: bool = False,
        extra_ignore: Optional[List[str]] = None,
    ):
        self.root = os.path.abspath(root)
        self.follow_symlinks = follow_symlinks
        self.respect_gitignore = respect_gitignore
        self.max_file_bytes = max_file_bytes
        self.include_binary = include_binary
        if spec is not None:
            self.spec = spec
        elif respect_gitignore:
            self.spec = load_repo_gitignore(self.root, extra_ignore)
        else:
            self.spec = GitignoreSpec.from_lines(extra_ignore or [])

    def _ignored(self, relpath: str, is_dir: bool) -> bool:
        # .git is always pruned regardless of respect flag.
        first = relpath.split("/", 1)[0]
        if first == ".git":
            return True
        if not self.respect_gitignore:
            return False
        return self.spec.is_ignored(relpath, is_dir=is_dir)

    def discover(self) -> List[DiscoveredFile]:
        """Return all selected files, sorted by relpath."""
        return sorted(self._iter(), key=lambda f: f.relpath)

    def _iter(self) -> Iterator[DiscoveredFile]:
        root = self.root
        if os.path.isfile(root):
            # Single-file target.
            rel = to_posix(os.path.basename(root))
            yield from self._maybe_file(rel, root)
            return

        for dirpath, dirnames, filenames in os.walk(root, followlinks=self.follow_symlinks):
            rel_dir = to_posix(os.path.relpath(dirpath, root))
            if rel_dir == ".":
                rel_dir = ""

            # Prune ignored / symlinked directories deterministically.
            keep = []
            for d in sorted(dirnames):
                child_rel = f"{rel_dir}/{d}" if rel_dir else d
                abschild = os.path.join(dirpath, d)
                if not self.follow_symlinks and os.path.islink(abschild):
                    continue
                if self._ignored(child_rel, is_dir=True):
                    continue
                keep.append(d)
            dirnames[:] = keep  # in-place mutation controls recursion

            for fn in sorted(filenames):
                rel = f"{rel_dir}/{fn}" if rel_dir else fn
                abspath = os.path.join(dirpath, fn)
                if not self.follow_symlinks and os.path.islink(abspath):
                    continue
                if self._ignored(rel, is_dir=False):
                    continue
                yield from self._maybe_file(rel, abspath)

    def _maybe_file(self, rel: str, abspath: str) -> Iterator[DiscoveredFile]:
        try:
            st = os.stat(abspath)
        except OSError:
            return
        if not os.path.isfile(abspath):
            return
        yield DiscoveredFile(
            relpath=rel,
            abspath=abspath,
            size=st.st_size,
            is_symlink=os.path.islink(abspath),
        )
