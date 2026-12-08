"""Regression tests covering backend fixes identified in SDD Phase 2 audit."""
from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from autocare.platform.accounts import Accounts
from autocare.api import app
from autocare.platform.auth import make_token
from fixtures import TEST_SETTINGS, build


class SddRegressionTests(unittest.TestCase):
    def setUp(self):
        self.svc, _, self.db = build()
        self.uv_id = "uv-corolla"
        self.svc.kg.add_node("brake_pads", "component", "Brake Pads", ["pads"])
        self.svc.kg.add_node("grinding_on_braking", "symptom", "Grinding Noise When Braking", ["grinding"])
        self.svc.kg.add_edge("brake_pads", "grinding_on_braking", "causes", 0.94)

    def test_verify_repair_with_vehicle_does_not_crash(self):
        res = self.svc.verify_repair(
            user_vehicle_id=self.uv_id,
            proposed_repair="Brake Pads",
            symptoms="grinding noise when braking",
        )
        self.assertIn(res["verdict"], ("supported", "partially_supported", "unsupported"))
        self.assertTrue(res["graph_path_found"])
        self.assertTrue(any("brake" in ev.lower() for ev in res["supporting_evidence"]))

    def test_generate_report_pdf_through_service(self):
        diag = self.svc.diagnose(self.uv_id, "grinding noise when braking")
        pdf_bytes = self.svc.generate_report_pdf(self.uv_id, "grinding noise when braking", diag)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))

    def test_knowledge_graph_find_all_causal_paths_reads_confidence(self):
        paths = self.svc.kg.find_all_causal_paths("grinding noise when braking")
        self.assertEqual(len(paths), 1)
        self.assertAlmostEqual(paths[0]["confidence"], 0.94, places=2)

    def test_api_graph_export_analytics_and_ownership(self):
        accounts = Accounts(self.db, TEST_SETTINGS)
        owner = accounts.register_owner("Test Owner", "sdd.owner@example.com", "password123")
        car = accounts.add_vehicle(owner["user_id"], "toyota-corolla-2018-xli", 82000)
        token = make_token(owner["user_id"], owner["role"])

        app.state.service = self.svc
        app.state.accounts = accounts
        client = TestClient(app, raise_server_exceptions=True)

        g_res = client.get("/api/v1/diagnose/graph/export", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(g_res.status_code, 200)
        g_body = g_res.json()
        self.assertGreaterEqual(g_body["stats"]["total_nodes"], 2)
        self.assertEqual(g_body["edges"][0]["relation"], "causes")
        self.assertAlmostEqual(g_body["edges"][0]["weight"], 0.94, places=2)

        a_res = client.get("/api/v1/analytics/model-reliability", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(a_res.status_code, 200)
        self.assertIn("triage_classifier", a_res.json()["metrics"])

        # Own vehicle succeeds
        h_ok = client.get(f"/api/v1/vehicle/{car['user_vehicle_id']}/health",
                          headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(h_ok.status_code, 200)

        # Unowned vehicle rejected with 403
        h_deny = client.get("/api/v1/vehicle/uv-corolla/health",
                            headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(h_deny.status_code, 403)


if __name__ == "__main__":
    unittest.main()
