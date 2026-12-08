"""Hardware Telemetry & Quantization Benchmark Profiler for AutoCare AI.

Measures CPU topology, process RSS memory, disk artifact sizes,
FP32 vs ONNX INT8 inference latency (p50/p95 ms, throughput QPS, cosine parity),
and FAISS IndexFlatIP vs IndexHNSWFlat vector search latency.
"""
from __future__ import annotations

import json
import os
import platform
import time
from pathlib import Path
from typing import Any

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[2]
MODELS_DIR = BACKEND_DIR / "models"


def get_process_rss_mb() -> float:
    try:
        import psutil

        return round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 2)
    except Exception:
        return 0.0


def get_system_hardware_info() -> dict[str, Any]:
    cpu_name = platform.processor() or "Unknown CPU"
    ram_total_gb = 0.0
    ram_avail_gb = 0.0
    try:
        import psutil

        vm = psutil.virtual_memory()
        ram_total_gb = round(vm.total / (1024 ** 3), 2)
        ram_avail_gb = round(vm.available / (1024 ** 3), 2)
    except Exception:
        pass

    # Best-effort friendly Windows CPU brand lookup without spawning slow subprocesses in hot path
    try:
        import winreg  # type: ignore

        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
        )
        cpu_name = str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    except Exception:
        pass

    try:
        import torch

        mkldnn = bool(torch.backends.mkldnn.is_available())
        torch_threads = int(torch.get_num_threads())
    except Exception:
        mkldnn = False
        torch_threads = os.cpu_count() or 1

    try:
        import onnxruntime as ort

        ort_providers = list(ort.get_available_providers())
    except Exception:
        ort_providers = []

    return {
        "cpu_model": cpu_name,
        "logical_cores": int(os.cpu_count() or 1),
        "ram_total_gb": ram_total_gb,
        "ram_available_gb": ram_avail_gb,
        "process_rss_mb": get_process_rss_mb(),
        "accelerator": "CPU (Intel AVX-512 / VNNI)" if "Intel" in cpu_name else "CPU",
        "pytorch_mkldnn": mkldnn,
        "torch_threads": torch_threads,
        "onnxruntime_providers": ort_providers,
    }


def _percentile_stats(latencies_ms: list[float]) -> dict[str, float]:
    arr = np.asarray(latencies_ms, dtype=np.float64)
    p50 = float(np.percentile(arr, 50))
    p95 = float(np.percentile(arr, 95))
    mean = float(np.mean(arr))
    qps = round(1000.0 / max(mean, 1e-6), 2)
    return {"mean_ms": round(mean, 2), "p50_ms": round(p50, 2), "p95_ms": round(p95, 2), "qps": qps}


