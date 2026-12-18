"""Tests for custom CNN damage training pipeline, dataset split integrity, consent governance, and edge-case image inference."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from autocare.stage_02_loaders.damage import LocalCNNDamageAssessor, audit_image_quality
from autocare.stage_02_loaders.image_consent import ImageConsentManager
from autocare.vision_training.dataset_manager import (
    DAMAGE_CATEGORIES,
    init_dataset_dirs,
    seed_synthetic_baseline_dataset,
)


def _img_bytes(im: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    im.save(buf, format=fmt)
    return buf.getvalue()


def test_dataset_structure_and_zero_split_leakage(tmp_path: Path):
    dirs = init_dataset_dirs(tmp_path)
    for key in ("raw", "annotated", "processed", "splits", "metadata"):
        assert dirs[key].exists()
    for sp in ("train", "validation", "test"):
        assert (dirs["splits"] / sp).exists()

    summary = seed_synthetic_baseline_dataset(tmp_path, per_class=8, seed=7)
    assert summary["total_images"] == len(DAMAGE_CATEGORIES) * 8

    manifest_path = dirs["metadata"] / "manifest.csv"
    assert manifest_path.exists()
    split_hashes: dict[str, set[str]] = {"train": set(), "validation": set(), "test": set()}
    with manifest_path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            split_hashes[row["split"]].add(row["sha256"])

    assert split_hashes["train"].isdisjoint(split_hashes["validation"])
    assert split_hashes["train"].isdisjoint(split_hashes["test"])
    assert split_hashes["validation"].isdisjoint(split_hashes["test"])

    version_meta = json.loads((dirs["metadata"] / "dataset_version.json").read_text(encoding="utf-8"))
    assert version_meta["dataset_version"] == "v1.0-synthetic-baseline"


def test_image_consent_manager_separation_and_revocation():
    db = sqlite3.connect(":memory:")
    mgr = ImageConsentManager(db)

    diag = mgr.record_upload(
        user_id="owner-1",
        image_bytes=b"fake-photo-bytes-1",
        vehicle_id="uv-1",
        consent_for_training=False,
    )
    assert diag["purpose"] == "diagnostic_only"
    assert not diag["consent_granted"]

    consented = mgr.record_upload(
        user_id="owner-1",
        image_bytes=b"fake-photo-bytes-2",
        vehicle_id="uv-1",
        consent_for_training=True,
        pii_redacted=True,
        retention_days=60,
    )
    assert consented["purpose"] == "training_consented"
    assert bool(consented["consent_granted"]) is True

    # Non-owner cannot revoke
    assert mgr.revoke_and_delete(consented["consent_id"], "other-user") is False
    # Owner can revoke and delete
    assert mgr.revoke_and_delete(consented["consent_id"], "owner-1") is True


def test_local_cnn_inference_and_edge_cases():
    weights = LocalCNNDamageAssessor.default_weights_path()
    assert weights.exists(), "Expected trained weights at models/damage_cnn_v1.pt"
    assessor = LocalCNNDamageAssessor(weights_path=weights)

    # 1. Clear structured image
    clear_im = Image.new("RGB", (224, 224), (110, 120, 130))
    draw = ImageDraw.Draw(clear_im)
    draw.line([(20, 30), (200, 190)], fill=(230, 40, 40), width=6)
    draw.rectangle([50, 70, 170, 150], outline=(240, 240, 240), width=3)
    res_clear = assessor.assess(_img_bytes(clear_im), "image/png")
    assert res_clear.method == "local_cnn_v1"
    assert res_clear.status in ("assessed", "no_damage", "inconclusive")
    assert any("Local CNN" in n for n in res_clear.notes)

    # 2. Blurry / low-contrast image -> must reject as inconclusive
    blurry_im = Image.new("RGB", (224, 224), (120, 122, 124)).filter(ImageFilter.GaussianBlur(radius=8))
    qa_blur = audit_image_quality(_img_bytes(blurry_im), "image/png")
    assert qa_blur["usable"] is False
    res_blur = assessor.assess(_img_bytes(blurry_im), "image/png")
    assert res_blur.status == "inconclusive"

    # 3. Low-light extreme exposure image -> must reject as inconclusive
    dark_im = Image.new("RGB", (224, 224), (5, 5, 6))
    qa_dark = audit_image_quality(_img_bytes(dark_im), "image/png")
    assert qa_dark["usable"] is False
    res_dark = assessor.assess(_img_bytes(dark_im), "image/png")
    assert res_dark.status == "inconclusive"

    # 4. Too-small resolution -> must reject as inconclusive
    tiny_im = Image.new("RGB", (80, 80), (130, 130, 130))
    res_tiny = assessor.assess(_img_bytes(tiny_im), "image/png")
    assert res_tiny.status == "inconclusive"
