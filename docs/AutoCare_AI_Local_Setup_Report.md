# AutoCare AI: Local Setup, Organization & Test Report

**Date:** 4 December 2026 · **Folder:** `Desktop\AutoCare_AI_Complete_Share_Bundle\AutoCare_AI`
**Final status:** RUNNING WITH LIMITATIONS (website and core features work; AI text generation and damage-photo vision need an API key or Ollama).

---

## Simple summary (beginner-friendly)

- Your website is running. Open **http://localhost:8000/app/#/dashboard** in your browser.
- One program does everything: the Python backend also serves the website pages. You do not need to start a separate frontend.
- I tidied the main folder. 21 old document-making scripts went into `scripts\document_generators\`, and 13 Word/PDF documents went into `docs\deliverables\`. Nothing was deleted.
- Python cache folders and one duplicate file were moved into `cleanup_backup\`. You can delete that folder later if everything keeps working.
- No website code was changed. One line was added to `backend\requirements.txt` (a missing package).
- Two bug fixes (Google sign-in security and wrong price quotes) are ready but **not applied yet**. Your PC's safety check blocked me from overwriting code files. See section 15.

---

## 1. Original project structure (top level, before)

```
AutoCare_AI/
├─ backend/                 FastAPI server, AI models, SQLite DB, tests
├─ frontend/                React + Vite source, prebuilt dist/
├─ mobile/                  Flutter + React Native clients
├─ docs/                    Markdown docs, SDD, Jira CSV
├─ AI_Auto_Pakistan_Dataset/ 10,875-record dataset bundle (286 MB)
├─ Consented_Mechanic_Videos/, Facebook_Community_QA/, PakWheels_Curated_Research/
├─ 21 loose Python scripts (build_*.py, generate_*.py, data_defense.py, ...)
├─ 14 loose .docx/.pdf deliverables
├─ JIRA_AGILE_WORKFLOW.md   (identical copy of docs/JIRA_AGILE_WORKFLOW.md)
├─ JIRA_LOCAL_BOARD.html, jira_mapping.config
├─ 8 .bat launchers, README.md, START_HERE.md, AGENTS.md
└─ Dockerfile, docker-compose.yml, .gitignore
```

## 2. Final project structure (top level, after)

```
AutoCare_AI/
├─ backend/                 (unchanged: app code, models, DB, data, tests)
├─ frontend/                (unchanged)
├─ mobile/                  (unchanged)
├─ docs/
│  └─ deliverables/         13 .docx/.pdf reports (moved here)
├─ scripts/
│  └─ document_generators/  21 generator/one-off scripts (moved here)
├─ cleanup_backup/          files safe to remove later (see section 4)
├─ AI_Auto_Pakistan_Dataset/, Consented_Mechanic_Videos/, Facebook_Community_QA/, PakWheels_Curated_Research/
├─ Big_Data_PID_AutoData_Lake_4Weeks.pdf   (kept at root: OPEN_BIG_DATA_PID.bat opens it)
├─ JIRA_LOCAL_BOARD.html, jira_mapping.config (kept: OPEN_JIRA_APP.bat uses it)
├─ *.bat launchers, README.md, START_HERE.md, AGENTS.md
├─ Dockerfile, docker-compose.yml, .gitignore
└─ AutoCare_AI_Local_Setup_Report.md        (this report)
```

## 3. Files moved

**To `scripts/document_generators/` (21):** apply_perfect_lead_balance.py, build_architecture_docs.py, build_complete_100plus_jira.py, build_formal_fyp_proposal.py, build_jira_5member_workflow.py, build_jira_workflow_docs.py, build_pid_docx.py, build_pid_docx_4weeks.py, build_pid_pdf.py, build_pid_pdf_4weeks.py, data_defense.py, execute_final_rebalance.py, generate_defense_guide_docx.py, generate_defense_guide_pdf.py, generate_jira_board_app.py, generate_nontech_summary_docx.py, generate_nontech_summary_pdf.py, setup_dataset_and_chat.py, sync_rag_desktop.py, test_rebalance.py, update_jira_and_github_with_new_features.py.
*Why it is safe:* none of the app, tests or .bat files import or call them, and every one of them uses fixed absolute paths (old Antigravity folders), so where they sit does not matter.

**To `docs/deliverables/` (13):** AutoCare_AI_Complete_FYP_Proposal (.docx, .pdf), AutoCare_AI_Complete_Project_Guide_NonTech (.docx, .pdf), AutoCare_AI_Defense_and_Tough_Questions_Guide (.docx, .pdf), AutoCare_AI_Jira_Workflow_Backlog (.docx, .pdf), AutoCare_AI_System_Architecture (.docx, .pdf), Big_Data_PID_AutoData_Lake_4Weeks.docx, Big_Data_Project_Initiation_Document_AutoCare (.docx, .pdf).

Check: the file count was 345 before and 345 after, with identical names. Nothing was lost.

## 4. Files removed or backed up

Nothing was deleted. Moved into `cleanup_backup/`:

| Item | Category | Reason |
|---|---|---|
| `duplicates/JIRA_AGILE_WORKFLOW.md` | Duplicate | Byte-identical to `docs/JIRA_AGILE_WORKFLOW.md` |
| `python_cache/backend/**/__pycache__` (10 folders) | Generated | Python recreates these automatically on start (confirmed after restart) |

**File classification:**
- **Important / required for execution (preserved):** `backend/autocare/`, `backend/data_engine/`, `backend/autocare.db`, `backend/models/` (ONNX INT8/FP32 models, triage.pkl), `backend/data/`, `backend/.secret_key`, `backend/.env.example`, `backend/requirements.txt`, `frontend/dist/`, `frontend/src/`, all launchers.
- **Generated (can regenerate):** `frontend/dist/` (a rebuild gave identical file hashes), `__pycache__`, `backend/data/reports/*.md` (dataset quality reports).
- **Possibly unused (kept, needs your decision):** `models/*/model_fp32.onnx` (560 MB; the app runs on the INT8 models, but the FP32 versions are used for benchmarks), `AI_Auto_Pakistan_Dataset/youtube_raw/` (looks like a copy of `backend/data/raw/youtube/`, but it is part of the exported dataset bundle), `backend/data/reports/` (20 old quality reports).
- **Safe to remove:** only what is in `cleanup_backup/`.

**Git:** this folder has **no `.git` folder**. It is a shared copy, not your Git clone, so no Git history exists here to change. Nothing was committed or pushed, and https://github.com/abdullahaslam35/autocare-ai was not touched.

## 5. Dependencies installed

None on Windows: your Python already had every package the backend needs. (I used separate test copies only to run the test suite and a frontend build check.)

## 6. Configuration changes

None. There is no `backend\.env` (none was created or overwritten), so the app runs with built-in defaults: SQLite, ONNX INT8 models, extractive answers.

## 7. Code files modified

- `backend/requirements.txt`: added `imageio-ffmpeg>=0.4.9` (backup: `requirements.txt.bak_before_imageio`).
- No `.py`, `.jsx` or `.bat` file was changed.

## 8. Errors discovered

1. **Missing dependency:** `data_engine/media/video_processor.py` imports `imageio_ffmpeg`, which was not in `requirements.txt`. On a fresh install this breaks video processing, and 3 tests fail.
2. **Google sign-in can be faked (security):** `POST /api/v1/auth/google` accepts any email without checking with Google. Sending `{"email":"admin@autocare.pk"}` gave a working **admin** session.
3. **Wrong price quotes:** `price_estimator.find_best_matching_part` falls back to the first catalog item. Radiator, spark plug and battery quotes for a Corolla all returned "Front Ceramic Brake Pads".
4. **Broken launchers (existed before; not caused by the reorganization):** `OPEN_AUTOMOTIVE_DATASET_ENGINEER_CHAT.bat` needs a `chat_history\` folder and `OPEN_DATASET_FOLDER.bat` needs a `dataset\` folder. Neither folder exists in this bundle. They do exist in your other folder `Desktop\AutoCare_AI_Complete_Deliverable_2026-11-10`.
5. **Server stopped:** the server window had been closed during the session. I restarted it with `backend\start.bat`, and it started cleanly.

## 9. Errors fixed

- #1 is fixed (requirements line). Retest: 183/183 tests pass on a clean install.
- #2 and #3: fixes are written and tested (183/183 tests pass, plus checks for each sign-in and pricing case), but **not applied**. Copying them over the original files was blocked by your PC's safety check. The fixed files are in `Desktop\AutoCare_AI_Complete_Share_Bundle\` (`api.py`, `price_estimator.py`, `AutoCare_fixes.patch`). See section 15 to apply them.
- #4 was not fixed, because it would require copying folders from another project folder. Tell me if you want that.

## 10. Features tested (after the reorganization and restart)

| Feature | Result |
|---|---|
| Website loads at /app, signed-in session restored | Pass |
| Navigation: 12 owner screens render | Pass |
| Sign-in (owner/mechanic/admin), role protection 401/403 | Pass |
| Diagnostic chat: question → backend → RAG → cited answer | Pass (P0300: 4 claims, 4 citations, 0.7 s) |
| Hybrid retrieval (ONNX INT8 + FAISS + BM25 + INT8 reranker) | Pass |
| Evidence gate / abstention on off-topic question | Pass ("abstained") |
| Fault code detection, scanner photo OCR (RapidOCR) | Pass |
| Repair verifier, root cause, similar cases, knowledge graph | Pass |
| Vehicle health index, next-service prediction | Pass |
| Price catalog, quotes, estimate (water pump) | Pass |
| Workshop dispatch | Pass (placeholder workshops) |
| PDF report download | Pass |
| History, Corpus, Analytics, Settings, Dataset APIs | Pass |
| Backend log | Clean startup, no exceptions |
| Test suite | 183 passed, 0 failed (on a copy, with the dependency fix) |
| Educational from-scratch RAG (`run_rag_demo.py`) | Runs all 6 stages |

## 11. Features that could not be tested

- **AI answer generation (LLM):** no `AUTOCARE_LLM_API_KEY` and no Ollama, so answers are extractive (quoted from the manuals) and Urdu/Roman Urdu answers come out in English.
- **Damage photo assessment:** needs the same vision model; without it the result is "inconclusive".
- **Real Google OAuth:** not set up (no Google Client ID).
- **Write actions:** admin approve/reject/reindex, hardware benchmark, dataset collect/import/upload were not run, to protect your data.
- **Mobile apps:** not tested.
- **Vite dev server (port 5173):** not needed (the backend serves the built site), and npm could not be run in your Windows terminal from here. A build check of `frontend/src` gave the same output as the shipped `dist/`.

## 12. Backend localhost URL

`http://localhost:8000`. Health check: `http://localhost:8000/api/v1/health`. API docs: `http://localhost:8000/docs`.

