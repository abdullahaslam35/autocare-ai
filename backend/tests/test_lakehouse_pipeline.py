"""Tests for Medallion Bronze -> Silver -> Gold Lakehouse ETL pipeline."""
from __future__ import annotations

import json
from pathlib import Path

from autocare.stage_01_documents.lakehouse_pipeline import run_lakehouse_etl


def test_medallion_lakehouse_etl_runs_and_deduplicates(tmp_path: Path):
    backend_dir = Path(__file__).resolve().parents[1]
    db_path = backend_dir / "autocare.db"
    assert db_path.exists()

    summary = run_lakehouse_etl(db_path=db_path, lakehouse_root=tmp_path / "lakehouse")
    assert summary["bronze_total_records"] >= 800
    assert summary["silver_unique_records"] > 0
    assert summary["silver_partitions"] >= 3
    assert (tmp_path / "lakehouse" / "bronze" / "raw_ingest_manifest.jsonl").exists()
    gold = tmp_path / "lakehouse" / "gold" / "corpus_analytics.json"
    assert gold.exists()
    data = json.loads(gold.read_text(encoding="utf-8"))
    assert "scalability_strategy" in data
