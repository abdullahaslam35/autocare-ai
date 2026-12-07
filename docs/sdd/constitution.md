# AutoCare AI — Project Constitution (SDD Phase 1, v2.0)

This document defines the non-negotiable engineering, AI grounding, hardware-efficiency, dataset provenance, attribution, and UI/UX standards governing AutoCare AI.

---

## 1. AI Grounding & Safety Principles
1. **Strict Vehicle Scoping:** Every diagnostic retrieval, repair verification, and maintenance forecast respects the owner's registered vehicle (`uservehicle`), prioritizing OEM factory documentation first and clearly labeling cross-vehicle / community repair evidence when included.
2. **Zero-Hallucination Citation Contract:** Every diagnostic claim must cite retrieved manual passages, approved mechanic notes, or verified knowledge chunks by source, section, and page/provenance. Unsupported claims are dropped (`validation.py`).
3. **Abstention & Safety First:** Low-evidence queries must abstain cleanly rather than fabricate explanations, while deterministic upward-only critical safety rules (brake failure, overheating, oil pressure loss, fire/smoke, steering lock) always fire regardless of abstention.
4. **Non-Accusatory Verification:** Repair quote evaluation cross-checks OEM documentation, causal knowledge graphs, and Pakistan PKR benchmarks constructively and states physical-inspection limits explicitly.

---

## 2. Hardware-Conscious AI & Honest Evaluation Principles
1. **Hardware Target Awareness:** Models and vector indexes must explicitly respect the target deployment envelope (**Intel Core i7-1185G7 Tiger Lake 4C/8T CPU with AVX-512 / VNNI, 15.83 GB system RAM, no discrete CUDA GPU**), optimizing memory footprint and latency via ONNX Runtime dynamic **INT8 quantization**, L2-normalized vector packing, and HNSW / FlatIP FAISS search.
2. **Zero Synthetic Metric Inflation:** Model reliability metrics (`triage_report.json`, `rag_eval_report.json`, `hardware_benchmark.json`) must never cite ungrounded placeholders or `lite` lexical hashing results as neural benchmarks. Every reported retrieval (`Recall@K`, `MRR@10`, `NDCG@10`), triage (`Critical FNR`, `Macro-F1`), and latency/RSS metric must come from measured runs on held-out validation/test splits.
3. **FP32 vs. INT8 Parity Verification:** Any quantized model (`model_int8.onnx`) must be evaluated directly against its FP32 checkpoint on both **speedup / RSS memory** and **retrieval accuracy retention**.

---

## 3. Ethical Data Provenance & Multi-Source Boundaries
1. **Authorized Acquisition Only:** Never scrape login-walled private groups, solve/bypass CAPTCHAs, or violate `robots.txt`. Harvest public YouTube metadata/captions (`YOUTUBE_API_KEY` + public captions / Creative Commons audio), official public APIs (Stack Exchange Mechanics CC-BY-SA, U.S. DOT NHTSA Complaints/Recalls), open automotive web research, and user-provided / CC video screenshots via local CPU OCR.
2. **Strict Provenance Tagging:** Ground truth (`owner_manual`, `dtc_reference`, `nhtsa_recall`, `mechanic_note`) remains distinctly badged from unverified community sources (`youtube_transcript`, `screenshot_ocr`, `stackexchange_mechanics`, `web_research`).
3. **PII Redaction & Zero Unconsented Photo Storage:** Phone numbers, emails, plates, and CNICs are scrubbed prior to indexing (`scrub_pii`), and live user uploads run in-memory (`file_ref = NULL`).

---

## 4. Team Attribution & Repository Boundaries
Per `AGENTS.md`:
- Authorized team roster ONLY: **Abdullah** (`BSDSF23A035`, `@abdullahaslam35`), **Muhammad Abdullah** (`BSDSF23A032`, `@abdullahmudasir`), **Talha Ali Bhatti** (`BSDSF23A016`, `@Talha470083`), **Danial Hameed** (`BSDSF23A014`, `@DanialHameed`), **Ahmad Zahid** (`BSDSF23A033`, `@Ahmi1122`).
- Commits must be authored under `Abdullah <abdullah262686@gmail.com>`.

---

## 5. Enterprise UI/UX Design Standards
1. **Zero Raw Emoji Chrome:** Navigation items, status pills, selects, and headings use crisp monochrome SVG icons (`Icons.jsx`).
2. **Full Dual-Theme Parity (Dark & Light):** Semantic CSS tokens (`--canvas`, `--surface-1`, `--surface-2`, `--border`, `--text-primary`, `--text-secondary`, `--text-muted`, `--primary`, `--success`, `--warning`, `--danger`) with synchronous `<head>` theme initialization so reloads produce zero theme flash.
3. **Responsive First (375px Mobile to 1440px+ Desktop):** Zero horizontal overflow (`scrollWidth <= innerWidth`), stacked mobile grids, clean single-track viewport scrolling.
