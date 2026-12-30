import json
import os
import re
import threading
from pathlib import Path

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

RRF_K = 60


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _doc(case: dict) -> list[str]:
    fields = case["retrieval_fields"]
    return tokenize(" ".join(fields["bm25_keywords"]) + " " + fields["sanitized_matching_text"])


class HybridCaseIndex:
    def __init__(self, directory: str, embed):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.embed = embed
        self.lock = threading.Lock()
        self.cases, self.index, self.bm25 = [], None, None
        if (self.dir / "cases.faiss").exists():
            self.index = faiss.read_index(str(self.dir / "cases.faiss"))
            self.cases = json.loads((self.dir / "cases.json").read_text(encoding="utf-8"))
            if self.index.ntotal != len(self.cases):
                raise RuntimeError("Index and metadata are out of sync; rebuild the index")
            self.bm25 = BM25Okapi([_doc(c) for c in self.cases])

    def _vector(self, text: str) -> np.ndarray:
        vec = np.asarray(self.embed(text), dtype="float32").reshape(1, -1)
        faiss.normalize_L2(vec)
        return vec

    def add(self, cases: list[dict]) -> int:
        if not cases:
            return len(self.cases)
        vectors = np.vstack([self._vector(c["retrieval_fields"]["sanitized_matching_text"]) for c in cases])
        with self.lock:
            if self.index is None:
                self.index = faiss.IndexFlatIP(vectors.shape[1])
            self.index.add(vectors)
            self.cases += cases
            self.bm25 = BM25Okapi([_doc(c) for c in self.cases])
            faiss.write_index(self.index, str(self.dir / "cases.faiss"))
            tmp = self.dir / "cases.json.tmp"
            tmp.write_text(json.dumps(self.cases, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.dir / "cases.json")
        return len(self.cases)

    def search(self, keywords: list[str], text: str, top_k: int = 5) -> list[dict]:
        if not self.cases:
            return []
        query = self._vector(text)
        with self.lock:
            pool = min(len(self.cases), max(top_k * 3, 15))
            scores, ids = self.index.search(query, pool)
            cosine = {int(i): float(s) for i, s in zip(ids[0], scores[0]) if i != -1}
            tokens = tokenize(" ".join(keywords) + " " + text)
            bm25 = self.bm25.get_scores(tokens)
            wanted = set(tokens)
            # Cases sharing no term with the query get no sparse rank.
            sparse = [int(i) for i in np.argsort(bm25)[::-1] if wanted & set(_doc(self.cases[i]))][:pool]
            fused = {}
            for ranked in (list(cosine), sparse):
                for rank, i in enumerate(ranked, 1):
                    fused[i] = fused.get(i, 0.0) + 1 / (RRF_K + rank)
            return [
                {
                    "case": self.cases[i],
                    "rrf_score": round(score, 4),
                    "cosine_similarity": round(cosine[i], 4) if i in cosine else None,
                    "bm25_score": round(float(bm25[i]), 4),
                }
                for i, score in sorted(fused.items(), key=lambda x: -x[1])[:top_k]
            ]
