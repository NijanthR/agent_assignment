"""Okapi BM25 keyword scoring. See SPEC-05."""

from __future__ import annotations

import math
from collections import Counter

from support_agent.rag.text import tokenize


class BM25Index:
    """Score documents against a query with Okapi BM25.

    Use `support_agent.rag.text.tokenize` for both documents and queries.
    """

    def __init__(self, documents: list[str], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._doc_tf: list[Counter[str]] = []
        self._doc_len: list[int] = []
        df: Counter[str] = Counter()

        for doc in documents:
            tokens = tokenize(doc)
            tf = Counter(tokens)
            self._doc_tf.append(tf)
            self._doc_len.append(len(tokens))
            for term in tf:
                df[term] += 1

        self._n = len(documents)
        self._avg_len = (sum(self._doc_len) / self._n) if self._n else 0.0
        self._idf: dict[str, float] = {
            term: math.log(1.0 + (self._n - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def scores(self, query: str) -> list[float]:
        """Return one score per document, in the order the documents were given."""
        if self._n == 0:
            return []
        q_tokens = tokenize(query)
        if not q_tokens or self._avg_len == 0.0:
            return [0.0] * self._n

        results: list[float] = []
        for tf_map, doc_len in zip(self._doc_tf, self._doc_len, strict=True):
            total = 0.0
            norm = 1.0 - self.b + self.b * (doc_len / self._avg_len)
            for term in q_tokens:
                idf = self._idf.get(term)
                if idf is None:
                    continue
                tf = tf_map.get(term, 0)
                if tf == 0:
                    continue
                total += idf * tf * (self.k1 + 1.0) / (tf + self.k1 * norm)
            results.append(total)
        return results
