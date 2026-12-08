"""Regression tests for Hardware-Aware Trained RAG, FAISS, RapidOCR, and Telemetry."""
from __future__ import annotations

import base64
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from autocare.platform.accounts import Accounts
from autocare.api import app
from autocare.platform.auth import make_token
from autocare.stage_07_evaluation.benchmark import get_system_hardware_info
from autocare.platform.config import Settings
from autocare.stage_06_generation_validation.generation import ExtractiveGenerator, build_generator
from autocare.stage_04_embeddings_vectors.ml import HashingEmbedder, OverlapReranker, describe_ml_runtime
from autocare.stage_04_embeddings_vectors.repository import ChunkRecord, encode_embedding
from autocare.stage_05_retrieval.retrieval import ScopedIndex
from autocare.stage_02_loaders.scan import RapidOcrCodeReader, SmartFallbackCodeReader, build_code_reader, read_codes
from fixtures import TEST_SETTINGS, build

ASSETS = Path(__file__).parent / "assets"


class HardwareAndRetrievalTests(unittest.TestCase):
    def test_faiss_flat_and_hnsw_index_selection(self):
        emb = HashingEmbedder(dim=64)
        texts = [f"Cylinder misfire diagnostic passage sample {i}" for i in range(12)]
        vecs = emb.encode(texts)
        chunks = [
            ChunkRecord(
                chunk_id=f"c-{i}",
                document_id="doc-1",
                document_name="Manual",
                document_type="owner_manual",
                version="model_scope:corolla",
                section=f"Sec {i}",
                page_number=i + 1,
                text=txt,
                chunk_type="narrative",
                embedding=vec,
            )
            for i, (txt, vec) in enumerate(zip(texts, vecs))
        ]
        flat = ScopedIndex(chunks, dim=64, hnsw_threshold=100)
        self.assertEqual(flat.dense_backend, "faiss_flat_ip")
        hnsw = ScopedIndex(chunks, dim=64, hnsw_threshold=10)
        self.assertEqual(hnsw.dense_backend, "faiss_hnsw_ip")

    def test_system_hardware_and_runtime_descriptor(self):
        hw = get_system_hardware_info()
        self.assertGreaterEqual(hw["logical_cores"], 1)
        self.assertIn("cpu_model", hw)
        rt = describe_ml_runtime(HashingEmbedder(), OverlapReranker())
        self.assertEqual(rt["embedder_class"], "HashingEmbedder")
        self.assertEqual(rt["embedder_dim"], 512)

    def test_rapidocr_code_reader_real_scanner_asset(self):
        img_bytes = (ASSETS / "scanner_p0301.jpg").read_bytes()
        data_url = "data:image/jpeg;base64," + base64.b64encode(img_bytes).decode()
        svc, _, _ = build()
        reader = RapidOcrCodeReader()
        out = read_codes(reader, svc.repo, data_url, 6_000_000)
        self.assertEqual(out["method"], "rapidocr")
        self.assertEqual(out["status"], "read")
        self.assertTrue(any(c["code"] == "P0301" for c in out["codes"]))

    def test_build_code_reader_modes(self):
        self.assertIsInstance(build_code_reader(Settings(code_reader="off")), SmartFallbackCodeReader)
        self.assertIsInstance(build_code_reader(Settings(code_reader="rapidocr")), RapidOcrCodeReader)
        self.assertIsInstance(build_code_reader(Settings(code_reader="auto", llm_api_key="")), RapidOcrCodeReader)

    def test_extractive_generator_deduplicates_sentences(self):
        gen = build_generator(Settings(generation_mode="extractive"))
        self.assertIsInstance(gen, ExtractiveGenerator)
        c1 = ChunkRecord("1", "d1", "Doc", "owner_manual", "1", "Sec", 10, "Check spark plugs. Check spark plugs.", "narrative", None)
        from autocare.stage_05_retrieval.retrieval import Evidence
        from autocare.stage_04_embeddings_vectors.repository import VehicleProfile
        veh = VehicleProfile("uv1", "u1", "v1", "Toyota", "Corolla", None, 2020, None, None)
        out = gen.generate("misfire", "en", veh, [Evidence(c1, 0.9, 0.9, False, "E1")])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["text"], "Check spark plugs.")

    def test_analytics_and_corpus_endpoints_expose_hardware_fields(self):
        svc, _, db = build(triage=True)
        accounts = Accounts(db, TEST_SETTINGS)
        uid = accounts.register_owner("Owner", "hw_owner@example.com", "password123")["user_id"]
        token = make_token(uid, "owner")

        old_svc = getattr(app.state, "service", None)
        old_acc = getattr(app.state, "accounts", None)
        app.state.service = svc
        app.state.accounts = accounts
        try:
            client = TestClient(app, raise_server_exceptions=False)
            res_a = client.get("/api/v1/analytics/model-reliability", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(res_a.status_code, 200)
            body_a = res_a.json()
            self.assertIn("hardware", body_a)
            self.assertIn("runtime", body_a)

            res_c = client.get("/api/v1/corpus/overview", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(res_c.status_code, 200)
            body_c = res_c.json()
            self.assertIn("source_breakdown", body_c)
            self.assertIn("runtime", body_c)
        finally:
            app.state.service = old_svc
            app.state.accounts = old_acc

    def test_load_settings_anchors_relative_paths_to_backend_dir(self):
        import os
        from autocare.platform.config import load_settings

        prev_cwd = os.getcwd()
        backend_dir = Path(__file__).resolve().parent.parent
        repo_root = backend_dir.parent
        try:
            os.chdir(str(repo_root))
            s = load_settings()
            self.assertIn(backend_dir.as_posix().lower(), s.database_url.lower())
            self.assertIn(str(backend_dir).lower(), s.triage_model_path.lower())
        finally:
            os.chdir(prev_cwd)

    def test_offline_damage_assessor_fallback_returns_inconclusive_audit(self):
        from autocare.stage_02_loaders.damage import OfflineDamagePrecheckAssessor, build_damage_assessor

        assessor = build_damage_assessor(Settings(llm_api_key=""))
        self.assertIsInstance(assessor, OfflineDamagePrecheckAssessor)
        img_bytes = (ASSETS / "car_panel.jpg").read_bytes()
        res = assessor.assess(img_bytes, "image/jpeg")
        self.assertEqual(res.status, "inconclusive")
        self.assertEqual(res.method, "local_image_audit")

    def test_urdu_glossary_expands_brake_noise_query(self):
        from autocare.stage_02_loaders.language import expansion_terms

        exp = expansion_terms("بریک لگاتے وقت آواز آتی ہے", "ur")
        self.assertIn("brake", exp)
        self.assertIn("noise", exp)


if __name__ == "__main__":
    unittest.main()
