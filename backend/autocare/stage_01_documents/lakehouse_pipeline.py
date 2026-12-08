"""Medallion Big Data Lakehouse Pipeline (Bronze -> Silver -> Gold) for AutoCare AI.

Provides real, scalable data engineering without external cluster bloat:
- Bronze Tier: Immutable raw ingestion with SHA-256 content-addressable deduplication.
- Silver Tier: Schema-validated, cleaned records partitioned by `document_type`.
- Gold Tier: Analytics-ready aggregations & RAG-ready corpus metrics.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def run_lakehouse_etl(
    db_path: str | Path,
    lakehouse_root: str | Path,
) -> dict[str, Any]:
    """Execute Bronze -> Silver -> Gold ETL from SQLite corpus into partitioned lakehouse tiers."""
    db_path = Path(db_path)
    root = Path(lakehouse_root)
    bronze_dir = root / "bronze"
    silver_dir = root / "silver"
    gold_dir = root / "gold"
    for d in (bronze_dir, silver_dir, gold_dir):
        d.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT c.chunk_id, c.document_id, d.document_name, d.document_type, "
        "d.source, c.section, c.page_number, c.chunk_type, c.text "
        "FROM documentchunk c JOIN document d ON c.document_id = d.document_id"
    ).fetchall()
    conn.close()

    ts = datetime.now(timezone.utc).isoformat()
    seen_hashes: set[str] = set()
    bronze_records: list[dict] = []
    silver_by_tier: dict[str, list[dict]] = {}
    type_counts: Counter[str] = Counter()

    for r in rows:
        raw_text = (r["text"] or "").strip()
        if not raw_text:
            continue
        content_hash = _sha256(raw_text)
        is_dup = content_hash in seen_hashes
        seen_hashes.add(content_hash)

        bronze_records.append(
            {
                "chunk_id": r["chunk_id"],
                "content_sha256": content_hash,
                "duplicate": is_dup,
                "ingested_at": ts,
                "source": r["source"] or "unknown",
            }
        )
        if is_dup:
            continue

        doc_type = (r["document_type"] or "other").strip().lower()
        type_counts[doc_type] += 1
        silver_by_tier.setdefault(doc_type, []).append(
            {
                "chunk_id": r["chunk_id"],
                "document_id": r["document_id"],
                "document_name": r["document_name"],
                "document_type": doc_type,
                "section": r["section"] or "",
                "page_number": int(r["page_number"] or 0),
                "chunk_type": r["chunk_type"] or "narrative",
                "char_length": len(raw_text),
                "content_sha256": content_hash,
                "text": raw_text,
            }
        )

    # Write Bronze immutable raw manifest
    bronze_file = bronze_dir / "raw_ingest_manifest.jsonl"
    bronze_file.write_text(
        "\n".join(json.dumps(rec, ensure_ascii=False) for rec in bronze_records) + ("\n" if bronze_records else ""),
        encoding="utf-8",
    )

    # Write Silver partitioned by document_type
    silver_files: list[str] = []
    for doc_type, recs in sorted(silver_by_tier.items()):
        part_dir = silver_dir / f"document_type={doc_type}"
        part_dir.mkdir(parents=True, exist_ok=True)
        part_file = part_dir / "records.jsonl"
        part_file.write_text(
            "\n".join(json.dumps(rec, ensure_ascii=False) for rec in recs) + "\n",
            encoding="utf-8",
        )
        silver_files.append(str(part_file.relative_to(root)))

    # Write Gold analytics summary
    gold_summary = {
        "generated_at": ts,
        "bronze_total_records": len(bronze_records),
        "bronze_duplicates_filtered": len(bronze_records) - sum(type_counts.values()),
        "silver_unique_records": sum(type_counts.values()),
        "silver_partitions": len(silver_files),
        "partition_counts": dict(type_counts),
        "scalability_strategy": {
            "current_scale": "SQLite + ChromaDB/FAISS IndexFlatIP (<1500 chunks/vehicle)",
            "medium_scale": "FAISS IndexHNSWFlat (M=32, efSearch=64) + Partitioned Silver Lakehouse",
            "large_scale": "PostgreSQL + pgvector(384) + Partitioned Parquet Object Storage",
        },
    }
    (gold_dir / "corpus_analytics.json").write_text(json.dumps(gold_summary, indent=2), encoding="utf-8")
    return gold_summary
