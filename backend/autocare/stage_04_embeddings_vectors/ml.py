"""Embedding and reranking models for AutoCare AI.

Supports three production-clean execution profiles:
1. "onnx" / "onnx_int8" / "models" (local CPU quantized):
   Loads fine-tuned domain-adapted `AutoCare-E5-Small` (`intfloat/multilingual-e5-small`)
   and `Cross-Encoder` (`cross-encoder/ms-marco-MiniLM-L-6-v2`) exported to ONNX and
   dynamically quantized to INT8 (`QInt8`) for Intel AVX-512 / VNNI CPU inference.
2. "models" (PyTorch SentenceTransformers / HuggingFace):
   Supports arbitrary dense multilingual backbones (`intfloat/multilingual-e5-small`,
   `BAAI/bge-m3`, `Qwen/Qwen3-Embedding-0.6B`) and neural CrossEncoders.
3. "lite" (dev / deterministic tests only):
   Fast lexical hashing stand-ins (`HashingEmbedder`, `OverlapReranker`) with zero
   network downloads or neural runtime dependencies.
"""
from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
from typing import Protocol

import numpy as np

from autocare.stage_02_loaders.text import tokenize

log = logging.getLogger("autocare.stage_04_embeddings_vectors.ml")

DEFAULT_MODELS_DIR = Path(__file__).resolve().parents[2] / "models"


class Embedder(Protocol):
    dim: int

    def encode(self, texts: list[str], is_query: bool = False) -> np.ndarray:
        """Return an (n, dim) float32 array of L2-normalized vectors."""


class Reranker(Protocol):
    def score(self, query: str, passages: list[str]) -> list[float]:
        """Relevance of each passage to the query, in [0, 1]."""


def _format_texts(texts: list[str], model_name: str, is_query: bool) -> list[str]:
    low = (model_name or "").lower()
    if "e5" in low or "autocare" in low:
        prefix = "query: " if is_query else "passage: "
        return [t if t.startswith(("query: ", "passage: ")) else f"{prefix}{t}" for t in texts]
    if "qwen3-embedding" in low and is_query:
        return [
            t if t.startswith("Instruct:") else f"Instruct: Retrieve automotive diagnostic manual or repair solution.\nQuery: {t}"
            for t in texts
        ]
    return list(texts)


# -- Fast Lightweight ONNX Tokenizer (avoids ~12s PyTorch/Transformers boot) ---
class _FastOnnxTokenizer:
    """Loads local `tokenizer.json` directly via HuggingFace `tokenizers` (~80ms boot)."""

    def __init__(self, tokenizer_dir: Path, max_length: int):
        import json

        self.max_length = max_length
        tok_json = tokenizer_dir / "tokenizer.json"
        cfg_json = tokenizer_dir / "tokenizer_config.json"
        if tok_json.exists():
            from tokenizers import Tokenizer

            self._fast = Tokenizer.from_file(str(tok_json))
            pad_tok = "<pad>" if "xlm" in tokenizer_dir.as_posix().lower() else "[PAD]"
            if cfg_json.exists():
                try:
                    cfg = json.loads(cfg_json.read_text(encoding="utf-8"))
                    pad_tok = cfg.get("pad_token") or pad_tok
                except Exception:
                    pass
            pad_id = self._fast.token_to_id(pad_tok)
            if pad_id is None:
                pad_id = self._fast.token_to_id("<pad>")
            if pad_id is None:
                pad_id = self._fast.token_to_id("[PAD]")
            self._fast.enable_truncation(max_length=max_length)
            self._fast.enable_padding(pad_id=int(pad_id or 0), pad_token=pad_tok)
            self._hf = None
        else:
            from transformers import AutoTokenizer

            self._fast = None
            self._hf = AutoTokenizer.from_pretrained(str(tokenizer_dir))

    def encode_batch(self, items: list[str] | list[tuple[str, str]]) -> dict[str, np.ndarray]:
        if self._fast is not None:
            encs = self._fast.encode_batch(items)
            input_ids = np.asarray([e.ids for e in encs], dtype=np.int64)
            attention_mask = np.asarray([e.attention_mask for e in encs], dtype=np.int64)
            return {"input_ids": input_ids, "attention_mask": attention_mask}
        if items and isinstance(items[0], tuple):
            qs = [q for q, _ in items]  # type: ignore[misc]
            ps = [p for _, p in items]  # type: ignore[misc]
            toks = self._hf(qs, ps, padding=True, truncation=True, max_length=self.max_length, return_tensors="np")
        else:
            toks = self._hf(items, padding=True, truncation=True, max_length=self.max_length, return_tensors="np")
        return {
            "input_ids": toks["input_ids"].astype(np.int64),
            "attention_mask": toks["attention_mask"].astype(np.int64),
        }


