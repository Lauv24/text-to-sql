"""Okapi BM25 with an inverted index, written by hand (numpy only).

score(q, d) = sum over query terms t of
    idf(t) * tf(t,d) * (k1 + 1) / (tf(t,d) + k1 * (1 - b + b * |d| / avgdl))

Reference: Robertson & Zaragoza (2009), "The Probabilistic Relevance Framework: BM25 and Beyond".

Two IDF formulas are offered:
  * "lucene"    : ln(1 + (N - df + 0.5) / (df + 0.5))   never negative; used by Lucene/Elasticsearch (default)
  * "robertson" : ln((N - df + 0.5) / (df + 0.5))       classic form; negative for terms in > half the docs
"""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

import numpy as np


class BM25:
    def __init__(self, k1: float = 1.2, b: float = 0.75, idf: str = "lucene"):
        if idf not in ("lucene", "robertson"):
            raise ValueError("idf must be 'lucene' or 'robertson'")
        self.k1, self.b, self.idf_kind = k1, b, idf
        self.n_docs = 0
        self.doc_len = np.zeros(0, dtype=np.float32)
        self.avgdl = 0.0
        # term -> (doc indices, term frequencies), both int32 arrays sorted by doc index
        self.postings: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self.idf: dict[str, float] = {}

    # ------------------------------------------------------------------ build
    def fit(self, corpus_tokens: list[list[str]]) -> "BM25":
        self.n_docs = len(corpus_tokens)
        self.doc_len = np.array([len(d) for d in corpus_tokens], dtype=np.float32)
        self.avgdl = float(self.doc_len.mean()) if self.n_docs else 0.0
        docs: dict[str, list[int]] = {}
        tfs: dict[str, list[int]] = {}
        for i, toks in enumerate(corpus_tokens):
            for term, tf in Counter(toks).items():
                docs.setdefault(term, []).append(i)
                tfs.setdefault(term, []).append(tf)
        self.postings = {t: (np.array(docs[t], dtype=np.int32), np.array(tfs[t], dtype=np.int32)) for t in docs}
        self.idf = {t: self._idf(len(d)) for t, (d, _) in self.postings.items()}
        return self

    def _idf(self, df: int) -> float:
        x = (self.n_docs - df + 0.5) / (df + 0.5)
        return math.log1p(x) if self.idf_kind == "lucene" else math.log(x)

    # ------------------------------------------------------------------ query
    def scores(self, query_tokens: list[str]) -> np.ndarray:
        """BM25 score of every document. A term repeated in the query counts once per repeat."""
        out = np.zeros(self.n_docs, dtype=np.float64)
        if self.n_docs == 0:
            return out
        norm = self.k1 * (1.0 - self.b + self.b * self.doc_len / self.avgdl)  # per-doc denominator part
        for term, qtf in Counter(query_tokens).items():
            post = self.postings.get(term)
            if post is None:
                continue
            idx, tf = post
            tf = tf.astype(np.float64)
            out[idx] += qtf * self.idf[term] * tf * (self.k1 + 1.0) / (tf + norm[idx])
        return out

    def search(self, query_tokens: list[str], k: int = 10) -> list[tuple[int, float]]:
        """Top-k (doc index, score), best first. Documents with score 0 are not returned."""
        s = self.scores(query_tokens)
        k = min(k, self.n_docs)
        if k <= 0:
            return []
        top = np.argpartition(-s, k - 1)[:k]
        top = top[np.lexsort((top, -s[top]))]  # by score desc, ties by index
        return [(int(i), float(s[i])) for i in top if s[i] != 0.0]

    # ------------------------------------------------------------------ persistence
    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)
        terms = sorted(self.postings)
        lens = np.array([len(self.postings[t][0]) for t in terms], dtype=np.int64)
        np.savez_compressed(
            path / "bm25.npz",
            doc_len=self.doc_len,
            offsets=np.concatenate([[0], np.cumsum(lens)]),
            docs=np.concatenate([self.postings[t][0] for t in terms]) if terms else np.zeros(0, np.int32),
            tfs=np.concatenate([self.postings[t][1] for t in terms]) if terms else np.zeros(0, np.int32),
        )
        (path / "bm25.json").write_text(json.dumps(
            {"k1": self.k1, "b": self.b, "idf": self.idf_kind, "terms": terms}), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "BM25":
        path = Path(path)
        meta = json.loads((path / "bm25.json").read_text(encoding="utf-8"))
        z = np.load(path / "bm25.npz")
        self = cls(meta["k1"], meta["b"], meta["idf"])
        self.doc_len = z["doc_len"]
        self.n_docs = len(self.doc_len)
        self.avgdl = float(self.doc_len.mean()) if self.n_docs else 0.0
        off = z["offsets"]
        self.postings = {t: (z["docs"][off[i]:off[i + 1]], z["tfs"][off[i]:off[i + 1]])
                         for i, t in enumerate(meta["terms"])}
        self.idf = {t: self._idf(len(d)) for t, (d, _) in self.postings.items()}
        return self
