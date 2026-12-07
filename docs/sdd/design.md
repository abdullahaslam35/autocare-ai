# AutoCare AI — Hardware-Aware RAG Architecture & Design (SDD Phase 3, v2.0)

## 1. End-to-End Trained Hybrid RAG Pipeline

```
User Query (EN / UR / Roman UR)
       │
       ├──► Triage Engine (M2): TF-IDF char n-grams + Trained Dense Embedding -> LR/XGBoost + Critical Rules
       │
       └──► Retrieval Engine (M1 / L2):
              ├── Metadata Filter (vehicle scope + community knowledge tier)
              ├── Query Encoder: AutoCare-E5-Small Contrastive (ONNX INT8 AVX-512 VNNI, 384-d L2-norm)
              ├── Dense Index: FAISS IndexFlatIP / IndexHNSWFlat (COSINE / Inner Product)
              ├── Sparse Index: BM25Okapi
              ├── Fusion: Hybrid Linear / Reciprocal Rank Fusion (RRF k=60) + Exact-DTC Guard (AC3)
              └── Reranker: CrossEncoder ONNX / PyTorch -> Top-K Evidence -> Gate (AC5)
                     │
                     ▼
           Generator + Validation (M3):
              ├── Cloud LLM (Groq qwen3-32b / llama-3.3-70b-versatile / OpenAI gpt-4.1-mini)
              ├── Local LLM (Ollama Qwen3-4B/8B Q4_K_M on localhost:11434)
              └── Offline Fallback (Structured Grounded Claim Synthesizer)
                     │
                     ▼
           Claim-Evidence Entailment Validator (validation.py) -> Verified Cited Answer
```

---

## 2. Target Hardware Budget (`i7-1185G7`, 15.83 GB RAM, CPU-Only)