# -- ONNX Runtime CPU Quantized (INT8 AVX-512 VNNI) / FP32 -------------------
class OnnxEmbedder:
    """CPU-optimized ONNX Runtime bi-encoder with E5 prefix awareness & L2 normalization."""

    def __init__(
        self,
        onnx_path: str | Path,
        tokenizer_dir: str | Path,
        model_label: str = "autocare-e5-small-onnx-int8",
        max_length: int = 128,
        num_threads: int | None = None,
    ):
        import onnxruntime as ort

        self.onnx_path = Path(onnx_path)
        self.tokenizer_dir = Path(tokenizer_dir)
        self.model_label = model_label
        self.max_length = max_length

        sess_opts = ort.SessionOptions()
        threads = num_threads or min(4, os.cpu_count() or 4)
        sess_opts.intra_op_num_threads = threads
        sess_opts.inter_op_num_threads = 1
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        self.tokenizer = _FastOnnxTokenizer(self.tokenizer_dir, max_length=max_length)
        self.session = ort.InferenceSession(
            str(self.onnx_path),
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )
        out_shape = self.session.get_outputs()[0].shape
        self.dim = int(out_shape[-1]) if out_shape and isinstance(out_shape[-1], int) else 384
        self.precision = "int8" if "int8" in self.onnx_path.name.lower() else "fp32"

    def encode(self, texts: list[str], is_query: bool = False) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)

        formatted = _format_texts(texts, self.model_label, is_query=is_query)
        out_chunks: list[np.ndarray] = []
        batch_size = 32
        for start in range(0, len(formatted), batch_size):
            batch = formatted[start : start + batch_size]
            feed = self.tokenizer.encode_batch(batch)
            embs = self.session.run(["embeddings"], feed)[0].astype(np.float32)
            norms = np.linalg.norm(embs, axis=1, keepdims=True)
            norms = np.maximum(norms, 1e-12)
            out_chunks.append(embs / norms)

        return np.vstack(out_chunks).astype(np.float32)


class OnnxReranker:
    """CPU-optimized ONNX Runtime Cross-Encoder reranker."""

    def __init__(
        self,
        onnx_path: str | Path,
        tokenizer_dir: str | Path,
        model_label: str = "autocare-msmarco-minilm-int8",
        max_length: int = 256,
        num_threads: int | None = None,
    ):
        import onnxruntime as ort

        self.onnx_path = Path(onnx_path)
        self.model_label = model_label
        self.max_length = max_length

        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = num_threads or min(4, os.cpu_count() or 4)
        sess_opts.inter_op_num_threads = 1
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        self.tokenizer = _FastOnnxTokenizer(Path(tokenizer_dir), max_length=max_length)
        self.session = ort.InferenceSession(
            str(self.onnx_path),
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )
        self.precision = "int8" if "int8" in self.onnx_path.name.lower() else "fp32"

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        pairs = [(query, p) for p in passages]
        logits_all: list[np.ndarray] = []
        batch_size = 16
        for start in range(0, len(pairs), batch_size):
            batch = pairs[start : start + batch_size]
            feed = self.tokenizer.encode_batch(batch)
            raw = np.asarray(self.session.run(["logits"], feed)[0], dtype=np.float64).ravel()
            logits_all.append(raw)

        raw_scores = np.concatenate(logits_all)
        probs = 1.0 / (1.0 + np.exp(-np.clip(raw_scores, -40.0, 40.0)))
        return probs.tolist()


# -- PyTorch SentenceTransformer production ----------------------------------
class SentenceTransformerEmbedder:
    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.model = SentenceTransformer(model_name, device="cpu")
        self.dim = int(self.model.get_sentence_embedding_dimension())
        self.precision = "fp32"

    def encode(self, texts: list[str], is_query: bool = False) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        formatted = _format_texts(texts, self.model_name, is_query=is_query)
        vecs = self.model.encode(
            formatted,
            normalize_embeddings=True,
            batch_size=16,
            show_progress_bar=len(formatted) > 50,
            convert_to_numpy=True,
        )
        return np.asarray(vecs, dtype=np.float32)


class CrossEncoderReranker:
    def __init__(self, model_name: str):
        from sentence_transformers import CrossEncoder

        self.model_name = model_name
        self.model = CrossEncoder(model_name, max_length=256, device="cpu")
        self.precision = "fp32"

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        raw = np.asarray(
            self.model.predict([(query, p) for p in passages], show_progress_bar=False),
            dtype=np.float64,
        ).ravel()
        if raw.min() < 0.0 or raw.max() > 1.0:
            raw = 1.0 / (1.0 + np.exp(-np.clip(raw, -40.0, 40.0)))
        return raw.tolist()


