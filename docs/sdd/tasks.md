# AutoCare AI — Hardware-Aware Trained RAG Implementation Plan (SDD Phase 4, v2.0)

## Task Breakdown

- [x] **T1 — v1.0 Baseline Audit, Backend Fixes & Enterprise UI Design System**
  - Completed SDD v1.0 backend security/runtime fixes, SVG icon system, Dark/Light theme parity, and desktop + mobile UI QA (`170` pytest + `122` unittest passing).

- [x] **T2 — SDD v2.0 Specs & Runtime Dependency Stack**
  - Updated `docs/sdd/{constitution,spec,design,tasks}.md` for Hardware-Aware Trained Hybrid RAG.
  - Installed CPU-optimized packages (`sentence-transformers`, `transformers`, `faiss-cpu`, `onnx`, `onnxscript`, `onnxruntime`, `rapidocr-onnxruntime`, `youtube-transcript-api`, `accelerate`, `datasets`, `psutil`) and updated `backend/requirements.txt`.

- [x] **T3 — YouTube Transcript, Open Web & Screenshot OCR Data Expansion**
  - Built `backend/data_engine/media/screenshot_ocr.py` (`RapidOCR` CPU pipeline) and extracted real OCR records.
  - Implemented public YouTube subtitle/transcript + YouTube API batch collector (`youtube_transcript_api` / `yt-dlp` / `YouTubeCollector`) and Open Web + StackExchange/NHTSA collector script (`data_engine/harvest_multimodal.py`).
  - Consolidated & rebuilt leak-free `AI_Auto_Pakistan_Dataset` + `ml_splits/{train,val,test}.jsonl` cleanly with PII scrubbing (`10,875` total verified records: `7,614` train / `1,628` val / `1,633` test).

- [x] **T4 — Model Training, Contrastive Fine-Tuning & ONNX INT8 Quantization**
  - Built & ran `backend/ingest/train_retriever.py`: contrastive `MultipleNegativesRankingLoss` fine-tuning of `intfloat/multilingual-e5-small` on `1,356` leak-free automotive Q&A pairs, ONNX FP32 export (`448.51 MB`), and AVX-512 VNNI `INT8` dynamic quantization (`112.69 MB`, `3.98x` disk compression). Also exported & quantized `cross-encoder/ms-marco-MiniLM-L-6-v2` reranker (`86.78 MB -> 21.99 MB`).
  - Retrained & calibrated `TriageModel` (`backend/ingest/train_triage.py` + `XGBoost` + `TF-IDF GBT` comparators) over `1,825` real multi-source + DTC examples (`11.4%` synthetic share, replacing the `92.8%`-synthetic `triage_report.json`): `0.813` category acc, `0.847` urgency acc, `0.320` CRITICAL FNR (`0` predicted low) vs `0.743` GBT / `0.718` XGBoost.

- [x] **T5 — Production Hybrid RAG Runtime, FAISS, RapidOCR Scanner & Generator Upgrade**
  - Upgraded `backend/autocare/ml.py` (`OnnxEmbedder`, `OnnxReranker`, `SentenceTransformerEmbedder`, preserving `lite` mode for unit tests).
  - Upgraded `backend/autocare/retrieval.py` (`FAISS IndexFlatIP` / `IndexHNSWFlat`, BM25 + dense RRF/Hybrid + calibrated evidence fusion, source provenance boosts, Exact-DTC guard).
  - Upgraded `backend/autocare/config.py`, `generation.py`, `scan.py` (latest model IDs, local Ollama probe, structured deduplicating extractive fallback, `RapidOcrCodeReader`).
  - Bridged OEM manuals, OBD-II codes, YouTube transcripts (`13`), Screenshot OCR (`10`), YouTube comments (`450`), StackExchange Q&A (`88`), NHTSA TSBs (`210`), and open web guides (`20`) into `backend/autocare.db` (`49` documents / `1,117` chunks encoded with `384`-d ONNX INT8 via `ingest/bridge_lakehouse.py`).

- [x] **T6 — Hardware Profiling & RAG Evaluation Suite**
  - Implemented `backend/autocare/benchmark.py` and `backend/ingest/eval_rag.py` measuring FP32 (`34.79 ms` p50) vs ONNX INT8 (`6.94 ms` p50, **`5.01x`** speedup, `136.63 QPS`, `0.96461` cosine parity), RSS RAM, `FAISS FlatIP vs HNSW`, and held-out `test.jsonl` retrieval (`Hybrid ONNX INT8`: `Recall@1 0.6917`, `Recall@5 0.9000`, `Recall@10 0.9667`, `MRR@10 0.7849`, `NDCG@10 0.8288` vs `HashingEmbedder` `0.4835` and `BM25` `0.6349`).
  - Saved verified reports to `backend/models/rag_eval_report.json` and `backend/models/hardware_benchmark.json`.

- [x] **T7 — API Telemetry, UI Dashboard Upgrades & Full End-to-End Verification**
  - Exposed real hardware benchmark, retrieval quality, and multi-source corpus provenance in `backend/autocare/api.py`, `ModelAnalyticsScreen.jsx`, `CorpusScreen.jsx`, and `DiagnosticQuery.jsx`.
  - Added regression tests (`tests/test_hardware_rag.py`) verifying ONNX/FAISS index selection, RapidOCR scanner (`scanner_p0301.jpg` -> `P0301`), deduplicating extractive synthesizer, and analytics/corpus telemetry endpoints.
  - Verified live Uvicorn ONNX INT8 + FAISS desktop (`1440x900`) & mobile (`390x844` Dark/Light, `0px` horizontal overflow, `0` console/HTTP errors), production Vite build, `unittest`, and `pytest`.
