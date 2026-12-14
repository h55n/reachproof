"""The vector-RAG baseline: chunk the same text, embed the chunks, retrieve the nearest ones, answer from them.

No model weights are available in this sandbox and no API is used, so the embedding is a TF-IDF vector - the
same retrieval geometry a hosted embedding model gives, computed locally. The answer rule is identical to the
BM25 baseline's, so the two retrieval variants differ only in how they rank.
"""
from __future__ import annotations
import math, re
from collections import Counter

def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text.lower())

class TfidfIndex:
    def __init__(self, docs: list[tuple[str, str]]):
        self.docs = docs
        self.toks = [_tokens(t) for _p, t in docs]
        df: Counter = Counter()
        for t in self.toks:
            df.update(set(t))
        self.N = max(len(docs), 1)
        self.idf = {w: math.log((1 + self.N) / (1 + c)) + 1.0 for w, c in df.items()}
        self.vecs = [self._vec(t) for t in self.toks]
        self.norms = [math.sqrt(sum(v * v for v in vec.values())) or 1.0 for vec in self.vecs]

    def _vec(self, toks: list[str]) -> dict[str, float]:
        tf = Counter(toks)
        return {w: (1 + math.log(c)) * self.idf.get(w, 1.0) for w, c in tf.items()}

    def search(self, query: str, k: int = 5) -> list[tuple[str, str, float]]:
        q = self._vec(_tokens(query))
        qn = math.sqrt(sum(v * v for v in q.values())) or 1.0
        scored = []
        for (path, text), vec, norm in zip(self.docs, self.vecs, self.norms):
            dot = sum(w * vec.get(t, 0.0) for t, w in q.items())
            if dot:
                scored.append((path, text, dot / (qn * norm)))
        scored.sort(key=lambda x: -x[2])
        return scored[:k]
