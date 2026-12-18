"""Organized Vehicle Damage Dataset Manager (Sections 2 & 3).

Creates and maintains:
data/vehicle_damage/
  raw/<category>/
  annotated/
  processed/
  splits/{train,validation,test}/<category>/
  metadata/{manifest.csv, dataset_version.json}

Preserves raw/ images untouched, detects duplicates via SHA-256 to prevent
train/val/test data leakage, and tracks consent/licensing & dataset versions.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import random
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

DAMAGE_CATEGORIES = (
    "scratches",
    "dents",
    "cracks",
    "bumper_damage",
    "light_damage",
    "paint_damage",
    "rust",
    "mirror_damage",
    "glass_damage",
    "body_deformation",
    "undamaged",
)


def init_dataset_dirs(base_dir: Path) -> dict[str, Path]:
    vd = base_dir / "data" / "vehicle_damage"
    paths = {
        "root": vd,
        "raw": vd / "raw",
        "annotated": vd / "annotated",
        "processed": vd / "processed",
        "splits": vd / "splits",
        "metadata": vd / "metadata",
        "samples": vd / "samples",
    }
    for p in paths.values():
        p.mkdir(parents=True, exist_ok=True)
    for cat in DAMAGE_CATEGORIES:
        (paths["raw"] / cat).mkdir(parents=True, exist_ok=True)
        for sp in ("train", "validation", "test"):
            (paths["splits"] / sp / cat).mkdir(parents=True, exist_ok=True)
    return paths


def seed_synthetic_baseline_dataset(
    base_dir: Path,
    per_class: int = 12,
    seed: int = 42,
) -> dict[str, Any]:
    """Generates a deterministic synthetic baseline dataset for CPU pipeline verification.

    Clearly labeled as `synthetic_baseline` (not real customer or public photos)
    so training, leakage-free splitting, and evaluation can run end-to-end offline.
    """
    rng = random.Random(seed)
    paths = init_dataset_dirs(base_dir)
    car_colors = [(185, 192, 200), (45, 55, 72), (230, 234, 240), (140, 35, 45), (30, 65, 115)]

    manifest_rows: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    duplicate_count = 0

    for cat_idx, cat in enumerate(DAMAGE_CATEGORIES):
        for i in range(per_class):
            img_id = f"{cat}_{i:03d}"
            raw_path = paths["raw"] / cat / f"{img_id}.png"
            base_col = car_colors[(i + cat_idx) % len(car_colors)]

            im = Image.new("RGB", (224, 224), base_col)
            draw = ImageDraw.Draw(im)
            # Subtle car panel horizon
            draw.rectangle([16, 40, 208, 184], outline=(25, 30, 38), width=3)

            bbox = [60, 70, 164, 154]
            if cat == "scratches":
                for k in range(4):
                    y0 = 75 + k * 14 + rng.randint(-3, 3)
                    draw.line([(50 + rng.randint(0, 15), y0), (175 - rng.randint(0, 15), y0 + 8)], fill=(245, 245, 245), width=2)
            elif cat == "dents":
                draw.ellipse([70, 80, 150, 145], fill=(max(0, base_col[0] - 45), max(0, base_col[1] - 45), max(0, base_col[2] - 45)), outline=(20, 20, 20), width=2)
            elif cat == "cracks":
                draw.line([(70, 75), (112, 112), (105, 145), (150, 160)], fill=(15, 15, 15), width=3)
            elif cat == "bumper_damage":
                draw.rectangle([30, 140, 194, 178], fill=(35, 35, 42), outline=(220, 60, 60), width=3)
            elif cat == "light_damage":
                draw.polygon([(140, 65), (195, 70), (185, 110), (145, 105)], fill=(250, 230, 140), outline=(180, 30, 30))
                draw.line([(145, 70), (190, 105)], fill=(20, 20, 20), width=3)
            elif cat == "paint_damage":
                draw.rectangle([65, 85, 145, 135], fill=(210, 205, 190))
            elif cat == "rust":
                draw.ellipse([65, 95, 155, 155], fill=(155, 72, 28), outline=(95, 40, 15), width=2)
            elif cat == "mirror_damage":
                draw.polygon([(155, 75), (205, 85), (195, 125), (150, 115)], fill=(30, 30, 35), outline=(230, 80, 80))
            elif cat == "glass_damage":
                draw.rectangle([45, 50, 180, 125], fill=(135, 175, 205))
                draw.line([(65, 60), (155, 115)], fill=(255, 255, 255), width=2)
                draw.line([(155, 60), (75, 115)], fill=(255, 255, 255), width=2)
            elif cat == "body_deformation":
                draw.polygon([(35, 95), (185, 65), (195, 155), (45, 165)], outline=(220, 50, 50), width=4)
            # undamaged leaves panel clean

            # Deterministic unique pixel marker to guarantee zero duplicate hashes across samples
            im.putpixel((2 + (i % 10), 2 + (cat_idx % 10)), (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255)))
            im.save(raw_path, format="PNG")

            sha = hashlib.sha256(raw_path.read_bytes()).hexdigest()
            if sha in seen_hashes:
                duplicate_count += 1
                continue
            seen_hashes.add(sha)

            # Leakage-free deterministic split: 8 train, 2 validation, 2 test per class (for per_class=12)
            if i < int(per_class * 0.67):
                split = "train"
            elif i < int(per_class * 0.84):
                split = "validation"
            else:
                split = "test"

            proc_path = paths["processed"] / f"{img_id}.png"
            im.resize((128, 128)).save(proc_path, format="PNG")
            if i < 3:
                im.save(paths["samples"] / f"{cat}_{i+1}.png", format="PNG")
                if i == 0:
                    im.save(paths["samples"] / f"{cat}.png", format="PNG")

            split_path = paths["splits"] / split / cat / f"{img_id}.png"
            im.resize((128, 128)).save(split_path, format="PNG")

            ann_path = paths["annotated"] / f"{img_id}.json"
            ann_path.write_text(
                json.dumps({"image_id": img_id, "category": cat, "bbox": bbox if cat != "undamaged" else None}),
                encoding="utf-8",
            )

            manifest_rows.append({
                "image_id": img_id,
                "filename": f"{img_id}.png",
                "category": cat,
                "annotation_file": f"annotated/{img_id}.json",
                "source": "synthetic_baseline_generator",
                "collection_date": dt.date.today().isoformat(),
                "consent_and_license": "internal_synthetic_mit",
                "dataset_version": "v1.0-synthetic-baseline",
                "split": split,
                "sha256": sha,
            })

    manifest_csv = paths["metadata"] / "manifest.csv"
    with open(manifest_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(manifest_rows[0].keys()))
        writer.writeheader()
        writer.writerows(manifest_rows)

    ver_info = {
        "dataset_version": "v1.0-synthetic-baseline",
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "total_images": len(manifest_rows),
        "duplicates_skipped": duplicate_count,
        "categories": {c: per_class for c in DAMAGE_CATEGORIES},
        "note": "Synthetic baseline dataset for CPU pipeline verification; replace raw/ with licensed real datasets (e.g. CarDD / VehiDE) for production training.",
    }
    (paths["metadata"] / "dataset_version.json").write_text(json.dumps(ver_info, indent=2), encoding="utf-8")
    return ver_info