| Pipeline Component | Model / Algorithm | Precision | Estimated Disk | Runtime RAM RSS | Latency Target |
|---|---|---|---|---|---|
| Bi-Encoder Retriever | `AutoCare-E5-Small` (fine-tuned `intfloat/multilingual-e5-small`, 118M) | ONNX Dynamic INT8 (`QInt8`, VNNI) | ~115 MB | ~240 MB | < 25 ms / query |
| Vector Search Index | FAISS `IndexFlatIP` / `IndexHNSWFlat (M=32)` | `float32` normalized | ~15 MB (10k vecs) | ~20 MB | < 2 ms / query |
| Cross-Encoder Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` (22.7M) ONNX INT8 / PyTorch | ONNX INT8 / FP32 | ~25–90 MB | ~140 MB | < 60 ms / 15 docs |
| Screenshot & Scanner OCR | `rapidocr-onnxruntime` (PP-OCRv4 ONNX) | ONNX FP32/INT8 | ~18 MB | ~120 MB | < 350 ms / image |
| Audio Transcription | `faster-whisper` (`small`/`base` via `ctranslate2` INT8) | INT8 CPU | ~150–460 MB | ~450 MB (offline ingest only) | Batch ingest |
| Fault Triage Classifier | LogisticRegression + XGBoost (`384`-d dense + char TF-IDF) | Float32 / Pickle | < 20 MB | < 30 MB | < 5 ms / query |
| **Total Steady-State Serving** | Full Hybrid Neural RAG Stack (without local 8B GGUF) | Mixed INT8/FP32 | **< 250 MB** | **< 700 MB** | **~85 ms retrieval+triage** |

---

## 3. Contrastive Bi-Encoder Fine-Tuning Design (`backend/ingest/train_retriever.py`)
- **Dataset Construction:** Extract deduplicated `(query, positive_passage)` pairs from `AI_Auto_Pakistan_Dataset/ml_splits/train.jsonl` (problem description + title + symptoms -> verified solution + remedy), augmented with SAE OBD-II code pairs and EN/UR/Roman-UR bilingual starter pairs.
- **Loss Function:** `MultipleNegativesRankingLoss` (in-batch InfoNCE softmax with cosine temperature scale $20.0$) cleanly separates positive automotive repairs from in-batch negatives without requiring slow cross-encoder teacher passes across 10k pairs.
- **Train / Val / Test Strictness:** Fine-tune exclusively on `train` pairs; run held-out `Recall@1`, `Recall@5`, `Recall@10`, `MRR@10`, `NDCG@10` on **`val.jsonl` / `test.jsonl`** across:
  1. `HashingEmbedder` (`lite` lexical baseline)
  2. `BM25` sparse baseline
  3. Zero-Shot Base (`intfloat/multilingual-e5-small`)
  4. **Fine-Tuned `AutoCare-E5-Contrastive` (FP32 PyTorch)**
  5. **Fine-Tuned `AutoCare-E5-Contrastive` (ONNX INT8 VNNI)** + Hybrid Rerank
- **Artifacts Saved (`backend/models/autocare_retriever/`):**
  - HuggingFace checkpoint + tokenizer files
  - `model_fp32.onnx` & `model_int8.onnx`
  - `training_report.json` (training loss curve, epochs, pair counts, hyperparameters)

---

## 4. Database & Corpus Bridge Design (`document` + `documentchunk`)
- Extend repository retrieval cleanly while retaining **100% compatibility** with existing SQLite schema (`schema.sqlite.sql`) and unit tests:
  - Keep OEM vehicle manuals (`document_type = 'owner_manual'`, scoped by `vehicle_id`) and SAE OBD-II (`document_type = 'dtc_reference'`, `vehicle_id IS NULL`).
  - Ingest multi-source automotive records into `document` (`vehicle_id` matched when vehicle in `Corolla`/`Civic`/`Swift`, or `vehicle_id = NULL` with structured vehicle tags for community Q&A) with clear `document_type`:
    - `youtube_transcript`
    - `screenshot_ocr`
    - `stackexchange_qa`
    - `nhtsa_recall`
    - `web_research`
  - Add clean source filtering / provenance badges in `retrieval.py` & UI citations (`OEM Manual`, `YouTube Diagnostic`, `Screenshot OCR`, `Community Q&A`, `NHTSA Recall`), with strict ranking boost favoring **OEM Manuals (`1.18x`)** and **Approved Mechanic Notes (`1.10x`)** over unverified community sources while making multi-source solutions searchable!

---

## 5. Offline CPU Screenshot OCR (`rapidocr-onnxruntime`)
- `backend/data_engine/media/screenshot_ocr.py`:
  - Runs `RapidOCR` over `.jpg` / `.png` / `.webp` images in `AI_Auto_Pakistan_Dataset/media_screenshots/`, `Consented_Mechanic_Videos/media_screenshots/`, and `backend/data/raw/screenshots/`.
  - Extracts OCR text lines, bounding boxes, mean OCR confidence, detected DTCs (`codes_in_text`), vehicle make/model mentions, and PKR price mentions.
  - Emits normalized `AutomotiveRecord`s (`rights_basis='creative_common'` or `'owned'`) and feeds them directly into `master_dataset.jsonl` and RAG `documentchunk`.
- `backend/autocare/scan.py`:
  - Adds `RapidOcrCodeReader` (`method="rapidocr"`) using mean RapidOCR detection confidence scaled cleanly with our conservative `READ_THRESHOLD = 0.80` and digit-confusion checks (`AC3`), wired when `AUTOCARE_CODE_READER="rapidocr"` or `"auto"` without requiring a cloud Vision API key!

---

## 6. UI Upgrades (`ModelAnalyticsScreen.jsx` & `CorpusScreen.jsx`)
- Keep crisp **Dual-Theme (Dark/Light)**, **Zero Raw Emojis**, **Responsive Mobile Cards & `.table-scroll` tables** established in SDD v1.0.
- **`ModelAnalyticsScreen.jsx`:** Add live **Hardware Telemetry Panel** (CPU model, logical threads, AVX-512/ONNX INT8 status, RAM RSS, model disk sizes), **FP32 vs INT8 Latency & Throughput Table**, **Trained RAG Retrieval Benchmark Table (`Recall@1/5`, `MRR@10`, `NDCG@10`)**, and updated real **Triage CV & Confusion Metrics** (from `7,500+` real dataset rows!).
- **`CorpusScreen.jsx`:** Display real multi-source corpus inventory (OEM Manuals + YouTube Transcripts + Screenshot OCR + Stack Exchange + NHTSA + Open Web Research), active vector index engine (`FAISS + ONNX INT8 + BM25 RRF`), and multi-source filtering across all verified desktop & mobile viewports.