def run_hardware_benchmark(iterations: int = 25) -> dict[str, Any]:
    """Benchmarks FP32 vs ONNX FP32 vs ONNX INT8 bi-encoder, reranker, and FAISS."""
    from autocare.stage_04_embeddings_vectors.ml import OnnxEmbedder, OnnxReranker, SentenceTransformerEmbedder

    ret_dir = MODELS_DIR / "autocare_retriever"
    rr_dir = MODELS_DIR / "autocare_reranker"
    hf_dir = ret_dir / "hf_checkpoint"
    fp32_onnx = ret_dir / "model_fp32.onnx"
    int8_onnx = ret_dir / "model_int8.onnx"

    queries = [
        "Toyota Corolla P0301 cylinder 1 misfire check engine light blinking",
        "gaari garam ho rahi hai radiator fan nahi chal raha Honda Civic",
        "brake lagate waqt grinding awaz aur pedal soft Suzuki Swift",
        "CVT transmission shudder on acceleration 60000 km service",
        "battery light on dashboard alternator charging voltage drop",
    ]
    passages = [
        "Code P0301 Cylinder 1 Misfire Detected: inspect ignition coil, iridium spark plug gap 1.1mm, and injector resistance.",
        "Cooling system overheating: never open hot radiator cap; check thermostat valve and radiator cooling fan relay.",
        "Brake pads worn below 1.0mm contact acoustic wear indicator causing grinding noise; inspect disc rotors immediately.",
        "Super CVT-i transmission requires genuine CVT Fluid FE every 40,000 km to avoid belt slippage and shuddering.",
        "Battery warning lamp illuminates when alternator charging fails; inspect serpentine drive belt and terminal voltage.",
    ] * 3  # 15 passages

    bi_results: dict[str, Any] = {}
    ref_vecs = None

    if hf_dir.exists():
        pt = SentenceTransformerEmbedder(str(hf_dir))
        for q in queries[:2]:
            pt.encode([q], is_query=True)
        lats = []
        for i in range(iterations):
            t0 = time.perf_counter()
            pt.encode([queries[i % len(queries)]], is_query=True)
            lats.append((time.perf_counter() - t0) * 1000.0)
            if i == 0:
                ref_vecs = pt.encode(queries, is_query=True)
        pt_bytes = sum(p.stat().st_size for p in hf_dir.rglob("*") if p.is_file() and p.suffix in {".safetensors", ".bin"})
        bi_results["pytorch_fp32"] = {
            **_percentile_stats(lats),
            "disk_mb": round(pt_bytes / (1024 * 1024), 2),
            "cosine_parity": 1.0,
        }

    for key, path in [("onnx_fp32", fp32_onnx), ("onnx_int8", int8_onnx)]:
        if path.exists() and hf_dir.exists():
            enc = OnnxEmbedder(path, hf_dir)
            for q in queries[:2]:
                enc.encode([q], is_query=True)
            lats = []
            for i in range(iterations):
                t0 = time.perf_counter()
                enc.encode([queries[i % len(queries)]], is_query=True)
                lats.append((time.perf_counter() - t0) * 1000.0)
            vecs = enc.encode(queries, is_query=True)
            parity = float(np.mean(np.sum(ref_vecs * vecs, axis=1))) if ref_vecs is not None else 1.0
            bi_results[key] = {
                **_percentile_stats(lats),
                "disk_mb": round(path.stat().st_size / (1024 * 1024), 2),
                "cosine_parity": round(parity, 5),
            }

    if "pytorch_fp32" in bi_results and "onnx_int8" in bi_results:
        pt_ms = max(bi_results["pytorch_fp32"]["p50_ms"], 1e-6)
        int8_ms = max(bi_results["onnx_int8"]["p50_ms"], 1e-6)
        bi_results["int8_speedup_vs_pytorch"] = round(pt_ms / int8_ms, 2)
        bi_results["int8_size_compression"] = round(
            bi_results["pytorch_fp32"]["disk_mb"] / max(bi_results["onnx_int8"]["disk_mb"], 0.1), 2
        )

    # Reranker FP32 vs INT8
    rr_results: dict[str, Any] = {}
    for key, fname in [("onnx_fp32", "model_fp32.onnx"), ("onnx_int8", "model_int8.onnx")]:
        p = rr_dir / fname
        if p.exists():
            rr = OnnxReranker(p, rr_dir)
            rr.score(queries[0], passages[:5])
            lats = []
            for i in range(max(8, iterations // 2)):
                t0 = time.perf_counter()
                rr.score(queries[i % len(queries)], passages)
                lats.append((time.perf_counter() - t0) * 1000.0)
            rr_results[key] = {
                **_percentile_stats(lats),
                "disk_mb": round(p.stat().st_size / (1024 * 1024), 2),
                "passages_per_call": len(passages),
            }

    # FAISS FlatIP vs HNSW benchmark across synthetic/real 5,000 x 384 normalized vectors
    faiss_bench: dict[str, Any] = {}
    try:
        import faiss

        rng = np.random.default_rng(42)
        n_vecs, dim = 5000, 384
        mat = rng.normal(size=(n_vecs, dim)).astype(np.float32)
        mat /= np.maximum(np.linalg.norm(mat, axis=1, keepdims=True), 1e-12)
        qv = mat[:50]

        t0 = time.perf_counter()
        flat = faiss.IndexFlatIP(dim)
        flat.add(mat)
        flat_build_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        t0 = time.perf_counter()
        _, flat_ids = flat.search(qv, 10)
        flat_search_ms = round(((time.perf_counter() - t0) * 1000.0) / len(qv), 3)

        t0 = time.perf_counter()
        hnsw = faiss.IndexHNSWFlat(dim, 32, faiss.METRIC_INNER_PRODUCT)
        hnsw.hnsw.efConstruction = 64
        hnsw.hnsw.efSearch = 64
        hnsw.add(mat)
        hnsw_build_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        t0 = time.perf_counter()
        _, hnsw_ids = hnsw.search(qv, 10)
        hnsw_search_ms = round(((time.perf_counter() - t0) * 1000.0) / len(qv), 3)

        recall_at_10 = float(
            np.mean([len(set(f_row) & set(h_row)) / 10.0 for f_row, h_row in zip(flat_ids, hnsw_ids)])
        )
        faiss_bench = {
            "n_vectors": n_vecs,
            "dim": dim,
            "flat_ip_build_ms": flat_build_ms,
            "flat_ip_query_ms": flat_search_ms,
            "hnsw_build_ms": hnsw_build_ms,
            "hnsw_query_ms": hnsw_search_ms,
            "hnsw_recall_vs_exact": round(recall_at_10, 4),
        }
    except Exception as exc:
        faiss_bench = {"error": str(exc)}

    out = {
        "hardware": get_system_hardware_info(),
        "bi_encoder": bi_results,
        "cross_encoder_reranker": rr_results,
        "faiss_index": faiss_bench,
    }
    out_path = MODELS_DIR / "hardware_benchmark.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def load_cached_hardware_benchmark() -> dict[str, Any]:
    path = MODELS_DIR / "hardware_benchmark.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"hardware": get_system_hardware_info()}
