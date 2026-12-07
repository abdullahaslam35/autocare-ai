# AutoCare AI — Hardware-Aware Trained RAG & Multimodal Data Specification (SDD Phase 2, v2.0)

## 1. Purpose & Scope
Upgrade AutoCare AI from a disconnected `HashingEmbedder` + `326`-chunk lexical prototype into an end-to-end **Trained, Hardware-Aware Hybrid RAG System** backed by multi-source automotive data (**YouTube transcripts, Screenshot OCR, Open Web Automotive Research, Stack Exchange Mechanics, NHTSA Recalls/Complaints, and OEM Manuals**), latest quantized neural models calibrated for CPU (`Intel Core i7-1185G7`, 15.83 GB RAM), and full empirical hardware & retrieval telemetry in the UI.

*(All prior backend security/runtime fixes and Enterprise UI/UX requirements REQ-BE-01..03 and REQ-UI-01..05 remain enforced.)*

---

## 2. Trained Neural RAG & Latest Model Requirements

### REQ-RAG-01: Domain-Adapted Contrastive Retriever + ONNX INT8 Quantization
- Replace production `HashingEmbedder` fallback with real dense multilingual transformer embeddings:
  - Train / fine-tune a domain-adapted multilingual bi-encoder (`AutoCare-E5-Small-Contrastive`, initialized from `intfloat/multilingual-e5-small`, `384`-d) using **MultipleNegativesRankingLoss (InfoNCE)** over automotive `(symptom/question, solution/remedy)` pairs from `ml_splits/train.jsonl` and multilingual EN/UR/Roman-UR pairs.
  - Export trained weights to **ONNX FP32** (`model_fp32.onnx`) and **ONNX Dynamic INT8** (`model_int8.onnx`) leveraging `onnxruntime` AVX-512 / VNNI CPU execution (`ml_backend="onnx"` / `"models"`).
  - Support heavy reference baselines (`BAAI/bge-m3` / `Qwen/Qwen3-Embedding-0.6B`) cleanly alongside `lite` deterministic test mode (`HashingEmbedder`) so all unit tests remain reproducible with zero network downloads.

### REQ-RAG-02: FAISS Dense Vector Store + BM25 + RRF + Neural Cross-Encoder Reranker
- Integrate **`faiss-cpu`** (`IndexFlatIP` for vehicle-scoped indexes; `IndexHNSWFlat` benchmarked for full-corpus scaling) inside `ScopedIndex` (`retrieval.py`).
- Support weighted Hybrid + **Reciprocal Rank Fusion (RRF, $k=60$)** combining normalized FAISS dense cosine similarity and BM25 lexical scores, preserving the **Exact-DTC Guard** (`AC3`) and evidence strength gate (`AC5`).
- Wire real neural Cross-Encoder reranking (`cross-encoder/ms-marco-MiniLM-L-6-v2` / `BAAI/bge-reranker-v2-m3` or ONNX CrossEncoder) inside `ml.py`, avoiding silent fallback to lexical overlap unless `ml_backend="lite"`.

### REQ-RAG-03: Retrained Cost-Sensitive Safety Triage Classifier
- Eliminate the stale `223`-example (`92.8%` synthetic, `41.7%` urgency accuracy) `triage_report.json`.
- Retrain `TriageModel` (`ingest/train_triage.py` -> `backend/models/triage.pkl`) across thousands of deduplicated, leak-free grouped real diagnostic records (`symptom_labels` + `diagnosticcode` + mapped `AI_Auto_Pakistan_Dataset/ml_splits/train.jsonl` examples) using the trained dense embeddings + character-ngram TF-IDF, benchmarked against both **TF-IDF + GradientBoosting** and **XGBoost**, and evaluated on held-out folds/test split for `category_accuracy`, `urgency_accuracy`, and `critical_false_negative_rate`.

### REQ-RAG-04: Latest LLM, Local Ollama & Grounded Synthesis Backends
- Update `config.py` defaults to current production models (`llama-3.3-70b-versatile` / `qwen/qwen3-32b` for Groq `/v1`, `gpt-4.1-mini` for OpenAI, `meta-llama/llama-4-scout-17b-16e-instruct` for Vision, plus automatic detection of local **Ollama** `http://localhost:11434/v1` quantized `qwen3:4b` / `qwen3:8b` `Q4_K_M`).
- Upgrade `ExtractiveGenerator` fallback so when operating offline without an API key or Ollama daemon, it synthesizes coherent, non-duplicated claims organized cleanly by retrieved evidence relevance while preserving strict citation validation (`validation.py`).

