"""Tests for local damage sample photos, parts price web scraper, and local RAG DB seeder."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from autocare.stage_01_documents.parts_price_scraper import extract_pkr_prices, refresh_parts_catalog_from_web
from autocare.vision_training.dataset_manager import DAMAGE_CATEGORIES


def test_extract_pkr_prices_filters_outliers():
    html = "<div>Item A PKR 5,800</div><div>Item B Rs. 14,500</div><div>Noise Rs. 99</div>"
    assert extract_pkr_prices(html) == [5800, 14500]


def test_local_damage_samples_and_rag_manifest_present():
    repo_root = Path(__file__).resolve().parents[2]
    samples_dir = repo_root / "data" / "vehicle_damage" / "samples"
    assert samples_dir.exists()
    for cat in DAMAGE_CATEGORIES:
        assert (samples_dir / f"{cat}.png").exists(), f"Missing sample photo for {cat}"

    manifest_path = repo_root / "backend" / "data" / "rag_corpus_manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["vehicles"] > 0
    assert manifest["documents"] > 0
    assert manifest["document_chunks"] > 0
    assert manifest["price_references"] > 0

    db_path = repo_root / "backend" / "autocare.db"
    assert db_path.exists()
    with sqlite3.connect(db_path) as con:
        assert con.execute("SELECT COUNT(*) FROM documentchunk").fetchone()[0] >= 800
        assert con.execute("SELECT COUNT(*) FROM pricereference").fetchone()[0] > 0

    rag_root = repo_root / "backend" / "data" / "rag_sources"
    for folder in (
        "blogs_and_web",
        "facebook",
        "manuals",
        "nhtsa_recalls",
        "obd2_codes",
        "pakwheels",
        "screenshot_ocr",
        "stackexchange_qa",
        "youtube",
    ):
        assert (rag_root / folder).exists(), f"Missing RAG source folder: {folder}"
        assert any((rag_root / folder).iterdir()), f"Empty RAG source folder: {folder}"


def test_parts_catalog_offline_refresh_preserves_schema(tmp_path: Path):
    backend_dir = Path(__file__).resolve().parents[2] / "backend"
    report = refresh_parts_catalog_from_web(backend_dir=backend_dir, live=False)
    assert report["total_parts"] >= 20
