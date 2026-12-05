"""Harvests YouTube transcripts, offline CPU screenshot OCR, and open web automotive research.

Usage (from backend/):
    python -m data_engine.harvest_multimodal
    python -m data_engine.harvest_multimodal --youtube-api-fetch 6 --transcript-fetch 120
"""
from __future__ import annotations

import argparse
import json
from typing import Any, Dict, List

from .cleaning import CleaningPipeline
from .media import ScreenshotOcrProcessor
from .ml import AIAgentDatasetExporter, GroupedMLSplitter
from .reports import LocalFolderBundleExporter
from .sources import (
    NHTSAComplaintsCollector,
    OpenWebAutomotiveCollector,
    YouTubeCollector,
    YouTubeTranscriptHarvester,
)
from .storage import StorageManager

EXTRA_PAKISTAN_YT_QUERIES = [
    "Suzuki Swift 2022 2023 CVT problem review Pakistan",
    "Honda Civic 2018 2020 steering rack ABS VSA problem Pakistan",
    "Toyota Corolla Altis Grande 1.8 P0301 misfire ignition coil Urdu",
    "OBD2 scanner fault code P0420 P0171 P0300 Hindi Urdu repair",
    "Honda City 2017 2022 suspension noise brake pads service Pakistan",
    "Suzuki Alto AGS gear shifting problem calibration Urdu",
]


def run_multimodal_harvest(
    youtube_api_queries: int = 4,
    transcript_fetch: int = 80,
    run_wikipedia: bool = True,
    run_nhtsa_suzuki: bool = True,
    run_screenshot_ocr: bool = True,
    rebuild_bundle: bool = True,
) -> Dict[str, Any]:
    storage = StorageManager()
    cleaner = CleaningPipeline()
    summary: Dict[str, Any] = {
        "youtube_metadata_new": 0,
        "youtube_transcripts_new": 0,
        "screenshot_ocr_new": 0,
        "wikipedia_guides_new": 0,
        "nhtsa_suzuki_honda_new": 0,
        "splits": {},
    }

    # 1. Fresh Pakistani Automotive YouTube Metadata + Comments (if YOUTUBE_API_KEY configured)
    yt = YouTubeCollector()
    if yt.is_configured() and youtube_api_queries > 0:
        fresh_raw: List[Dict[str, Any]] = []
        for q in EXTRA_PAKISTAN_YT_QUERIES[:youtube_api_queries]:
            try:
                items = yt.fetch_video_metadata(q, max_results=8, include_comments=True, max_comments_per_video=8)
                if items:
                    yt.save_raw_batch(f"v2_{q}", items)
                    fresh_raw.extend(items)
            except Exception:
                continue
        if fresh_raw:
            yt_recs = yt.to_automotive_records(fresh_raw)
            cleaner.process_batch(yt_recs)
            storage.insert_records(yt_recs)
            summary["youtube_metadata_new"] = len(yt_recs)

    # 2. Public YouTube Captions / Spoken Transcripts
    if transcript_fetch > 0:
        harvester = YouTubeTranscriptHarvester()
        known = harvester.load_known_videos(limit=max(transcript_fetch * 2, 160))
        tr_recs = harvester.harvest_from_items(known, max_fetch=transcript_fetch)
        if tr_recs:
            cleaner.process_batch(tr_recs)
            storage.insert_records(tr_recs)
            summary["youtube_transcripts_new"] = len(tr_recs)

    # 3. Offline CPU RapidOCR over Video & Dashboard Screenshots
    if run_screenshot_ocr:
        ocr_proc = ScreenshotOcrProcessor()
        ocr_recs = ocr_proc.process_directories()
        if ocr_recs:
            cleaner.process_batch(ocr_recs)
            storage.insert_records(ocr_recs)
            summary["screenshot_ocr_new"] = len(ocr_recs)

    # 4. Open Web Technical Engineering Knowledge (Wikimedia REST API CC-BY-SA)
    if run_wikipedia:
        web = OpenWebAutomotiveCollector()
        wiki_recs = web.fetch_wikipedia_technical_guides()
        if wiki_recs:
            cleaner.process_batch(wiki_recs)
            storage.insert_records(wiki_recs)
            summary["wikipedia_guides_new"] = len(wiki_recs)

    # 5. Additional NHTSA Complaints/Recalls for Suzuki Swift / Toyota Yaris / Corolla recent years
    if run_nhtsa_suzuki:
        nhtsa = NHTSAComplaintsCollector()
        try:
            payload = nhtsa.fetch_vehicle_data(
                vehicles=[
                    ("toyota", "corolla"),
                    ("toyota", "yaris"),
                    ("honda", "civic"),
                    ("suzuki", "swift"),
                ],
                years=[2020, 2021, 2022, 2023, 2024, 2025],
            )
            if payload.get("recalls") or payload.get("complaints"):
                nh_recs = nhtsa.to_automotive_records(payload)
                cleaner.process_batch(nh_recs)
                storage.insert_records(nh_recs)
                summary["nhtsa_suzuki_honda_new"] = len(nh_recs)
        except Exception:
            pass

    # 6. Rebuild leak-free ML splits & AI_Auto_Pakistan_Dataset bundle
    if rebuild_bundle:
        splitter = GroupedMLSplitter(train_ratio=0.70, val_ratio=0.15, test_ratio=0.15)
        res = splitter.split_and_export_from_storage(storage)
        summary["splits"] = res
        AIAgentDatasetExporter(storage=storage).export_jsonl(include_pending=True)
        LocalFolderBundleExporter().export_bundle()

    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Harvest YouTube transcripts, screenshot OCR, and open web automotive data")
    ap.add_argument("--youtube-api-fetch", type=int, default=4)
    ap.add_argument("--transcript-fetch", type=int, default=80)
    ap.add_argument("--skip-wiki", action="store_true")
    ap.add_argument("--skip-nhtsa", action="store_true")
    ap.add_argument("--skip-ocr", action="store_true")
    args = ap.parse_args()

    out = run_multimodal_harvest(
        youtube_api_queries=args.youtube_api_fetch,
        transcript_fetch=args.transcript_fetch,
        run_wikipedia=not args.skip_wiki,
        run_nhtsa_suzuki=not args.skip_nhtsa,
        run_screenshot_ocr=not args.skip_ocr,
    )
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
