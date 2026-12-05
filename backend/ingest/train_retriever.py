"""Contrastive Fine-Tuning + ONNX FP32/INT8 Export for AutoCare AI Retriever & Reranker.

Trains a domain-adapted multilingual bi-encoder (`intfloat/multilingual-e5-small`)
on real leak-free automotive diagnostic Q&A pairs (`AI_Auto_Pakistan_Dataset/ml_splits/train.jsonl`)
plus SAE OBD-II codes and EN/UR/Roman-UR bilingual symptom alignment using
MultipleNegativesRankingLoss (InfoNCE).

Exports BOTH:
- Bi-Encoder ONNX FP32 + ONNX Dynamic INT8 (`QInt8` for Intel AVX-512 / VNNI CPU)
- Cross-Encoder Reranker (`cross-encoder/ms-marco-MiniLM-L-6-v2`) ONNX FP32 + INT8

Usage (from backend/):
    python -m ingest.train_retriever
    python -m ingest.train_retriever --epochs 1 --max-pairs 1800
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import random
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def build_contrastive_pairs(
    max_pairs: int = 1800,
    seed: int = 42,
) -> tuple[list[tuple[str, str]], dict[str, int]]:
    """Builds leak-free (query, positive_passage) pairs strictly from train.jsonl + reference tables."""
    rng = random.Random(seed)
    pairs: list[tuple[str, str]] = []
    source_counts: dict[str, int] = {"train_jsonl": 0, "obd2_dtc": 0, "bilingual_symptom": 0}

    # 1. Real multi-source records from train split ONLY (val/test remain untouched)
    train_path = REPO_ROOT / "AI_Auto_Pakistan_Dataset" / "ml_splits" / "train.jsonl"
    if train_path.exists():
        candidates: list[tuple[str, str]] = []
        with train_path.open("r", encoding="utf-8", errors="ignore") as f:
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

                q_text = f"{make} {model} {title} {desc[:240]}".strip()
                pos_text = f"{sol} {causes}".strip()
                if len(q_text) >= 24 and len(pos_text) >= 24 and q_text != pos_text:
                    candidates.append((f"query: {q_text[:360]}", f"passage: {pos_text[:500]}"))

        rng.shuffle(candidates)
        picked = candidates[:max_pairs]
        pairs.extend(picked)
        source_counts["train_jsonl"] = len(picked)

    # 2. SAE OBD-II Codes -> Remedy & Causes
    obd_csv = BACKEND_DIR / "data" / "obd2_codes.csv"
    if obd_csv.exists():
        with obd_csv.open("r", encoding="utf-8-sig", errors="ignore") as f:
            for row in csv.DictReader(f):
                code = (row.get("code") or "").strip().upper()
                desc = (row.get("description") or "").strip()
                symps = (row.get("symptoms") or "").strip()
                causes = (row.get("possible_causes") or "").strip()
                if code and desc:
                    q = f"query: Fault code {code} {symps or desc}"
                    p = f"passage: {code}: {desc}. Possible causes: {causes}. Symptoms: {symps}."
                    pairs.append((q, p))
                    source_counts["obd2_dtc"] += 1

    # 3. Cross-lingual Symptom Alignment (Urdu & Roman Urdu -> English Diagnostic Meaning)
    sym_csv = BACKEND_DIR / "data" / "symptom_labels.starter.csv"
    if sym_csv.exists():
        by_group: dict[str, dict[str, str]] = {}
        with sym_csv.open("r", encoding="utf-8-sig", errors="ignore") as f:
            for row in csv.DictReader(f):
                gid = (row.get("group_id") or "").strip()
                lang = (row.get("language") or "").strip()
                txt = (row.get("text") or "").strip()
                if gid and lang and txt:
                    by_group.setdefault(gid, {})[lang] = txt
        for gid, langs in by_group.items():
            en_txt = langs.get("en")
            if not en_txt:
                continue
            for src_lang in ("roman_ur", "ur"):
                src_txt = langs.get(src_lang)
                if src_txt:
                    pairs.append((f"query: {src_txt}", f"passage: {en_txt}"))
                    source_counts["bilingual_symptom"] += 1

    rng.shuffle(pairs)
    return pairs, source_counts


class _BiEncoderOnnxWrapper(nn.Module):
    """Wraps HuggingFace backbone + attention-masked mean pooling + L2 normalization."""

    def __init__(self, encoder: nn.Module):
        super().__init__()
        self.encoder = encoder

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        out = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
        token_embs = out.last_hidden_state
        mask = attention_mask.unsqueeze(-1).expand(token_embs.size()).float()
        summed = torch.sum(token_embs * mask, dim=1)
        counts = torch.clamp(mask.sum(dim=1), min=1e-9)
        pooled = summed / counts
        return F.normalize(pooled, p=2, dim=1)


def export_biencoder_to_onnx(
    model_dir: Path,
    fp32_path: Path,
    int8_path: Path,
) -> dict[str, float]:
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from transformers import AutoModel, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(model_dir))
    hf_model = AutoModel.from_pretrained(str(model_dir))
    hf_model.eval()
    wrapper = _BiEncoderOnnxWrapper(hf_model).eval()

    sample = tokenizer(
        ["query: Toyota Corolla overheating fault code P0217", "passage: Check radiator fan relay and thermostat valve."],
        padding=True,
        truncation=True,
        max_length=128,
        return_tensors="pt",
    )

    torch.onnx.export(
        wrapper,
        (sample["input_ids"], sample["attention_mask"]),
        str(fp32_path),
        input_names=["input_ids", "attention_mask"],
        output_names=["embeddings"],
        dynamic_axes={
            "input_ids": {0: "batch", 1: "seq"},
            "attention_mask": {0: "batch", 1: "seq"},
            "embeddings": {0: "batch"},
        },
        opset_version=17,
        dynamo=False,
    )

    quantize_dynamic(
        model_input=str(fp32_path),
        model_output=str(int8_path),
        weight_type=QuantType.QInt8,
    )
    return {
        "fp32_mb": round(fp32_path.stat().st_size / (1024 * 1024), 2),
        "int8_mb": round(int8_path.stat().st_size / (1024 * 1024), 2),
    }


def export_reranker_to_onnx(
    model_name: str,
    out_dir: Path,
) -> dict[str, float]:
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    out_dir.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(model_name)
    clf = AutoModelForSequenceClassification.from_pretrained(model_name)
    clf.eval()
    tok.save_pretrained(str(out_dir))
    clf.save_pretrained(str(out_dir / "hf_checkpoint"))

    class _ClsWrapper(nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
            return self.m(input_ids=input_ids, attention_mask=attention_mask).logits

    sample = tok(
        [("engine misfire P0301", "Cylinder 1 misfire caused by ignition coil or spark plug.")],
        padding=True,
        truncation=True,
        max_length=256,
        return_tensors="pt",
    )
    fp32_path = out_dir / "model_fp32.onnx"
    int8_path = out_dir / "model_int8.onnx"

    torch.onnx.export(
        _ClsWrapper(clf).eval(),
        (sample["input_ids"], sample["attention_mask"]),
        str(fp32_path),
        input_names=["input_ids", "attention_mask"],
        output_names=["logits"],
        dynamic_axes={
            "input_ids": {0: "batch", 1: "seq"},
            "attention_mask": {0: "batch", 1: "seq"},
            "logits": {0: "batch"},
        },
        opset_version=17,
        dynamo=False,
    )
    quantize_dynamic(
        model_input=str(fp32_path),
        model_output=str(int8_path),
        weight_type=QuantType.QInt8,
    )
    return {
        "fp32_mb": round(fp32_path.stat().st_size / (1024 * 1024), 2),
        "int8_mb": round(int8_path.stat().st_size / (1024 * 1024), 2),
    }


def train_contrastive_retriever(
    base_model: str = "intfloat/multilingual-e5-small",
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
    epochs: int = 1,
    batch_size: int = 16,
    max_pairs: int = 1600,
    lr: float = 2e-5,
) -> dict[str, Any]:
    from datasets import Dataset
    from sentence_transformers import SentenceTransformer, SentenceTransformerTrainer, SentenceTransformerTrainingArguments
    from sentence_transformers.losses import MultipleNegativesRankingLoss

    torch.set_num_threads(min(4, os.cpu_count() or 4))

    models_dir = BACKEND_DIR / "models"
    retriever_dir = models_dir / "autocare_retriever"
    reranker_dir = models_dir / "autocare_reranker"
    retriever_dir.mkdir(parents=True, exist_ok=True)

    pairs, source_counts = build_contrastive_pairs(max_pairs=max_pairs)
    print(f"[TrainRetriever] Built {len(pairs)} leak-free pairs: {source_counts}")

    t0 = time.perf_counter()
    st_model = SentenceTransformer(base_model, device="cpu")
    st_model.max_seq_length = 128

    train_ds = Dataset.from_dict({
        "anchor": [q for q, _ in pairs],
        "positive": [p for _, p in pairs],
    })
    loss_fn = MultipleNegativesRankingLoss(st_model)

    args = SentenceTransformerTrainingArguments(
        output_dir=str(retriever_dir / "checkpoints"),
        num_train_epochs=epochs,
        per_device_train_batch_size=batch_size,
        learning_rate=lr,
        warmup_ratio=0.1,
        logging_steps=20,
        save_strategy="no",
        report_to="none",
        use_cpu=True,
        dataloader_num_workers=0,
    )
    trainer = SentenceTransformerTrainer(
        model=st_model,
        args=args,
        train_dataset=train_ds,
        loss=loss_fn,
    )
    train_out = trainer.train()
    train_seconds = round(time.perf_counter() - t0, 2)

    hf_dir = retriever_dir / "hf_checkpoint"
    st_model.save(str(hf_dir))

    print("[TrainRetriever] Exporting bi-encoder to ONNX FP32 & quantizing to INT8 (AVX-512 VNNI)...")
    bi_sizes = export_biencoder_to_onnx(
        hf_dir,
        retriever_dir / "model_fp32.onnx",
        retriever_dir / "model_int8.onnx",
    )

    print(f"[TrainRetriever] Exporting reranker ({reranker_model}) to ONNX FP32 + INT8...")
    rr_sizes = export_reranker_to_onnx(reranker_model, reranker_dir)

    report = {
        "trained_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "base_model": base_model,
        "reranker_model": reranker_model,
        "embedding_dim": int(st_model.get_sentence_embedding_dimension()),
        "loss": "MultipleNegativesRankingLoss (InfoNCE)",
        "epochs": epochs,
        "batch_size": batch_size,
        "learning_rate": lr,
        "training_pairs": len(pairs),
        "source_counts": source_counts,
        "train_loss": round(float(getattr(train_out, "training_loss", 0.0)), 4),
        "train_seconds": train_seconds,
        "bi_encoder_onnx": bi_sizes,
        "reranker_onnx": rr_sizes,
    }
    (retriever_dir / "training_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-model", default="intfloat/multilingual-e5-small")
    ap.add_argument("--reranker-model", default="cross-encoder/ms-marco-MiniLM-L-6-v2")
    ap.add_argument("--epochs", type=int, default=1)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--max-pairs", type=int, default=1600)
    args = ap.parse_args()
    train_contrastive_retriever(
        base_model=args.base_model,
        reranker_model=args.reranker_model,
        epochs=args.epochs,
        batch_size=args.batch_size,
        max_pairs=args.max_pairs,
    )


if __name__ == "__main__":
    main()
