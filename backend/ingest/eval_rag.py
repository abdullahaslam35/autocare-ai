"""Held-Out RAG Retrieval Evaluation Benchmark on unseen test split pairs.

Computes Recall@1, Recall@5, Recall@10, MRR@10, and NDCG@10 across:
1. Lite Lexical Hashing (`HashingEmbedder`)
2. Sparse BM25 (`BM25Okapi`)
3. Untrained Base Pretrained (`intfloat/multilingual-e5-small` zero-shot)
4. Fine-Tuned AutoCare-E5 (PyTorch FP32)
5. Fine-Tuned AutoCare-E5 (ONNX Dynamic INT8)
6. Hybrid Retrieval + ONNX INT8 Cross-Encoder Reranking

Usage (from backend/):
    python -m ingest.eval_rag
"""
from __future__ import annotations

import datetime as dt
import json
import math
import random
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from autocare.stage_05_retrieval.bm25 import BM25
from autocare.stage_04_embeddings_vectors.ml import HashingEmbedder, OnnxEmbedder, OnnxReranker, SentenceTransformerEmbedder
from autocare.stage_02_loaders.text import tokenize


def _load_test_pairs(max_queries: int = 120, seed: int = 123) -> tuple[list[str], list[str]]:
    test_path = REPO_ROOT / "AI_Auto_Pakistan_Dataset" / "ml_splits" / "test.jsonl"
    pairs: list[tuple[str, str]] = []
    if test_path.exists():
        with test_path.open("r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                veh = rec.get("vehicle") or {}
                prob = rec.get("problem") or {}
                rep = rec.get("repair") or {}
                make = (veh.get("make") or "").strip()
                model = (veh.get("model") or "").strip()
                title = (prob.get("problem_title") or "").strip()
                desc = (prob.get("problem_description") or "").strip()
                sol = (rep.get("recommended_solution") or "").strip()
                causes = ", ".join((prob.get("confirmed_causes") or prob.get("suspected_causes") or [])[:3])
                q = f"{make} {model} {title} {desc[:220]}".strip()
                p = f"{sol} {causes}".strip()
                if len(q) >= 24 and len(p) >= 28 and q != p:
                    pairs.append((q[:360], p[:500]))

    rng = random.Random(seed)
    rng.shuffle(pairs)
    chosen = pairs[:max_queries]
    return [q for q, _ in chosen], [p for _, p in chosen]


def _score_rankings(rank_lists: list[list[int]]) -> dict[str, float]:
    n = len(rank_lists)
    r1 = r5 = r10 = mrr10 = ndcg10 = 0.0
    for i, ranked in enumerate(rank_lists):
        if ranked[0] == i:
            r1 += 1.0
        if i in ranked[:5]:
            r5 += 1.0
        if i in ranked[:10]:
            pos = ranked[:10].index(i) + 1
            r10 += 1.0
            mrr10 += 1.0 / pos
            ndcg10 += 1.0 / math.log2(pos + 1.0)
    return {
        "recall_at_1": round(r1 / n, 4),
        "recall_at_5": round(r5 / n, 4),
        "recall_at_10": round(r10 / n, 4),
        "mrr_at_10": round(mrr10 / n, 4),
        "ndcg_at_10": round(ndcg10 / n, 4),
    }


def _eval_dense(name: str, embedder, queries: list[str], corpus: list[str]) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        q_vecs = embedder.encode(queries, is_query=True)
        c_vecs = embedder.encode(corpus, is_query=False)
    except TypeError:
        q_vecs = embedder.encode(queries)
        c_vecs = embedder.encode(corpus)
    ms_per_query = round(((time.perf_counter() - t0) * 1000.0) / max(len(queries), 1), 2)
    sim = q_vecs @ c_vecs.T
    ranks = [np.argsort(-row).tolist() for row in sim]
    return {"method": name, "encode_total_ms_per_q": ms_per_query, **_score_rankings(ranks)}, sim


def evaluate_rag() -> dict[str, Any]:
    queries, corpus = _load_test_pairs(max_queries=120)
    if not queries:
        raise RuntimeError("No held-out test pairs found in test.jsonl")

    ret_dir = BACKEND_DIR / "models" / "autocare_retriever"
    rr_dir = BACKEND_DIR / "models" / "autocare_reranker"
    hf_dir = ret_dir / "hf_checkpoint"
    int8_onnx = ret_dir / "model_int8.onnx"

    results: list[dict[str, Any]] = []

    # 1. Lite Lexical Hashing
    res_lite, _ = _eval_dense("HashingEmbedder (lite lexical)", HashingEmbedder(), queries, corpus)
    results.append(res_lite)

    # 2. Sparse BM25
    bm25 = BM25([tokenize(p) for p in corpus])
    t0 = time.perf_counter()
    bm25_scores = np.vstack([bm25.scores(tokenize(q)) for q in queries])
    bm25_ms = round(((time.perf_counter() - t0) * 1000.0) / len(queries), 2)
    bm25_ranks = [np.argsort(-row).tolist() for row in bm25_scores]
    results.append({"method": "BM25Okapi (sparse lexical)", "encode_total_ms_per_q": bm25_ms, **_score_rankings(bm25_ranks)})

    # 3. Untrained Zero-Shot Pretrained Baseline
    zero_shot = SentenceTransformerEmbedder("intfloat/multilingual-e5-small")
    res_zero, _ = _eval_dense("Base multilingual-e5-small (zero-shot FP32)", zero_shot, queries, corpus)
    results.append(res_zero)

    # 4. Fine-Tuned PyTorch FP32
    sim_int8 = None
    if hf_dir.exists():
        ft_pt = SentenceTransformerEmbedder(str(hf_dir))
        res_ft, _ = _eval_dense("Fine-Tuned AutoCare-E5 (PyTorch FP32)", ft_pt, queries, corpus)
        results.append(res_ft)

    # 5. Fine-Tuned ONNX INT8
    if int8_onnx.exists() and hf_dir.exists():
        onnx_int8 = OnnxEmbedder(int8_onnx, hf_dir)
        res_int8, sim_int8 = _eval_dense("Fine-Tuned AutoCare-E5 (ONNX INT8)", onnx_int8, queries, corpus)
        results.append(res_int8)

    # 6. Hybrid (ONNX INT8 + BM25 + INT8 CrossEncoder Tie-Breaker)
    rr_int8_path = rr_dir / "model_int8.onnx"
    if sim_int8 is not None and rr_int8_path.exists():
        reranker = OnnxReranker(rr_int8_path, rr_dir)
        hyb_ranks = []
        t0 = time.perf_counter()
        for i, q in enumerate(queries):
            s_dense = np.clip(sim_int8[i], 0.0, None)
            s_kw = bm25_scores[i]
            sn = s_dense / s_dense.max() if s_dense.max() > 0 else s_dense
            kn = s_kw / s_kw.max() if s_kw.max() > 0 else s_kw
            pre = 0.80 * sn + 0.20 * kn
            top20 = np.argsort(-pre)[:20].tolist()
            raw_rr = np.asarray(reranker.score(q, [corpus[j] for j in top20]), dtype=np.float64)
            rn = (raw_rr - raw_rr.min()) / (raw_rr.max() - raw_rr.min()) if raw_rr.max() > raw_rr.min() else np.zeros_like(raw_rr)
            fused = 0.75 * sn + 0.15 * kn
            for idx_cand, r_val in zip(top20, rn):
                fused[idx_cand] += 0.10 * float(r_val)
            hyb_ranks.append(np.argsort(-fused).tolist())
        hyb_ms = round(((time.perf_counter() - t0) * 1000.0) / len(queries), 2)
        results.append({
            "method": "Hybrid (ONNX INT8 + BM25 + INT8 CrossEncoder)",
            "encode_total_ms_per_q": hyb_ms,
            **_score_rankings(hyb_ranks),
        })

    report = {
        "evaluated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "split": "AI_Auto_Pakistan_Dataset/ml_splits/test.jsonl (held-out unseen)",
        "num_queries": len(queries),
        "corpus_size": len(corpus),
        "results": results,
    }
    out_path = BACKEND_DIR / "models" / "rag_eval_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    evaluate_rag()