# -- lite (dev/tests only) ---------------------------------------------------
class HashingEmbedder:
    """Bag-of-words hashed into a fixed-size vector. Lexical only."""

    def __init__(self, dim: int = 512):
        self.dim = dim
        self.model_label = "lite-hashing"
        self.precision = "none"

    def _bucket(self, tok: str) -> int:
        return int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16) % self.dim

    def encode(self, texts: list[str], is_query: bool = False) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            for tok in tokenize(t):
                out[i, self._bucket(tok)] += 1.0
            n = np.linalg.norm(out[i])
            if n:
                out[i] /= n
        return out


class OverlapReranker:
    """Fraction of query content-tokens present in the passage (soft-saturated)."""

    model_label = "lite-overlap"
    precision = "none"

    def score(self, query: str, passages: list[str]) -> list[float]:
        q = set(tokenize(query))
        if not q:
            return [0.0] * len(passages)
        out = []
        for p in passages:
            ptoks = set(tokenize(p))
            out.append(len(q & ptoks) / len(q))
        return out


def _local_onnx_artifacts_exist() -> tuple[Path, Path, Path, Path] | None:
    ret_dir = DEFAULT_MODELS_DIR / "autocare_retriever"
    rr_dir = DEFAULT_MODELS_DIR / "autocare_reranker"
    ret_onnx = ret_dir / "model_int8.onnx"
    ret_tok = ret_dir / "hf_checkpoint"
    rr_onnx = rr_dir / "model_int8.onnx"
    if ret_onnx.exists() and ret_tok.exists() and rr_onnx.exists() and rr_dir.exists():
        return ret_onnx, ret_tok, rr_onnx, rr_dir
    return None


def describe_ml_runtime(embedder: Embedder, reranker: Reranker) -> dict:
    return {
        "embedder_class": type(embedder).__name__,
        "embedder_model": getattr(embedder, "model_label", getattr(embedder, "model_name", "unknown")),
        "embedder_dim": int(getattr(embedder, "dim", 0)),
        "embedder_precision": getattr(embedder, "precision", "fp32"),
        "reranker_class": type(reranker).__name__,
        "reranker_model": getattr(reranker, "model_label", getattr(reranker, "model_name", "unknown")),
        "reranker_precision": getattr(reranker, "precision", "fp32"),
    }


def build_models(settings) -> tuple[Embedder, Reranker]:
    backend = (getattr(settings, "ml_backend", "lite") or "lite").strip().lower()
    if backend == "lite":
        return HashingEmbedder(), OverlapReranker()

    emb_name = getattr(settings, "embedding_model", "") or ""
    rr_name = getattr(settings, "reranker_model", "") or ""
    onnx_bundle = _local_onnx_artifacts_exist()

    # Prefer trained ONNX INT8 stack when requested or when configured to our trained checkpoint
    if backend in {"onnx", "onnx_int8"} or (
        backend == "models"
        and onnx_bundle is not None
        and any(tag in emb_name.lower() for tag in ("autocare", "e5-small", "onnx"))
    ):
        if onnx_bundle is not None:
            ret_onnx, ret_tok, rr_onnx, rr_dir = onnx_bundle
            try:
                return (
                    OnnxEmbedder(ret_onnx, ret_tok, model_label=emb_name or "autocare-e5-small-onnx-int8"),
                    OnnxReranker(rr_onnx, rr_dir, model_label=rr_name or "autocare-msmarco-minilm-int8"),
                )
            except Exception as exc:
                log.warning("Failed to initialize ONNX INT8 runtime (%s); trying PyTorch fallback.", exc)

    if backend in {"models", "onnx", "onnx_int8", "pytorch"}:
        try:
            hf_ret = DEFAULT_MODELS_DIR / "autocare_retriever" / "hf_checkpoint"
            ret_id = str(hf_ret) if ("autocare" in emb_name.lower() and hf_ret.exists()) else emb_name
            rr_id = "cross-encoder/ms-marco-MiniLM-L-6-v2" if "minilm" in rr_name.lower() else rr_name
            return SentenceTransformerEmbedder(ret_id), CrossEncoderReranker(rr_id)
        except Exception as exc:
            log.warning("Neural model load failed (%s); falling back to lite embedder.", exc)
            return HashingEmbedder(), OverlapReranker()

    raise ValueError(f"Unknown AUTOCARE_ML_BACKEND: {settings.ml_backend!r}")


def cosine_scores(matrix: np.ndarray, query_vec: np.ndarray) -> np.ndarray:
    if matrix.size == 0:
        return np.zeros(0, dtype=np.float32)
    return matrix @ query_vec
