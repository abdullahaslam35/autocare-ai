"""Bridges the multi-source Data Engine Lakehouse into the Live RAG Vector & BM25 Store.

1. Re-embeds all existing OEM Owner Manuals, SAE OBD-II Codes, and Approved Mechanic Notes
   with the trained ONNX INT8 AutoCare Retriever (`384`-d).
2. Ingests cleaned, deduplicated records from YouTube Transcripts, Screenshot OCR,
   Stack Exchange Mechanics, NHTSA Recalls/Complaints, and Open Web Technical Guides
   into `document` & `documentchunk` with strict vehicle-scope provenance.

Usage (from backend/):
    python -m ingest.bridge_lakehouse
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sqlite3
import sys
import uuid
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from autocare.platform.config import load_settings
from autocare.stage_04_embeddings_vectors.db import Database
from autocare.stage_04_embeddings_vectors.ml import build_models
from autocare.stage_04_embeddings_vectors.repository import Repository, encode_embedding
from ingest.generate_manuals import seed_manuals_into_db

LAKEHOUSE_DOC_TYPES = (
    "youtube_transcript",
    "youtube_community",
    "screenshot_ocr",
    "stackexchange_qa",
    "nhtsa_recall",
    "web_research",
)

SOURCE_ID_TO_DOC_TYPE = {
    "youtube_transcripts": "youtube_transcript",
    "youtube_official_api": "youtube_community",
    "screenshot_ocr_records": "screenshot_ocr",
    "stackexchange_mechanics": "stackexchange_qa",
    "nhtsa_official_api": "nhtsa_recall",
    "web_automotive_research": "web_research",
}


def _reembed_existing_chunks(repo: Repository, embedder) -> int:
    rows = repo.db.query(
        "SELECT c.chunk_id, c.section, c.text FROM documentchunk c "
        "JOIN document d ON d.document_id = c.document_id "
        "WHERE d.document_type IN ('owner_manual', 'dtc_reference', 'mechanic_note')"
    )
    if not rows:
        return 0
    texts = [f"{r.get('section') or ''}\n{r['text']}".strip() for r in rows]
    vecs = embedder.encode(texts)
    updates = [
        {"chunk_id": r["chunk_id"], "embedding": encode_embedding(vec)}
        for r, vec in zip(rows, vecs)
    ]
    repo.db.executemany(
        "UPDATE documentchunk SET embedding = :embedding WHERE chunk_id = :chunk_id",
        updates,
    )
    return len(updates)


_EXCLUDED_FOREIGN_MODELS = (
    "accord", "camry", "cr-v", "crv", "city", "mehran", "wagon r", "alto", "cultus",
    "sportage", "elantra", "prius", "focus", "marquis", "mustang", "f-150", "bmw",
    "audi", "nissan", "chevrolet", "mazda", "subaru", "jeep", "dodge", "lexus",
    "volkswagen", "hyundai", "kia", "ford", "bolan", "mira", "passo", "vitz", "yaris",
)


def _scope_vehicle_for_record(
    make: str,
    model: str,
    title: str = "",
    src_id: str = "",
) -> tuple[str | None, str] | None:
    mk = (make or "").strip().lower()
    mo = (model or "").strip().lower()
    tl = (title or "").strip().lower()
    # Explicit vehicle mention in title overrides noisy metadata tags
    for corpus_text in (tl, f"{mk} {mo}"):
        if "corolla" in corpus_text and "civic" not in tl and "swift" not in tl:
            return "toyota-corolla-2020-altis-1-6", "model_scope:toyota_corolla"
        if "civic" in corpus_text:
            return "honda-civic-2020-oriel-cvt", "model_scope:honda_civic"
        if "swift" in corpus_text:
            return "suzuki-swift-2020-dlx-at", "model_scope:suzuki_swift"

    combined = f"{mk} {mo} {tl}"
    if any(foreign in combined for foreign in _EXCLUDED_FOREIGN_MODELS):
        return None

    generic_makes = {"", "generic", "universal", "multi-model", "unknown"}
    generic_models = {"", "multi-model", "obd-ii standard", "unknown"}
    if mk in generic_makes and mo in generic_models:
        return None, "universal"
    if src_id in ("youtube_transcripts", "screenshot_ocr_records", "web_automotive_research") and mk in generic_makes | {"toyota", "honda", "suzuki"}:
        return None, "universal"
    return None  # Model-specific record outside supported Corolla/Civic/Swift scope


_SOCIAL_NOISE_RE = re.compile(
    r"(https?://\S+|@\w[\w.-]*|\[(?:EMAIL|PLATE|PHONE)\s*REDACTED\]|"
    r"(?:hi\s+friends|thanks?\s+for\s+watching|please\s+subscribe|check\s+out\s+my|"
    r"follow\s+me\s+on|edited\s+by\s+\w+|link\s+in\s+bio|join\s+this\s+channel|"
    r"viewer\s+problem\s+reports\s*:?))",
    re.I,
)


def _clean_technical_text(raw: str) -> str:
    txt = _SOCIAL_NOISE_RE.sub(" ", raw or "")
    txt = re.sub(r"(?:\s*#\w+){2,}", " ", txt)
    parts = [p.strip() for p in re.split(r"[\n|]+", txt) if p.strip()]
    kept = []
    for p in parts:
        low = p.lower()
        if any(spam in low for spam in ("subscribe", "facebook", "twitter", "instagram", "amazon", "amzn.to", "location kya", "whatsapp")):
            continue
        if len(p) < 16:
            continue
        kept.append(p)
    cleaned = ". ".join(kept) if kept else re.sub(r"\s+", " ", txt).strip()
    return re.sub(r"\s+", " ", cleaned).strip()


def bridge_lakehouse_to_rag(
    max_per_source: dict[str, int] | None = None,
) -> dict[str, Any]:
    s = load_settings()
    db = Database(s.database_url)
    db.create_schema()
    repo = Repository(db)
    embedder, _ = build_models(s)

    # Clear previously bridged lakehouse docs cleanly for idempotent rebuild
    for dtype in LAKEHOUSE_DOC_TYPES:
        repo.delete_documents_by_type(dtype)

    # If owner manuals or DTCs are missing, ensure manuals exist cleanly, then re-embed
    manual_count = db.query("SELECT COUNT(*) AS n FROM document WHERE document_type='owner_manual'")[0]["n"]
    if manual_count == 0:
        seed_manuals_into_db(repo, embedder)
    reembedded_core = _reembed_existing_chunks(repo, embedder)

    limits = max_per_source or {
        "youtube_transcripts": 250,
        "screenshot_ocr_records": 200,
        "web_automotive_research": 100,
        "youtube_official_api": 220,
        "stackexchange_mechanics": 900,
        "nhtsa_official_api": 700,
    }

    db_path = Path(s.database_url.replace("sqlite:///", ""))
    if not db_path.is_absolute():
        db_path = BACKEND_DIR / db_path

    # Fetch rich records from data engine diagnostic_records joined with vehicle_fleet
    raw_conn = sqlite3.connect(str(db_path))
    raw_conn.row_factory = sqlite3.Row
    rows_to_chunk: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()

    for src_id, limit in limits.items():
        sql = """
            SELECT dr.record_id, dr.source_id, dr.problem_title, dr.problem_description,
                   dr.recommended_solution, dr.suspected_causes_json, dr.severity,
                   dr.estimated_cost_pkr, dr.source_url, dr.collection_date,
                   vf.make, vf.model, vf.manufacturing_year
            FROM diagnostic_records dr
            LEFT JOIN vehicle_fleet vf ON vf.vehicle_id = dr.vehicle_id
            WHERE dr.source_id = ?
              AND length(coalesce(dr.problem_description, '')) >= 40
            ORDER BY
              CASE WHEN length(coalesce(dr.recommended_solution, '')) > 30 THEN 0 ELSE 1 END,
              coalesce(dr.confidence_score, 0.5) DESC,
              dr.record_id
            LIMIT ?
        """
        recs = raw_conn.execute(sql, (src_id, limit * 2)).fetchall()
        kept_src = 0
        for r in recs:
            title = (r["problem_title"] or "").strip()
            desc = (r["problem_description"] or "").strip()
            sol = (r["recommended_solution"] or "").strip()
            if src_id in ("youtube_official_api", "stackexchange_mechanics", "nhtsa_official_api") and len(sol) < 25 and src_id != "nhtsa_official_api":
                continue

            fp = hashlib.sha256(f"{title.lower()}|{desc[:160].lower()}".encode("utf-8", errors="ignore")).hexdigest()[:16]
            if fp in seen_hashes:
                continue
            seen_hashes.add(fp)

            make = r["make"] or "Generic"
            model = r["model"] or "Multi-Model"
            scoped = _scope_vehicle_for_record(make, model, title=title, src_id=src_id)
            if scoped is None:
                continue
            vid, ver_tag = scoped

            clean_desc = _clean_technical_text(desc) if src_id in ("youtube_official_api", "youtube_transcripts") else desc
            clean_sol = _clean_technical_text(sol) if src_id in ("youtube_official_api", "youtube_transcripts") else sol
            if src_id == "youtube_official_api" and len(clean_sol) < 30:
                continue

            display_model = model if (len(model) <= 32 and "|" not in model) else "Multi-Model"
            clean_title = _clean_technical_text(title) if "[PLATE" in title or "#" in title else title
            if clean_title and clean_title.lower().startswith((make.lower(), display_model.lower(), "toyota", "honda", "suzuki")):
                header = clean_title
            elif clean_title:
                header = f"{make} {display_model}: {clean_title}"
            else:
                header = f"{make} {display_model} Diagnostic Note"
            text_parts = [header]
            if clean_desc and clean_desc != clean_title:
                text_parts.append(clean_desc[:750])
            if clean_sol:
                text_parts.append(f"Solution / Remedy: {clean_sol[:750]}")
            if r["estimated_cost_pkr"]:
                text_parts.append(f"Estimated Benchmark Cost: PKR {int(float(r['estimated_cost_pkr'])):,}")
            chunk_text = "\n".join(text_parts).strip()
            if len(chunk_text) < 48:
                continue

            rows_to_chunk.append({
                "record_id": r["record_id"],
                "source_id": src_id,
                "doc_type": SOURCE_ID_TO_DOC_TYPE[src_id],
                "vehicle_id": vid,
                "version": ver_tag,
                "section": (title or make + " " + model)[:140],
                "text": chunk_text,
                "source_url": r["source_url"] or f"lakehouse://{src_id}/{r['record_id']}",
            })
            kept_src += 1
            if kept_src >= limit:
                break

    raw_conn.close()

    # Group into logical documents by (doc_type, vehicle_id) for clean citations
    grouped: dict[tuple[str, str | None, str], list[dict[str, Any]]] = {}
    for item in rows_to_chunk:
        key = (item["doc_type"], item["vehicle_id"], item["version"])
        grouped.setdefault(key, []).append(item)

    doc_names = {
        "youtube_transcript": "YouTube Pakistani Mechanic & Owner Spoken Transcripts",
        "youtube_community": "YouTube Automotive Comment & Symptom Solutions",
        "screenshot_ocr": "Diagnostic Scanner & Keyframe OCR Captures (RapidOCR)",
        "stackexchange_qa": "Stack Exchange Mechanics Verified Q&A (CC BY-SA 4.0)",
        "nhtsa_recall": "NHTSA Vehicle Recalls & Safety Defect Bulletins",
        "web_research": "Open Web Automotive Engineering Reference (CC BY-SA 4.0)",
    }

    total_docs = 0
    total_chunks = 0
    per_type_counts: dict[str, int] = {}

    for (dtype, vid, ver_tag), items in grouped.items():
        doc_id = str(uuid.uuid4())
        repo.insert_document({
            "document_id": doc_id,
            "vehicle_id": vid,
            "document_name": doc_names.get(dtype, dtype),
            "document_type": dtype,
            "version": ver_tag,
            "source": f"AutoCare Data Lakehouse ({dtype})",
            "license_note": "Provenance-tagged curated community/public corpus",
            "ingest_date": dt.date.today().isoformat(),
        })
        total_docs += 1

        texts = [f"{it['section']}\n{it['text']}" for it in items]
        vecs = embedder.encode(texts)
        chunk_rows = []
        for idx, (it, vec) in enumerate(zip(items, vecs), start=1):
            chunk_rows.append({
                "chunk_id": f"lh-{dtype[:6]}-{idx:04d}-{uuid.uuid4().hex[:6]}",
                "document_id": doc_id,
                "section": it["section"],
                "page_number": idx,
                "text": it["text"],
                "embedding": encode_embedding(vec),
                "chunk_type": dtype,
            })
        repo.insert_chunks(chunk_rows)
        total_chunks += len(chunk_rows)
        per_type_counts[dtype] = per_type_counts.get(dtype, 0) + len(chunk_rows)

    summary = {
        "reembedded_core_chunks": reembedded_core,
        "lakehouse_documents_inserted": total_docs,
        "lakehouse_chunks_inserted": total_chunks,
        "per_source_chunks": per_type_counts,
        "embedding_dim": embedder.dim,
        "embedder_model": getattr(embedder, "model_label", type(embedder).__name__),
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    bridge_lakehouse_to_rag()