---

## 3. Multi-Source Data & Screenshot OCR Expansion

### REQ-DATA-01: YouTube Transcripts & Open Web Automotive Harvest
- Expand collection (`YOUTUBE_API_KEY` + `yt-dlp` subtitles/captions / `faster-whisper`) for Pakistani car maintenance & faults (Toyota Corolla, Honda Civic, Suzuki Swift, Alto, City, Yaris — misfires, overheating, CVT shudder, ABS, suspension, AC, hybrid battery).
- Collect open web automotive diagnostic & recall data via authorized public REST APIs (Stack Exchange Mechanics CC-BY-SA, NHTSA Recalls/Complaints) and verified public technical repair references.

### REQ-DATA-02: Offline CPU Screenshot OCR Pipeline (`rapidocr-onnxruntime`)
- Build `backend/data_engine/media/screenshot_ocr.py` using `rapidocr-onnxruntime` (pure CPU ONNX DBNet + CRNN OCR, zero external Tesseract install needed).
- Extract visible OBD-II fault codes, dashboard warnings, scan-tool text, and community Q&A screenshot text from `AI_Auto_Pakistan_Dataset/media_screenshots/` and `Consented_Mechanic_Videos/media_screenshots/` (plus any dropped images in `media_screenshots/`), storing clean normalized `AutomotiveRecord` entries with provenance `screenshot_ocr`.
- Add `RapidOcrCodeReader` fallback/option inside `autocare/scan.py` (`AUTOCARE_CODE_READER="rapidocr"` / `"auto"`) so live scanner photo uploads work 100% locally offline!

### REQ-DATA-03: Unified RAG Ingestion Bridge (`backend/ingest/bridge_lakehouse.py`)
- Bridge cleaned, deduplicated records from `AI_Auto_Pakistan_Dataset` / `diagnostic_records` (YouTube transcripts, Screenshot OCR, Stack Exchange Mechanics, NHTSA TSBs/Recalls, Open Web Guides) alongside existing Owner Manuals and OBD-II codes into `document` & `documentchunk` tables in `backend/autocare.db` with fresh **384-d trained dense embeddings**, expanding the live searchable RAG index from `326` chunks to **thousands of grounded multi-source chunks**.

---

## 4. Hardware Profiling & UI Telemetry Requirements

### REQ-HW-01: Hardware Benchmark & Retrieval Evaluation Engine
- Implement `backend/autocare/benchmark.py` (and `ingest/eval_rag.py`) measuring:
  - Host CPU topology, AVX/SIMD flags, RAM usage (`psutil` RSS MB), disk artifact footprint (FP32 vs ONNX INT8 MB & compression ratio).
  - Query latency (`p50`, `p95`, throughput `qps`) across: `PyTorch FP32` vs `ONNX FP32` vs `ONNX INT8 (VNNI)` and `FAISS FlatIP` vs `FAISS HNSW`.
  - Retrieval accuracy on held-out `test.jsonl` pairs (`Recall@1`, `Recall@5`, `Recall@10`, `MRR@10`, `NDCG@10`) comparing **BM25-Only vs Hashing Lite vs Untrained Zero-Shot Dense vs Fine-Tuned AutoCare Dense vs ONNX INT8 Quantized Hybrid+Rerank**.

### REQ-UI-06: Live Hardware, Retrieval & Corpus Provenance Console
- Upgrade `GET /api/v1/analytics/model-reliability` and `ModelAnalyticsScreen.jsx` to expose real Hardware Profiler metrics (CPU, RAM RSS, FP32 vs INT8 latency speedup, FAISS index stats, Recall@K / MRR@10 / NDCG@10 comparison table alongside Triage metrics).
- Upgrade `GET /api/v1/corpus/overview` and `CorpusScreen.jsx` to expose real multi-source breakdown (OEM Manuals, OBD-II, YouTube Transcripts, Screenshot OCR, StackExchange Mechanics, NHTSA, Open Web Guides), live active embedding/reranker/FAISS runtime status, and chunk search/preview across Dark and Light modes and mobile viewports.