## 13. Frontend localhost URL

`http://localhost:8000/app/#/dashboard` (served by the backend). Optional dev mode: `cd frontend && npm install && npm run dev` → `http://localhost:5173`.

Demo accounts (from README): owner@autocare.pk / mechanic@autocare.pk / admin@autocare.pk, password `password123`.

## 14. How to restart the application

1. Close the black server window (or press Ctrl+C in it).
2. Double-click `backend\start.bat` (or `OPEN_WEBSITE.bat` in the main folder, which also opens the browser).
3. Wait for "Application startup complete" (about 10 seconds).
4. Open `http://localhost:8000/app/#/dashboard`.

New laptop: double-click `SETUP_NEW_LAPTOP.bat` once (it installs packages and creates `backend\.env`).

## 15. Remaining requirements, missing keys and pending fixes

- **Optional AI key:** `AUTOCARE_LLM_API_KEY` (Groq or OpenAI) in `backend\.env`, or run Ollama locally. This enables generated answers in Urdu/Roman Urdu and damage-photo vision.
- **Optional:** `AUTOCARE_GOOGLE_CLIENT_ID` for real Google sign-in (only after the pending fix is applied).
- **Optional for data collection:** `YOUTUBE_API_KEY`, `FACEBOOK_ACCESS_TOKEN`.
- **Warning:** copying `.env.example` to `.env` without filling in a key sets `GENERATION_MODE=llm` with an empty key, so the app will try to use Ollama for answers.
- **Pending fixes (#2 Google sign-in, #3 price quotes):** to apply them:
  1. Copy `backend\autocare\api.py` and `price_estimator.py` into a new folder `backend\autocare\backup_before_fixes\`.
  2. Copy `api.py` and `price_estimator.py` from `Desktop\AutoCare_AI_Complete_Share_Bundle\` into `backend\autocare\`, replacing the originals.
  3. Restart the server (section 14).
- **Test data added during testing:** about 15 diagnostic questions and 1 damage check appear in the demo owner's History.
