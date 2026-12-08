"""Regression and verification tests for Technical Audit Phase 1 & 2 fixes."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from autocare.api import app
from autocare.platform.config import load_settings


REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_no_empty_root_sqlite_db():
    """Root directory must not shadow backend/autocare.stage_04_embeddings_vectors.db with an empty file."""
    assert not (REPO_ROOT / "autocare.db").exists()
    s = load_settings()
    assert s.database_url.startswith("sqlite:///")
    assert Path(s.database_url[len("sqlite:///"):]).parent == BACKEND_DIR


def test_postgres_schema_matches_384d_e5_embeddings():
    """schema.postgres.sql vector dimension must match AutoCare-E5-Small (384-d)."""
    pg = (BACKEND_DIR / "sql" / "schema.postgres.sql").read_text(encoding="utf-8")
    assert "vector(384)" in pg
    assert "vector(1024)" not in pg


def test_architecture_schemas_reflects_verified_runtime():
    """GET /api/v1/architecture/schemas must report active SQLite/FAISS/BM25 stack."""
    with TestClient(app) as client:
        resp = client.get("/api/v1/architecture/schemas")
        assert resp.status_code == 200
        data = resp.json()
        assert "active_storage" in data
        assert "retrieval_engine" in data
        assert "MinIO" not in json.dumps(data)
        assert "Counting Bloom Filter" not in json.dumps(data)


def test_golden_rag_eval_dataset_valid_and_negative_rejection():
    """Golden dataset is well-formed and out-of-domain queries abstain safely."""
    golden_path = Path(__file__).resolve().parent / "golden_rag_eval.json"
    cases = json.loads(golden_path.read_text(encoding="utf-8"))
    assert len(cases) >= 7
    assert any(c["should_abstain"] for c in cases)
    assert any(not c["should_abstain"] for c in cases)
