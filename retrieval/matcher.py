import json
import logging
import os
import re
import threading
from pathlib import Path

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

from schemas import Extraction

RRF_K = 60
log = logging.getLogger(__name__)


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _doc(case: dict) -> list[str]:
    fields = case["retrieval_fields"]
    return tokenize(" ".join(fields["bm25_keywords"]) + " " + fields["sanitized_matching_text"])


def _bm25(cases: list[dict]):
    docs = [_doc(c) for c in cases]
    return BM25Okapi(docs) if any(docs) else None  # BM25 divides by zero on an all-empty corpus


class HybridCaseIndex:
    def __init__(self, directory: str, embed):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.embed = embed
        self.lock = threading.Lock()
        self.cases, self.index, self.bm25, self.error = [], None, None, None
        if (self.dir / "cases.faiss").exists() or (self.dir / "cases.json").exists():
            try:
                self._load()
            except Exception as exc:
                log.exception("Case index could not be loaded")
                self.cases, self.index, self.bm25 = [], None, None
                self.error = f"Index unreadable, rebuild it in a fresh INDEX_DIR ({type(exc).__name__})"

    def _load(self):
        index = faiss.read_index(str(self.dir / "cases.faiss"))
        raw = json.loads((self.dir / "cases.json").read_text(encoding="utf-8"))
        if not isinstance(raw, list) or index.ntotal != len(raw):
            raise ValueError("Index and metadata are out of sync")
        cases = [Extraction.model_validate(c if isinstance(c, dict) else {}).model_dump() for c in raw]
        self.index, self.cases, self.bm25 = index, cases, _bm25(cases)

    def _vector(self, text: str) -> np.ndarray:
        vec = np.asarray(self.embed(text), dtype="float32").reshape(1, -1)
        faiss.normalize_L2(vec)
        return vec

    def add(self, cases: list[dict]) -> int:
        if self.error:
            raise RuntimeError(self.error)  # never overwrite files we could not read
        cases = [Extraction.model_validate(c).model_dump() for c in cases]
        if any(not c["retrieval_fields"]["sanitized_matching_text"].strip() for c in cases):
            raise ValueError("Case has no searchable text")
        if not cases:
            return len(self.cases)
        vectors = np.vstack([self._vector(c["retrieval_fields"]["sanitized_matching_text"]) for c in cases])
        with self.lock:
            if self.index is None:
                self.index = faiss.IndexFlatIP(vectors.shape[1])
            self.index.add(vectors)
            self.cases += cases
            self.bm25 = _bm25(self.cases)
            faiss.write_index(self.index, str(self.dir / "cases.faiss"))
            tmp = self.dir / "cases.json.tmp"
            tmp.write_text(json.dumps(self.cases, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.dir / "cases.json")
        return len(self.cases)

    def search(self, keywords: list[str], text: str, top_k: int = 5) -> list[dict]:
        query_text = text.strip() or " ".join(keywords).strip()
        if not self.cases or not query_text:
            return []
        try:
            query = self._vector(query_text)
        except Exception:
            log.exception("Embedding failed; using keyword search only")
            query = None
        with self.lock:
            pool = min(len(self.cases), max(top_k * 3, 15))
            cosine = {}
            if query is not None and query.shape[1] == self.index.d:
                scores, ids = self.index.search(query, pool)
                cosine = {int(i): float(s) for i, s in zip(ids[0], scores[0]) if i != -1}
            tokens = tokenize(" ".join(keywords) + " " + text)
            bm25 = self.bm25.get_scores(tokens) if self.bm25 else np.zeros(len(self.cases))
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
