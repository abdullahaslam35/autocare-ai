"""Populate all 9 structured RAG source folders under `backend/data/rag_sources/`:

1. blogs_and_web/
2. facebook/
3. manuals/
4. nhtsa_recalls/
5. obd2_codes/
6. pakwheels/
7. screenshot_ocr/
8. stackexchange_qa/
9. youtube/
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any


FACEBOOK_PAKISTAN_QA = [
    {
        "chunk_id": "fb-pk-0001",
        "document_id": "fb-pk-owners-01",
        "document_name": "Pakistan Car Owners Community Q&A",
        "document_type": "facebook",
        "section": "Toyota Corolla 1.6 Engine Overheating in Traffic",
        "page_number": 1,
        "text": "Toyota Corolla: Owners in Lahore and Karachi report engine temperature rising in bumper-to-bumper traffic with AC on. Common verified causes include a weak radiator fan motor, clogged radiator fins, or a stuck thermostat valve. Check coolant level in the reservoir when cold and verify both cooling fans spin at high speed when AC is switched on.",
    },
    {
        "chunk_id": "fb-pk-0002",
        "document_id": "fb-pk-owners-01",
        "document_name": "Pakistan Car Owners Community Q&A",
        "document_type": "facebook",
        "section": "Honda Civic X / Reborn Steering Vibration at 80-100 km/h",
        "page_number": 2,
        "text": "Honda Civic: Vibration felt in the steering wheel above 80 km/h is most commonly caused by unbalanced front wheels, bent alloy rims from potholes, or worn inner/outer tie-rod ends. Get wheel balancing and alignment checked before replacing steering rack components.",
    },
    {
        "chunk_id": "fb-pk-0003",
        "document_id": "fb-pk-owners-01",
        "document_name": "Pakistan Car Owners Community Q&A",
        "document_type": "facebook",
        "section": "Suzuki Alto AGS / Cultus Gear Shifting Jerk",
        "page_number": 3,
        "text": "Suzuki Alto: Jerky gear shifts in AGS (Auto Gear Shift) or manual Cultus are often linked to low transmission oil, worn clutch actuator calibration, or dirty throttle body. Scanning for transmission fault codes and performing an AGS clutch point relearn resolves most mild jerks.",
    },
    {
        "chunk_id": "fb-pk-0004",
        "document_id": "fb-pk-owners-01",
        "document_name": "Pakistan Car Owners Community Q&A",
        "document_type": "facebook",
        "section": "Knocking Sound Uphill (Roman Urdu / Mixed)",
        "page_number": 4,
        "text": "Generic Multi-Model: Gaari charhai par ya accelerate karte waqt knocking (tappet / pinging) ki awaz de rahi ho to is ki bari wajah low-octane ya milawat wala petrol, carbon buildup, ya weak spark plugs aur ignition timing hoti hai. Pehle fuel quality check karein aur OBD-II scanner se misfire ya knock sensor code check karwayein.",
    },
]


def populate_all_rag_sources(backend_dir: Path | None = None) -> dict[str, Any]:
    backend_dir = backend_dir or Path(__file__).resolve().parents[2]
    data_dir = backend_dir / "data"
    silver_dir = data_dir / "lakehouse" / "silver"
    rag_root = data_dir / "rag_sources"

    folders = (
        "blogs_and_web",
        "facebook",
        "manuals",
        "nhtsa_recalls",
        "obd2_codes",
        "pakwheels",
        "screenshot_ocr",
        "stackexchange_qa",
        "youtube",
    )
    for name in folders:
        (rag_root / name).mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {}

    # 1. Copy silver JSONL datasets into their corresponding folders
    silver_map = {
        "blogs_and_web/web_research.jsonl": silver_dir / "document_type=web_research" / "records.jsonl",
        "nhtsa_recalls/nhtsa_recalls.jsonl": silver_dir / "document_type=nhtsa_recall" / "records.jsonl",
        "obd2_codes/dtc_reference.jsonl": silver_dir / "document_type=dtc_reference" / "records.jsonl",
        "screenshot_ocr/screenshot_ocr.jsonl": silver_dir / "document_type=screenshot_ocr" / "records.jsonl",
        "stackexchange_qa/stackexchange_qa.jsonl": silver_dir / "document_type=stackexchange_qa" / "records.jsonl",
        "youtube/youtube_community.jsonl": silver_dir / "document_type=youtube_community" / "records.jsonl",
        "youtube/youtube_transcripts.jsonl": silver_dir / "document_type=youtube_transcript" / "records.jsonl",
    }
    for rel_dst, src in silver_map.items():
        dst = rag_root / rel_dst
        if src.exists():
            shutil.copy2(src, dst)
            lines = [ln for ln in dst.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
            counts[rel_dst] = len(lines)

    # 2. Facebook Pakistani owner Q&A
    fb_path = rag_root / "facebook" / "pakistan_owner_qa.jsonl"
    fb_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in FACEBOOK_PAKISTAN_QA) + "\n", encoding="utf-8")
    counts["facebook/pakistan_owner_qa.jsonl"] = len(FACEBOOK_PAKISTAN_QA)

    # 3. PakWheels parts & maintenance guides
    parts_json = data_dir / "pakistan_automotive_parts_catalog.json"
    pw_records: list[dict[str, Any]] = []
    if parts_json.exists():
        catalog = json.loads(parts_json.read_text(encoding="utf-8"))
        for idx, item in enumerate(catalog, start=1):
            pw_records.append(
                {
                    "chunk_id": f"pw-part-{idx:04d}",
                    "document_id": "pw-parts-catalog-pk",
                    "document_name": "PakWheels & Pakistan Parts Market Reference",
                    "document_type": "pakwheels",
                    "section": f"{item.get('vehicle_model', '')} - {item.get('part_name', '')}",
                    "page_number": idx,
                    "text": (
                        f"{item.get('vehicle_model', '')} ({item.get('vehicle_generation', '')}): "
                        f"{item.get('part_name', '')} (OEM {item.get('part_number_oem', '')}). "
                        f"Common symptoms: {item.get('common_symptoms', '')}. "
                        f"OEM PKR {item.get('oem_price_min_pkr', '')}-{item.get('oem_price_max_pkr', '')}, "
                        f"Aftermarket PKR {item.get('aftermarket_price_min_pkr', '')}-{item.get('aftermarket_price_max_pkr', '')}. "
                        f"Warning: {item.get('counterfeit_warning', '')}"
                    ),
                }
            )
    pw_path = rag_root / "pakwheels" / "pakwheels_parts_and_guides.jsonl"
    pw_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in pw_records) + "\n", encoding="utf-8")
    counts["pakwheels/pakwheels_parts_and_guides.jsonl"] = len(pw_records)

    # 4. Manuals index reference
    manuals_idx = data_dir / "manuals" / "manuals_index.json"
    if manuals_idx.exists():
        shutil.copy2(manuals_idx, rag_root / "manuals" / "manuals_index.json")
        counts["manuals/manuals_index.json"] = len(json.loads(manuals_idx.read_text(encoding="utf-8")))

    return {"rag_sources_dir": str(rag_root), "files": counts}


if __name__ == "__main__":
    print(json.dumps(populate_all_rag_sources(), indent=2))
