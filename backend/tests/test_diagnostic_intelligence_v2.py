import io
import json
from PIL import Image, ImageDraw

from autocare.stage_02_loaders.damage import audit_image_quality, combine_damage_reads
from autocare.platform.price_estimator import PriceEstimator
from autocare.platform.mileage_verifier import MileageVerificationService
from autocare.stage_04_embeddings_vectors.db import Database


def _make_test_png(w: int, h: int, pattern: bool = True) -> bytes:
    img = Image.new("RGB", (w, h), (120, 130, 140))
    if pattern:
        draw = ImageDraw.Draw(img)
        for x in range(0, w, 20):
            draw.line([(x, 0), (x, h)], fill=(230, 230, 230), width=2)
        for y in range(0, h, 20):
            draw.line([(0, y), (w, y)], fill=(40, 40, 40), width=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_damage_image_quality_does_not_reject_usable_photos():
    clear_bytes = _make_test_png(640, 480, pattern=True)
    qa_clear = audit_image_quality(clear_bytes, "image/png")
    assert qa_clear["usable"] is True
    assert qa_clear["width"] == 640

    tiny_bytes = _make_test_png(80, 80, pattern=False)
    qa_tiny = audit_image_quality(tiny_bytes, "image/png")
    assert qa_tiny["usable"] is False
    assert "resolution_too_low" in qa_tiny["issues"]


def test_combine_damage_reads_partial_clarity_graceful():
    a = json.dumps({
        "is_vehicle_exterior": True,
        "visible_damage": True,
        "image_clear": True,
        "severity": "moderate",
        "location": "front_bumper",
        "side": "left",
    })
    b = json.dumps({
        "car_visible": True,
        "damage_visible": True,
        "can_judge": False,
        "part": "front_bumper",
        "grade": "moderate",
    })
    res = combine_damage_reads(a, b)
    assert res.confidence == 0.68
    assert res.location == "front_bumper"
    assert any("partial clarity warning" in n for n in res.notes)


def test_three_tier_fair_pricing_and_quote_verification():
    est = PriceEstimator()
    tiers_res = est.estimate_fair_price_tiers("brake pad", vehicle_model="Toyota Corolla", city="Lahore", include_paint=True)
    assert tiers_res["status"] == "estimated"
    t = tiers_res["tiers"]
    assert t["low_reasonable_pkr"] <= t["fair_market_pkr"] <= t["upper_reasonable_pkr"]
    bd = tiers_res["breakdown_fair_pkr"]
    assert bd["parts"] + bd["labour"] + bd["paint"] + bd["materials_and_lathe"] + bd["other_charges"] == bd["total"]

    fair_quote = est.verify_workshop_quote(t["fair_market_pkr"], "brake pad", "Toyota Corolla", "Lahore", include_paint=True)
    assert fair_quote["verdict"] == "reasonable"

    high_quote = est.verify_workshop_quote(t["upper_reasonable_pkr"] + 9000, "brake pad", "Toyota Corolla", "Lahore", include_paint=True)
    assert high_quote["verdict"] == "elevated"
    assert "clarify" in high_quote["explanation"].lower()


def test_mileage_verification_and_rollback_detection():
    db = Database("sqlite:///:memory:")
    svc = MileageVerificationService(db)

    r1 = svc.submit_mileage("uv_1", 65000, submission_source="authorized_service", submitted_by="mech_1", ocr_extracted_km=65000)
    r2 = svc.submit_mileage("uv_1", 68500, submission_source="manual_owner", submitted_by="owner_1")
    r3 = svc.submit_mileage("uv_1", 72000, submission_source="workshop_inspection", submitted_by="mech_1")
    r4 = svc.submit_mileage("uv_1", 60000, submission_source="manual_owner", submitted_by="owner_1", explanation="Cluster swap")

    assert r1["verification_status"] == "VERIFIED"
    assert r2["verification_status"] == "UNVERIFIED"
    assert r3["verification_status"] == "VERIFIED"
    assert r4["verification_status"] == "SUSPICIOUS"
    assert "12,000 km lower" in r4["discrepancy_note"]

    history = svc.get_history("uv_1")
    assert len(history) == 4
    assert [h["mileage_km"] for h in history] == [65000, 68500, 72000, 60000]
