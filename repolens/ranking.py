"""Keyless relevance ranking via BM25.

A small, dependency-free Okapi BM25 implementation used to order files against
a free-text query so a budgeted pack spends its tokens on what matters. Ties
are broken by document id (the file path) to keep ordering deterministic.

The optional "local embeddings" path described in the feature set is left as a
clearly marked extension point (:func:`embedding_rank`) that raises unless a
model is supplied -- BM25 is the always-available default and requires no keys,
downloads, or network.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")


def tokenize(text: str) -> List[str]:
    """Lowercase word tokenization used for both queries and documents."""
    return [t.lower() for t in _TOKEN_RE.findall(text)]


@dataclass
class BM25:
    """Okapi BM25 over a fixed corpus of documents.

    ``k1`` controls term-frequency saturation, ``b`` controls length
    normalization. Defaults match the widely used ``k1=1.5, b=0.75``.
    """

    corpus_tokens: List[List[str]]
    k1: float = 1.5
    b: float = 0.75

    def __post_init__(self) -> None:
        self.N = len(self.corpus_tokens)
        self.doc_len = [len(d) for d in self.corpus_tokens]
        self.avgdl = (sum(self.doc_len) / self.N) if self.N else 0.0
        self.tf: List[Dict[str, int]] = []
        df: Dict[str, int] = {}
        for doc in self.corpus_tokens:
            counts: Dict[str, int] = {}
            for tok in doc:
                counts[tok] = counts.get(tok, 0) + 1
            self.tf.append(counts)
            for tok in counts:
                df[tok] = df.get(tok, 0) + 1
        self.df = df

    def idf(self, term: str) -> float:
        n_q = self.df.get(term, 0)
        # BM25 idf with +1 to stay non-negative.
        return math.log(1 + (self.N - n_q + 0.5) / (n_q + 0.5))

    def score(self, query_tokens: Sequence[str], index: int) -> float:
        if self.avgdl == 0:
            return 0.0
        counts = self.tf[index]
        dl = self.doc_len[index]
        s = 0.0
        for term in query_tokens:
            f = counts.get(term, 0)
            if f == 0:
                continue
            idf = self.idf(term)
            denom = f + self.k1 * (1 - self.b + self.b * dl / self.avgdl)
            s += idf * (f * (self.k1 + 1)) / denom
        return s

    def rank(self, query: str) -> List[Tuple[int, float]]:
        """Return ``(index, score)`` pairs sorted by score desc, index asc."""
        q = tokenize(query)
        scored = [(i, self.score(q, i)) for i in range(self.N)]
        scored.sort(key=lambda pair: (-pair[1], pair[0]))
        return scored


def rank_documents(query: str, documents: Sequence[str]) -> List[Tuple[int, float]]:
    """Convenience wrapper: BM25-rank raw ``documents`` against ``query``."""
    bm = BM25([tokenize(d) for d in documents])
    return bm.rank(query)


def embedding_rank(query, documents, model=None):  # pragma: no cover - extension point
    """Extension point for optional local-embedding ranking.

    repolens ships BM25 as the default keyless ranker. A local embedding model
    can be plugged in here without touching the rest of the pipeline; until one
    is supplied this raises, so callers never silently fall back to a different
    algorithm.
    """
    if model is None:
        raise NotImplementedError(
            "embedding_rank requires a local embedding model; BM25 is the default ranker"
        )
    return model.rank(query, documents)
