"""L2 Evidence Retrieval for AutoCare AI (FAISS + BM25 Hybrid + RRF + Exact-DTC Guard).

Order of operations:
  1. Vehicle-profile metadata filter  -> ScopedIndex holds ONLY in-scope chunks
  2. Hybrid retrieval                 -> FAISS dense IP/HNSW + BM25 fusion + RRF (k=60)
  3. Exact-DTC guard (AC3)            -> exact code chunks forced in, other-code chunks removed
  4. Reranking                        -> Cross-Encoder ONNX INT8 / PyTorch top-K
  5. Evidence-strength gate (AC5)     -> passages below min_evidence_score are withheld
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

import numpy as np

from autocare.stage_05_retrieval.bm25 import BM25
from autocare.stage_04_embeddings_vectors.ml import Embedder, Reranker, cosine_scores
from autocare.stage_04_embeddings_vectors.repository import ChunkRecord, Repository, VehicleProfile
from autocare.stage_02_loaders.text import extract_dtcs, tokenize

try:
    import faiss  # type: ignore
except ImportError:  # pragma: no cover
    faiss = None


@dataclass(eq=False)
class Evidence:
    chunk: ChunkRecord
    hybrid_score: float
    rerank_score: float
    exact_code_match: bool
    label: str = ""          # "E1".."En", assigned once the final set is fixed


@dataclass
class RetrievalResult:
    evidence: list[Evidence]
    weak_candidates: list[Evidence]           # retrieved but below the evidence threshold
    codes_in_corpus: dict[str, bool]           # queried DTC -> found in an in-scope chunk?
    signals: dict = field(default_factory=dict)


class ScopedIndex:
    """BM25 + FAISS dense vector index over the chunks of ONE vehicle scope."""

    def __init__(self, chunks: list[ChunkRecord], dim: int, hnsw_threshold: int = 1500):
        self.chunks = chunks
        self.dim = dim
        self.bm25 = BM25([tokenize(f"{c.section or ''} {c.text}") for c in chunks])
        self.codes = [set(extract_dtcs(f"{c.section or ''} {c.text}")) for c in chunks]
        mat = np.zeros((len(chunks), dim), dtype=np.float32)
        for i, c in enumerate(chunks):
            if c.embedding is not None:
                if c.embedding.shape[0] != dim:
                    raise RuntimeError(
                        f"Chunk {c.chunk_id} has a {c.embedding.shape[0]}-d embedding but the "
                        f"configured model produces {dim}-d vectors. Re-run ingestion with the "
                        f"current embedding model."
                    )
                mat[i] = c.embedding
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        nonzero = norms.squeeze(-1) > 0
        if np.any(nonzero):
            mat[nonzero] = mat[nonzero] / norms[nonzero]
        self.matrix = np.ascontiguousarray(mat, dtype=np.float32)

        self.faiss_index = None
        self.dense_backend = "numpy_flat"
        if faiss is not None and len(chunks) > 0 and dim > 0:
            if len(chunks) >= hnsw_threshold:
                idx = faiss.IndexHNSWFlat(dim, 32, faiss.METRIC_INNER_PRODUCT)
                idx.hnsw.efConstruction = 64
                idx.hnsw.efSearch = 64
                idx.add(self.matrix)
                self.faiss_index = idx
                self.dense_backend = "faiss_hnsw_ip"
            else:
                idx = faiss.IndexFlatIP(dim)
                idx.add(self.matrix)
                self.faiss_index = idx
                self.dense_backend = "faiss_flat_ip"


class Retriever:
    def __init__(self, repo: Repository, embedder: Embedder, reranker: Reranker, settings):
        self.repo, self.embedder, self.reranker, self.s = repo, embedder, reranker, settings
        self._cache: dict[tuple, ScopedIndex] = {}
        self._lock = threading.Lock()

    def invalidate(self) -> None:
        with self._lock:
            self._cache.clear()

    def index_for(self, v: VehicleProfile) -> ScopedIndex:
        key = (v.manufacturer.lower(), v.model.lower(), int(v.year))
        with self._lock:
            if key not in self._cache:
                chunks = self.repo.chunks_in_scope(v.manufacturer, v.model, v.year)
                self._cache[key] = ScopedIndex(chunks, self.embedder.dim)
            return self._cache[key]

    def _encode_query(self, query: str) -> np.ndarray:
        try:
            vec = self.embedder.encode([query], is_query=True)[0]
        except TypeError:
            vec = self.embedder.encode([query])[0]
        return np.asarray(vec, dtype=np.float32)

    def retrieve(self, vehicle: VehicleProfile, query: str, dtcs: list[str]) -> RetrievalResult:
        t0 = time.perf_counter()
        idx = self.index_for(vehicle)
        n = len(idx.chunks)
        codes_in_corpus = {c: any(c in cs for cs in idx.codes) for c in dtcs}
        if n == 0:
            return RetrievalResult([], [], codes_in_corpus, {"n_in_scope": 0, "n_candidates": 0})

        # -- dense retrieval (FAISS FlatIP / HNSW or NumPy fallback) ----------
        qvec = self._encode_query(query)
        sem = np.zeros(n, dtype=np.float32)
        if idx.faiss_index is not None:
            top_dense_k = min(n, max(self.s.candidate_k * 4, 80)) if n >= 200 else n
            scores, ids = idx.faiss_index.search(qvec.reshape(1, -1), top_dense_k)
            for s_val, doc_i in zip(scores[0], ids[0]):
                if doc_i >= 0:
                    sem[doc_i] = max(0.0, float(s_val))
        else:
            sem = np.clip(cosine_scores(idx.matrix, qvec), 0.0, None)

        # -- sparse BM25 + Hybrid Fusion + Reciprocal Rank Fusion (k=60) -------
        kw = idx.bm25.scores(tokenize(query))
        sem_n = sem / sem.max() if sem.max() > 0 else sem
        kw_n = kw / kw.max() if kw.max() > 0 else kw

        a = self.s.hybrid_alpha
        linear = a * sem_n + (1.0 - a) * kw_n

        # Mild RRF blend stabilizes rank tails across long community/transcript docs
        rrf = np.zeros(n, dtype=np.float32)
        dense_rank = np.argsort(-sem_n)
        bm25_rank = np.argsort(-kw_n)
        k_rrf = 60.0
        for rank_pos, doc_i in enumerate(dense_rank[: min(n, 80)]):
            if sem_n[doc_i] > 0:
                rrf[doc_i] += 1.0 / (k_rrf + rank_pos + 1.0)
        for rank_pos, doc_i in enumerate(bm25_rank[: min(n, 80)]):
            if kw_n[doc_i] > 0:
                rrf[doc_i] += 1.0 / (k_rrf + rank_pos + 1.0)
        if rrf.max() > 0:
            rrf = rrf / rrf.max()

        hybrid = np.where((sem_n > 0) | (kw_n > 0), 0.75 * linear + 0.25 * rrf, 0.0)

        # -- exact-DTC guard (AC3) ---------------------------------------------
        qcodes = set(dtcs)
        exact = np.zeros(n, dtype=bool)
        if qcodes:
            for i, cs in enumerate(idx.codes):
                if cs & qcodes:
                    exact[i] = True
                elif cs:
                    # Chunk targets a DIFFERENT fault code -> exclude strictly
                    hybrid[i] = -np.inf

        order = [int(i) for i in np.argsort(-hybrid) if hybrid[i] > 0]
        exact_ids = [i for i in order if exact[i]]
        cand = exact_ids + [i for i in order if not exact[i]]
        # Keep top 10 in neural mode (covers >96% recall while halving CPU cross-encoder time)
        cap = self.s.candidate_k if getattr(self.reranker, "model_label", "") == "lite-overlap" else min(self.s.candidate_k, 10)
        cand = cand[: max(cap, len(exact_ids))]
        if not cand:
            return RetrievalResult(
                [],
                [],
                codes_in_corpus,
                {
                    "n_in_scope": n,
                    "n_candidates": 0,
                    "dense_backend": idx.dense_backend,
                    "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                },
            )

        # -- neural / lexical rerank -------------------------------------------
        passages = [f"{idx.chunks[i].section or ''}\n{idx.chunks[i].text[:850]}" for i in cand]
        rr = self.reranker.score(query, passages)
        if getattr(self.reranker, "model_label", "") == "lite-overlap":
            scored = [
                Evidence(idx.chunks[i], float(hybrid[i]), float(r), bool(exact[i]))
                for i, r in zip(cand, rr)
            ]
        else:
            rr_min = float(min(rr)) if rr else 0.0
            rr_max = float(max(rr)) if rr else 0.0
            rr_span = (rr_max - rr_min) if rr_max > rr_min else 0.0
            scored = []
            for i, r in zip(cand, rr):
                # Calibrate domain-fine-tuned E5 cosine + raw BM25 alongside MS-MARCO tie-breaker
                dense_conf = max(0.0, min(1.0, (float(sem[i]) - 0.39) / 0.28))
                bm25_conf = max(0.0, min(1.0, (float(kw[i]) - 11.0) / 18.0))
                rr_rel = ((float(r) - rr_min) / rr_span) if rr_span > 1e-6 else 0.0
                domain_hit = (dense_conf > 0.05) or (bm25_conf > 0.15)
                calibrated = 0.75 * dense_conf + 0.15 * bm25_conf + (0.10 * rr_rel if domain_hit else 0.0)
                scored.append(
                    Evidence(idx.chunks[i], float(hybrid[i]), float(max(calibrated, float(r))), bool(exact[i]))
                )

        # Prioritize OEM Manuals & Verified DTC specs cleanly above noisy community chatter
        def _rank_key(e: Evidence) -> tuple[bool, float, float]:
            dt = e.chunk.document_type
            prov = (
                0.08 if dt in ("owner_manual", "dtc_reference")
                else 0.04 if dt in ("mechanic_note", "stackexchange_qa", "nhtsa_recall", "web_research")
                else 0.015 if dt in ("youtube_transcript", "screenshot_ocr")
                else 0.0
            )
            return (e.exact_code_match, e.rerank_score + prov, e.hybrid_score)

        scored.sort(key=_rank_key, reverse=True)

        # -- evidence gate (AC5) -----------------------------------------------
        strong = [e for e in scored if e.exact_code_match or e.rerank_score >= self.s.min_evidence_score]
        weak = [e for e in scored if e not in strong]
        evidence = strong[: self.s.final_k]
        for k, e in enumerate(evidence, 1):
            e.label = f"E{k}"

        by_score = sorted((e.rerank_score for e in scored), reverse=True)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        signals = {
            "n_in_scope": n,
            "n_candidates": len(cand),
            "n_evidence": len(evidence),
            "top_rerank_score": round(by_score[0], 4),
            "rerank_margin": round(by_score[0] - by_score[1], 4) if len(by_score) > 1 else None,
            "exact_code_match": bool(any(e.exact_code_match for e in evidence)),
            "dense_backend": idx.dense_backend,
            "latency_ms": latency_ms,
        }
        weak.sort(key=lambda e: e.rerank_score, reverse=True)
        return RetrievalResult(evidence, weak[:3], codes_in_corpus, signals)
