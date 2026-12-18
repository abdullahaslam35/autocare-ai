"""Local RAG & SQLite Knowledge Base Seeder.

Ingests local CSV/JSON/manual text files into `backend/autocare.db`:
- `backend/data/vehicles.csv` -> `vehicle`
- `backend/data/obd2_codes.csv` -> `diagnosticcode`
- `backend/data/manuals/manuals_index.json` + `.txt` files -> `document` & `documentchunk` (with embeddings)
- `backend/data/pakistan_automotive_parts_catalog.json` -> `pricereference`
- `AutomotiveKnowledgeGraph` -> `graphnode` & `graphedge`
Also writes `backend/data/rag_corpus_manifest.json` for local inspection.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any

from autocare.platform.config import load_settings
from autocare.stage_04_embeddings_vectors.db import Database
from autocare.stage_04_embeddings_vectors.ml import build_models
from autocare.stage_04_embeddings_vectors.repository import Repository, encode_embedding
from autocare.stage_05_retrieval.knowledge_graph import AutomotiveKnowledgeGraph


def _chunk_text(text: str, max_chars: int = 550, overlap: int = 80) -> list[tuple[str, str]]:
    """Split manual text into (section, chunk_text) pairs."""
    blocks = [b.strip() for b in text.split("\n\n") if b.strip()]
    chunks: list[tuple[str, str]] = []
    cur_section = "General"
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if lines and len(lines[0]) < 70 and lines[0].endswith(":"):
            cur_section = lines[0].rstrip(":")
        if len(blk) <= max_chars:
            chunks.append((cur_section, blk))
        else:
            start = 0
            while start < len(blk):
                end = min(len(blk), start + max_chars)
                chunks.append((cur_section, blk[start:end].strip()))
                if end >= len(blk):
                    break
                start = max(0, end - overlap)
    return chunks


def seed_local_rag_database(backend_dir: Path | None = None) -> dict[str, Any]:
    backend_dir = backend_dir or Path(__file__).resolve().parents[2]
    data_dir = backend_dir / "data"
    settings = load_settings()
    db_path = backend_dir / "autocare.db"
    schema_file = backend_dir / "sql" / "schema.sqlite.sql"
    if schema_file.exists():
        import sqlite3
        with sqlite3.connect(db_path) as _con:
            _con.executescript(schema_file.read_text(encoding="utf-8"))
    db = Database(f"sqlite:///{db_path}")

    repo = Repository(db)
    embedder, _ = build_models(settings)

    # 1. Vehicles
    vehicles_csv = data_dir / "vehicles.csv"
    vehicle_count = 0
    vehicle_lookup: dict[tuple[str, int], str] = {}
    if vehicles_csv.exists():
        with vehicles_csv.open("r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if not (row.get("vehicle_id") and row.get("manufacturer") and row.get("model") and row.get("year")):
                    continue
                vid = row["vehicle_id"].strip()
                db.execute(
                    """
                    INSERT INTO vehicle (vehicle_id, manufacturer, model, variant, year, engine, transmission, fuel_type)
                    VALUES (:vehicle_id, :manufacturer, :model, :variant, :year, :engine, :transmission, :fuel_type)
                    ON CONFLICT(vehicle_id) DO UPDATE SET
                        manufacturer=excluded.manufacturer, model=excluded.model,
                        variant=excluded.variant, year=excluded.year,
                        engine=excluded.engine, transmission=excluded.transmission,
                        fuel_type=excluded.fuel_type
                    """,
                    {
                        "vehicle_id": vid,
                        "manufacturer": row["manufacturer"].strip(),
                        "model": row["model"].strip(),
                        "variant": (row.get("variant") or "").strip() or None,
                        "year": int(row["year"]),
                        "engine": (row.get("engine") or "").strip() or None,
                        "transmission": (row.get("transmission") or "").strip() or None,
                        "fuel_type": (row.get("fuel_type") or "").strip() or None,
                    },
                )
                key = (f"{row['manufacturer'].strip().lower()}_{row['model'].strip().lower()}", int(row["year"]))
                vehicle_lookup.setdefault(key, vid)
                vehicle_count += 1

    # 2. OBD-II Diagnostic Codes
    obd_csv = data_dir / "obd2_codes.csv"
    code_count = 0
    if obd_csv.exists():
        with obd_csv.open("r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if not (row.get("code") and row.get("description")):
                    continue
                repo.upsert_diagnostic_code(
                    {
                        "code": (row.get("code") or "").strip().upper(),
                        "description": (row.get("description") or "").strip(),
                        "system": (row.get("system") or "Powertrain").strip(),
                        "possible_causes": (row.get("possible_causes") or "").strip(),
                        "symptoms": (row.get("symptoms") or "").strip(),
                        "severity": (row.get("severity") or "Medium").strip(),
                        "source_ref": (row.get("source_ref") or "SAE J2012").strip(),
                    }
                )
                code_count += 1

    # 3. Manuals -> document & documentchunk
    index_path = data_dir / "manuals" / "manuals_index.json"
    doc_count = 0
    chunk_count = 0
    manifest_docs: list[dict[str, Any]] = []
    if index_path.exists():
        repo.delete_documents_by_type("manual")
        entries = json.loads(index_path.read_text(encoding="utf-8"))
        today = dt.date.today().isoformat()
        for entry in entries:
            txt_rel = entry.get("txt_path", "").replace("\\", "/")
            txt_file = backend_dir / txt_rel
            if not txt_file.exists():
                continue
            raw_text = txt_file.read_text(encoding="utf-8", errors="ignore").strip()
            if not raw_text:
                continue
            veh_key = (entry.get("vehicle", "").lower(), int(entry.get("year", 2020)))
            vid = vehicle_lookup.get(veh_key)
            doc_id = "doc_" + hashlib.sha1(txt_rel.encode()).hexdigest()[:12]
            repo.insert_document(
                {
                    "document_id": doc_id,
                    "vehicle_id": vid,
                    "document_name": entry.get("title", txt_file.stem),
                    "document_type": "manual",
                    "version": str(entry.get("year", "")),
                    "source": entry.get("url", str(txt_rel)),
                    "license_note": "local_oem_reference",
                    "ingest_date": today,
                }
            )
            doc_count += 1
            pairs = _chunk_text(raw_text)
            texts = [p[1] for p in pairs]
            vecs = embedder.encode(texts) if texts else []
            chunk_rows = []
            for idx, ((sec, chunk_txt), vec) in enumerate(zip(pairs, vecs), start=1):
                cid = f"{doc_id}_c{idx:03d}"
                chunk_rows.append(
                    {
                        "chunk_id": cid,
                        "document_id": doc_id,
                        "section": sec,
                        "page_number": idx,
                        "text": chunk_txt,
                        "embedding": encode_embedding(vec),
                        "chunk_type": "manual_section",
                    }
                )
            if chunk_rows:
                repo.insert_chunks(chunk_rows)
                chunk_count += len(chunk_rows)
            manifest_docs.append(
                {
                    "document_id": doc_id,
                    "title": entry.get("title", txt_file.stem),
                    "vehicle_id": vid,
                    "txt_path": txt_rel,
                    "chunks": len(chunk_rows),
                }
            )

    # 3b. Multi-source JSONL corpus under backend/data/rag_sources/
    rag_sources_dir = data_dir / "rag_sources"
    if rag_sources_dir.exists():
        from autocare.stage_01_documents.populate_rag_sources import populate_all_rag_sources
        populate_all_rag_sources(backend_dir)
        today = dt.date.today().isoformat()
        for jsonl_file in sorted(rag_sources_dir.rglob("*.jsonl")):
            rows_raw = [
                json.loads(ln)
                for ln in jsonl_file.read_text(encoding="utf-8", errors="ignore").splitlines()
                if ln.strip()
            ]
            if not rows_raw:
                continue
            doc_type = rows_raw[0].get("document_type") or jsonl_file.parent.name
            repo.delete_documents_by_type(doc_type)
            doc_id = "doc_" + hashlib.sha1(str(jsonl_file.relative_to(data_dir)).encode()).hexdigest()[:12]
            repo.insert_document(
                {
                    "document_id": doc_id,
                    "vehicle_id": None,
                    "document_name": rows_raw[0].get("document_name") or jsonl_file.stem,
                    "document_type": doc_type,
                    "version": "1.0",
                    "source": str(jsonl_file.relative_to(backend_dir)).replace("\\", "/"),
                    "license_note": "curated_rag_source",
                    "ingest_date": today,
                }
            )
            doc_count += 1
            texts = [r.get("text", "") for r in rows_raw if r.get("text")]
            vecs = embedder.encode(texts) if texts else []
            chunk_rows = []
            for idx, (r, vec) in enumerate(zip([r for r in rows_raw if r.get("text")], vecs), start=1):
                cid = f"{doc_id}_{r.get('chunk_id', idx)}"
                chunk_rows.append(
                    {
                        "chunk_id": cid,
                        "document_id": doc_id,
                        "section": r.get("section") or jsonl_file.parent.name,
                        "page_number": int(r.get("page_number") or idx),
                        "text": r["text"],
                        "embedding": encode_embedding(vec),
                        "chunk_type": r.get("chunk_type") or doc_type,
                    }
                )
            if chunk_rows:
                repo.insert_chunks(chunk_rows)
                chunk_count += len(chunk_rows)
            manifest_docs.append(
                {
                    "document_id": doc_id,
                    "title": rows_raw[0].get("document_name") or jsonl_file.stem,
                    "document_type": doc_type,
                    "source_file": str(jsonl_file.relative_to(backend_dir)).replace("\\", "/"),
                    "chunks": len(chunk_rows),
                }
            )

    # 4. Parts Catalog -> pricereference
    parts_json = data_dir / "pakistan_automotive_parts_catalog.json"
    price_count = 0
    if parts_json.exists():
        catalog = json.loads(parts_json.read_text(encoding="utf-8"))
        db.execute("DELETE FROM pricereference")
        today = dt.date.today().isoformat()
        for item in catalog:
            pid = item.get("part_id", f"PK-{price_count+1:03d}")
            db.execute(
                """
                INSERT INTO pricereference (
                    price_id, vehicle_id, part_or_service, part_type,
                    price_low, price_high, city, source, collected_on, observation_count
                ) VALUES (
                    :price_id, :vehicle_id, :part_or_service, :part_type,
                    :price_low, :price_high, :city, :source, :collected_on, :observation_count
                )
                """,
                {
                    "price_id": pid,
                    "vehicle_id": None,
                    "part_or_service": f"{item['vehicle_model']} - {item['part_name']}",
                    "part_type": "oem",
                    "price_low": float(item.get("oem_price_min_pkr", 0)),
                    "price_high": float(item.get("oem_price_max_pkr", 0)),
                    "city": "Lahore/Karachi/Rawalpindi",
                    "source": item.get("source_url", "pakistan_automotive_parts_catalog"),
                    "collected_on": item.get("scraped_at", today)[:10],
                    "observation_count": int(item.get("live_listings_count") or 1),
                },
            )
            price_count += 1

    # 5. Knowledge Graph initialization
    kg = AutomotiveKnowledgeGraph(db)
    kg_nodes = db.query("SELECT COUNT(*) AS n FROM graphnode")[0]["n"]
    kg_edges = db.query("SELECT COUNT(*) AS n FROM graphedge")[0]["n"]

    summary = {
        "database_path": str(db_path),
        "seeded_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "vehicles": vehicle_count,
        "diagnostic_codes": code_count,
        "documents": doc_count,
        "document_chunks": chunk_count,
        "price_references": price_count,
        "graph_nodes": kg_nodes,
        "graph_edges": kg_edges,
        "sample_documents": manifest_docs[:10],
    }
    (data_dir / "rag_corpus_manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(seed_local_rag_database(), indent=2))
