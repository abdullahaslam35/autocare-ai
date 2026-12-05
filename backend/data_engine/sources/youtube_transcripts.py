"""YouTube Captions & Transcript Harvester for AutoCare AI.

Fetches public auto-generated or creator-uploaded captions from YouTube videos
(via youtube-transcript-api without downloading copyrighted streams), extracts
multilingual automotive symptoms, fault codes, repairs, and PKR cost mentions,
and stores clean RAG-ready AutomotiveRecords.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..cleaning.normalizer import detect_language
from ..config import get_config
from ..logger import AuditAction, get_audit_logger
from ..media.transcription import TranscriptClaimExtractor
from ..schema import (
    AutomotiveRecord,
    CostInfo,
    ImageVideoInfo,
    ProblemInfo,
    RepairInfo,
    SourceQualityInfo,
    VehicleInfo,
)
from ..taxonomy import DiagnosisStage, get_taxonomy_manager, normalize_make_model
from .submissions import scrub_pii

DTC_RE = re.compile(r"\b([PBCU][0-9A-F]{4})\b", re.I)


def fetch_youtube_captions(video_id: str, languages: tuple[str, ...] = ("en", "ur", "hi", "en-US", "en-GB")) -> List[Dict[str, Any]]:
    """Fetches transcript segments cleanly across youtube-transcript-api v0.x and v1.x."""
    from youtube_transcript_api import YouTubeTranscriptApi

    # v1.x instance API vs legacy static get_transcript
    if hasattr(YouTubeTranscriptApi, "get_transcript"):
        try:
            segs = YouTubeTranscriptApi.get_transcript(video_id, languages=list(languages))
            return [
                {"text": s.get("text", ""), "start": float(s.get("start", 0.0)), "duration": float(s.get("duration", 0.0))}
                for s in segs
            ]
        except Exception:
            pass

    api = YouTubeTranscriptApi()
    if hasattr(api, "fetch"):
        fetched = api.fetch(video_id, languages=list(languages))
        out = []
        for s in fetched:
            txt = getattr(s, "text", None) if not isinstance(s, dict) else s.get("text", "")
            start = getattr(s, "start", 0.0) if not isinstance(s, dict) else s.get("start", 0.0)
            dur = getattr(s, "duration", 0.0) if not isinstance(s, dict) else s.get("duration", 0.0)
            if txt:
                out.append({"text": str(txt), "start": float(start), "duration": float(dur)})
        return out
    return []


class YouTubeTranscriptHarvester:
    """Harvests public caption transcripts for harvested or searched YouTube videos."""

    def __init__(self) -> None:
        self.config = get_config()
        self.cache_dir = self.config.raw_dir / "youtube_transcripts"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.extractor = TranscriptClaimExtractor()
        self.taxonomy = get_taxonomy_manager()
        self.logger = get_audit_logger()

    def load_known_videos(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Reads harvested metadata items from data/raw/youtube/*.json."""
        yt_dir = self.config.raw_dir / "youtube"
        seen: Dict[str, Dict[str, Any]] = {}
        if not yt_dir.exists():
            return []
        for batch in sorted(yt_dir.glob("*.json"), reverse=True):
            try:
                data = json.loads(batch.read_text(encoding="utf-8", errors="ignore"))
                for item in data.get("items", []):
                    vid = item.get("video_id")
                    if vid and vid not in seen:
                        seen[vid] = item
            except Exception:
                continue
        items = list(seen.values())
        # Prioritize videos explicitly flagged with captions or popular automotive titles
        items.sort(key=lambda x: (1 if x.get("has_captions") else 0, int(x.get("view_count") or 0)), reverse=True)
        return items[:limit] if limit else items

    def harvest_from_items(
        self,
        items: List[Dict[str, Any]],
        max_fetch: int = 40,
    ) -> List[AutomotiveRecord]:
        records: List[AutomotiveRecord] = []
        fetched_count = 0

        for item in items:
            vid_id = (item.get("video_id") or "").strip()
            if not vid_id:
                continue
            cache_file = self.cache_dir / f"{vid_id}.json"

            segments: List[Dict[str, Any]] = []
            if cache_file.exists():
                try:
                    cached = json.loads(cache_file.read_text(encoding="utf-8"))
                    segments = cached.get("segments", [])
                except Exception:
                    segments = []
            elif fetched_count < max_fetch:
                fetched_count += 1
                try:
                    segments = fetch_youtube_captions(vid_id)
                    cache_file.write_text(
                        json.dumps({"video_id": vid_id, "segments": segments}, ensure_ascii=False),
                        encoding="utf-8",
                    )
                except Exception:
                    cache_file.write_text(
                        json.dumps({"video_id": vid_id, "segments": []}, ensure_ascii=False),
                        encoding="utf-8",
                    )
                    segments = []

            if not segments:
                continue

            raw_transcript = " ".join(s.get("text", "") for s in segments)
            raw_transcript = scrub_pii(re.sub(r"\s+", " ", raw_transcript).strip())
            if len(raw_transcript) < 60:
                continue

            title = scrub_pii((item.get("video_title") or f"YouTube Diagnostic {vid_id}").strip())
            claims = self.extractor.process_transcript(f"{title}. {raw_transcript[:4000]}")
            make = item.get("vehicle_make") if item.get("vehicle_make") not in (None, "Unknown") else claims.vehicle_make
            model = item.get("vehicle_model") if item.get("vehicle_model") not in (None, "Unknown") else claims.vehicle_model
            if not make or not model:
                mk2, mo2 = normalize_make_model(None, f"{title} {raw_transcript[:600]}")
                make = make or mk2 or "Generic"
                model = model or mo2 or "Multi-Model"

            dtcs = list(dict.fromkeys(c.upper() for c in DTC_RE.findall(f"{title} {raw_transcript}")))
            lang = claims.detected_language
            if lang not in {"en", "ur", "roman_ur", "punjabi"}:
                lang = detect_language(raw_transcript)
                if lang not in {"en", "ur", "roman_ur", "punjabi"}:
                    lang = "en"

            sol_comments = item.get("extracted_solution_comments") or []
            remedy_text = raw_transcript[:1600]
            if sol_comments:
                remedy_text += " | Top Comment Fix: " + scrub_pii(str(sol_comments[0]))

            rec = AutomotiveRecord(
                record_id=f"yt_tr_{vid_id}",
                vehicle=VehicleInfo(make=make, model=model),
                problem=ProblemInfo(
                    problem_title=title[:160],
                    problem_description=raw_transcript[:2800],
                    symptoms=(claims.symptoms_mentioned + dtcs)[:8],
                    fault_category=item.get("suspected_fault_category") or claims.matched_fault_category or "FC-01",
                    suspected_causes=claims.suspected_causes[:3],
                    diagnosis_stage=DiagnosisStage.OWNER_REPORTED_PROBLEM.value,
                ),
                media=ImageVideoInfo(
                    image_reference=item.get("thumbnail_url"),
                    video_reference=vid_id,
                    media_type="video_transcript",
                    image_description=f"YouTube Transcript ({len(segments)} caption segments)",
                    annotation_status="model_annotated",
                ),
                repair=RepairInfo(
                    recommended_solution=remedy_text[:1800],
                    verification_status="unverified",
                ),
                cost=CostInfo(
                    estimated_cost_pkr=claims.cost_mentions_pkr[0],
                    price_source="youtube_transcript_mention",
                )
                if claims.cost_mentions_pkr
                else None,
                source=SourceQualityInfo(
                    source_platform="youtube_transcript",
                    source_url=item.get("video_url") or f"https://www.youtube.com/watch?v={vid_id}",
                    source_id=vid_id,
                    source_author_or_channel=item.get("channel_name") or "YouTube Automotive Creator",
                    publication_date=item.get("publication_date"),
                    collection_date=dt.datetime.now(dt.timezone.utc).isoformat(),
                    language=lang,
                    evidence_reference=f"transcript_segments={len(segments)}",
                    rights_basis="creative_common_api_metadata" if item.get("license") == "creativeCommon" else "official_api_metadata",
                    permission_status="public_metadata",
                    confidence_score=0.72,
                    human_review_status="ml_ready",
                ),
            )
            records.append(rec)

        self.logger.log(
            AuditAction.COLLECTION_COMPLETED,
            source_id="youtube_transcripts",
            status="SUCCESS",
            details={"transcript_records_built": len(records)},
        )
        return records
