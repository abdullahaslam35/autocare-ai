# AutoCare AI — Complete Shareable Bundle (`v2.0 Hardware-Aware Trained RAG`)

**Group Leader & System Architect:** Abdullah (`BSDSF23A035`) · PUCIT, University of the Punjab  
**Team:** Muhammad Abdullah (`32`), Talha Ali Bhatti (`16`), Danial Hameed (`14`), Ahmad Zahid (`33`)

---

## 1. Quick Start on a New Windows Laptop

1. **Extract** this entire `AutoCare_AI/` folder to a clean path (e.g. `C:\AutoCare_AI\`).
2. **First-time setup & launch:** Double-click **`SETUP_NEW_LAPTOP.bat`**.
   - Verifies Python `3.10–3.13` (x64)
   - Creates `backend\.env` from `backend\.env.example` (no personal secrets included)
   - Installs dependencies from `backend\requirements.txt`
   - Starts FastAPI + ONNX INT8 + FAISS backend and waits for `/api/v1/health` before opening Chrome/Edge at **`http://localhost:8000/app/#/dashboard`**
3. **Every launch after setup:** Double-click **`OPEN_WEBSITE.bat`** (desktop + LAN IP) or **`OPEN_ON_MOBILE.bat`** (to open on your phone over the same Wi-Fi).

### Manual Terminal Launch (Windows / Linux / macOS)
```bash
cd backend
pip install -r requirements.txt
python -m uvicorn autocare.api:app --host 0.0.0.0 --port 8000
```
Wait ~`9s` for `Application startup complete.`, then open **`http://localhost:8000/app/#/dashboard`**.

### Optional LLM / Vision Upgrade
Out of the box, AutoCare AI runs **100% locally on CPU** (ONNX INT8 retriever & reranker, RapidOCR scanner reader, Pillow image-audit check, and grounded extractive claim synthesis). To enable full generative Urdu/Roman Urdu answers and exterior damage vision scoring, set either:
- Local **Ollama** (`ollama serve` on `localhost:11434`), OR
- `AUTOCARE_LLM_API_KEY=<your-groq-or-openai-key>` inside `backend/.env`.

---

## 2. Demo Accounts (Sign In Screen)

| Role | Email | Password | Capabilities |
|---|---|---|---|
| **Car Owner** | `owner@autocare.pk` | `password123` | Diagnostic Copilot, Repair Verifier, Damage Check, Health Index, PKR Price Guide, Causal Graph, RAG & Benchmarks, Knowledge Corpus |
| **Mechanic** | `mechanic@autocare.pk` | `password123` | Submit workshop repair notes, PKR parts catalog |
| **Admin** | `admin@autocare.pk` | `password123` | Governance overview, note approval, manual audit, live CPU hardware benchmark trigger |

---

## 3. What Is Included in This Complete Bundle

| Path | Contents |
|---|---|
| `backend/autocare/` | FastAPI server, ONNX INT8 + PyTorch runtimes (`ml.py`), FAISS + BM25 RRF hybrid retriever (`retrieval.py`), safety triage (`triage.py`), RapidOCR scanner (`scan.py`), damage assessor (`damage.py`), PKR price engine (`price_estimator.py`), hardware profiler (`benchmark.py`), verification & KG (`verification.py`, `knowledge_graph.py`) |
| `backend/models/` | Fine-tuned `autocare_retriever` (`hf_checkpoint/` FP32, `model_fp32.onnx`, `model_int8.onnx`), `autocare_reranker` (`model_fp32.onnx`, `model_int8.onnx`), calibrated `triage.pkl`, `triage_report.json`, `rag_eval_report.json`, `hardware_benchmark.json` |
| `backend/autocare.db` | Populated SQLite vector + relational lakehouse database (`96` vehicles, `49` documents, `887` clean `384`-d ONNX INT8 RAG chunks, `10,879` diagnostic records) |
| `backend/ingest/` | Training, evaluation, and ingestion scripts (`train_retriever.py`, `train_triage.py`, `eval_rag.py`, `bridge_lakehouse.py`, `pdf_ingest.py`) |
| `backend/data/` | Owner manuals, OBD-II codes CSV, `pakistan_automotive_parts_catalog.{csv,json}`, `symptom_labels.csv` (`1,809` multi-source examples) |
| `AI_Auto_Pakistan_Dataset/` | Full consolidated `10,875`-record dataset (`ml_splits/{train,val,test}.jsonl`, JSON/CSV exports, YouTube transcripts, OCR screenshots, interactive `dataset_viewer.html`) |
| `frontend/` | React UI source (`src/`) and prebuilt production static bundle (`dist/`, served automatically at `/app/`) |
| `mobile/` | Expo / React Native mobile client source (`src/`) |
| `docs/sdd/` | Spec-Driven Development v2.0 documentation (`constitution.md`, `spec.md`, `design.md`, `tasks.md`) + FYP / Architecture PDFs |

---

## 4. Measured Hardware & RAG Benchmarks (`11th Gen Intel Core i7-1185G7 @ 3.00GHz`)

- **Bi-Encoder Quantization (`384`-d `AutoCare-E5-small`):** `34.79 ms` (`448.83 MB` PyTorch FP32) -> **`6.94 ms` (`112.69 MB` ONNX INT8)** (**`5.01x` p50 speedup**, **`3.98x` disk shrink**, `136.63 QPS`, `0.96461` cosine parity).
- **Held-Out Retrieval (`120` unseen `test.jsonl` queries):** `Hybrid (ONNX INT8 + BM25 + INT8 CrossEncoder)` achieves **`Recall@5: 90.0%`**, **`Recall@10: 96.7%`**, **`MRR@10: 0.7849`**, **`NDCG@10: 0.8288`** (vs `HashingEmbedder` `0.4835` and `BM25Okapi` `0.6349`).
- **Triage (`1,809` multi-source grouped CV + `16` DTCs):** `Category Acc: 81.3%`, `Urgency Acc: 84.7%`, `Critical FNR: 32.0%` (`0` critical misclassified as low) vs `TF-IDF + GBT` (`74.3%` Critical FNR) and `XGBoost` (`71.8%` Critical FNR).
