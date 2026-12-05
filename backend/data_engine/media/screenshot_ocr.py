"""Offline CPU Screenshot OCR & Diagnostic Signal Extractor (RapidOCR ONNX).

Processes automotive diagnostic screenshots, OBD-II scanner photos, and extracted
video keyframes locally on CPU using RapidOCR (PP-OCR ONNX models) with zero
external binary dependencies.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from ..cleaning.normalizer import detect_language, normalize_automotive_text
from ..config import get_config
from ..logger import AuditAction, get_audit_logger
from ..schema import (
    AutomotiveRecord,
    CostInfo,
    ImageVideoInfo,
    ProblemInfo,
    SourceQualityInfo,
    VehicleInfo,
)
from ..taxonomy import DiagnosisStage, get_taxonomy_manager, normalize_make_model
from .transcription import COST_MENTION_REGEX
from ..sources.submissions import scrub_pii

DTC_RE = re.compile(r"\b([PBCUpbcu][0-9A-Fa-f]{4})\b")
WARNING_SIGNALS = {
    "check engine": "check_engine",
    "cel": "check_engine",
    "abs": "abs",
    "battery": "battery",
    "alternator": "battery",
    "oil pressure": "oil_pressure",
    "brake": "brake",
    "airbag": "airbag",
    "srs": "airbag",
    "overheat": "overheating",
    "temp": "overheating",
}

_OCR_ENGINE = None


def get_rapidocr_engine():
    """Returns a cached CPU RapidOCR ONNX instance."""
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR

        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


@dataclass
class OcrExtractionResult:
    full_text: str
    lines: List[Dict[str, Any]] = field(default_factory=list)
    mean_confidence: float = 0.0
    detected_dtcs: List[str] = field(default_factory=list)
    warning_lights: List[str] = field(default_factory=list)
    cost_mentions_pkr: List[float] = field(default_factory=list)


def ocr_image_bytes(image_bytes: bytes) -> OcrExtractionResult:
    """Runs RapidOCR ONNX on raw JPEG/PNG/WebP bytes in memory."""
    import numpy as np
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))).convert("RGB")
    if max(img.size) < 900:
        scale = 900 / max(img.size)
        img = img.resize((int(img.width * scale), int(img.height * scale)))

    arr = np.asarray(img)
    engine = get_rapidocr_engine()
    raw_res, _ = engine(arr)

    lines: List[Dict[str, Any]] = []
    texts: List[str] = []
    confs: List[float] = []
    if raw_res:
        for item in raw_res:
            if not item or len(item) < 3:
                continue
            box, txt, conf = item[0], str(item[1]).strip(), float(item[2])
            if not txt:
                continue
            clean_line = scrub_pii(txt)
            texts.append(clean_line)
            confs.append(max(0.0, min(1.0, conf)))
            lines.append({"text": clean_line, "confidence": round(conf, 4), "box": box})

    joined = " | ".join(texts)
    dtcs = list(dict.fromkeys(m.upper() for m in DTC_RE.findall(joined)))
    low = joined.lower()
    warnings = list(dict.fromkeys(v for k, v in WARNING_SIGNALS.items() if k in low))

    costs: List[float] = []
    for m in COST_MENTION_REGEX.finditer(joined):
        num_s = m.group(1) or m.group(2)
        if not num_s:
            continue
        try:
            val = float(num_s.replace(",", ""))
            if "hazaar" in m.group(0).lower() or m.group(0).lower().endswith("k"):
                val *= 1000
            if 100 <= val <= 2_000_000:
                costs.append(val)
        except ValueError:
            pass

    mean_conf = round(sum(confs) / len(confs), 4) if confs else 0.0
    return OcrExtractionResult(
        full_text=joined,
        lines=lines,
        mean_confidence=mean_conf,
        detected_dtcs=dtcs,
        warning_lights=warnings,
        cost_mentions_pkr=costs,
    )


class ScreenshotOcrProcessor:
    """Scans local diagnostic screenshot directories and creates RAG-ready records."""

    IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

    def __init__(self) -> None:
        self.config = get_config()
        self.taxonomy = get_taxonomy_manager()
        self.logger = get_audit_logger()

    def default_dirs(self) -> List[Path]:
        repo_root = self.config.backend_root.parent
        return [
            repo_root / "AI_Auto_Pakistan_Dataset" / "media_screenshots",
            repo_root / "Consented_Mechanic_Videos" / "media_screenshots",
            self.config.media_vault_dir / "images",
            self.config.raw_dir / "screenshots",
        ]

    def process_directories(
        self,
        dirs: Optional[Iterable[Path]] = None,
        rights_basis: str = "creative_common",
    ) -> List[AutomotiveRecord]:
        folders = list(dirs) if dirs is not None else self.default_dirs()
        seen_hashes: set[str] = set()
        records: List[AutomotiveRecord] = []
        raw_dump: List[Dict[str, Any]] = []

        for folder in folders:
            if not folder.exists():
                continue
            for img_path in sorted(folder.iterdir()):
                if not img_path.is_file() or img_path.suffix.lower() not in self.IMAGE_EXTS:
                    continue
                img_bytes = img_path.read_bytes()
                sha = hashlib.sha256(img_bytes).hexdigest()[:16]
                if sha in seen_hashes:
                    continue
                seen_hashes.add(sha)

                try:
                    res = ocr_image_bytes(img_bytes)
                except Exception:
                    continue

                if not res.full_text.strip() and not res.detected_dtcs:
                    continue

                cleaned = normalize_automotive_text(res.full_text)
                lang = detect_language(res.full_text)
                if lang not in {"en", "ur", "roman_ur", "punjabi"}:
                    lang = "en"
                make, model = normalize_make_model(None, res.full_text)
                matched = self.taxonomy.match_category_from_text(cleaned)

                code_prefix = f"[{', '.join(res.detected_dtcs)}] " if res.detected_dtcs else ""
                title = f"{code_prefix}Screenshot Diagnostic OCR ({img_path.stem})"
                desc = (
                    f"Extracted Screenshot OCR Text (confidence={res.mean_confidence:.2f}): "
                    f"{res.full_text}"
                )
                if res.detected_dtcs:
                    desc += f" | Detected DTCs: {', '.join(res.detected_dtcs)}"

                rec = AutomotiveRecord(
                    record_id=f"ocr_{sha}",
                    vehicle=VehicleInfo(
                        make=make or "Generic",
                        model=model or "Multi-Model",
                    ),
                    problem=ProblemInfo(
                        problem_title=title[:140],
                        problem_description=desc[:2400],
                        symptoms=res.detected_dtcs + res.warning_lights + [res.full_text[:180]],
                        fault_category=matched.category_id if matched else "FC-01",
                        suspected_causes=matched.typical_causes[:2] if matched else [],
                        severity="high" if res.warning_lights or res.detected_dtcs else "moderate",
                        diagnosis_stage=DiagnosisStage.OWNER_REPORTED_PROBLEM.value,
                    ),
                    media=ImageVideoInfo(
                        image_reference=str(img_path.name),
                        media_type="image",
                        dashboard_warning_light=res.warning_lights[0] if res.warning_lights else None,
                        image_description=f"RapidOCR ONNX extraction ({len(res.lines)} lines, mean_conf={res.mean_confidence:.2f})",
                        annotation_status="model_annotated",
                    ),
                    cost=CostInfo(
                        estimated_cost_pkr=res.cost_mentions_pkr[0],
                        price_source="screenshot_ocr_mention",
                    )
                    if res.cost_mentions_pkr
                    else None,
                    source=SourceQualityInfo(
                        source_platform="screenshot_ocr",
                        source_url=f"local://screenshots/{img_path.name}",
                        source_id=f"ocr_{sha}",
                        source_author_or_channel=folder.name,
                        collection_date=dt.datetime.now(dt.timezone.utc).isoformat(),
                        language=lang,
                        evidence_reference=f"rapidocr_mean_conf={res.mean_confidence}",
                        rights_basis=rights_basis,
                        permission_status="permitted",
                        confidence_score=max(0.5, min(0.95, res.mean_confidence)),
                        human_review_status="ml_ready",
                    ),
                )
                records.append(rec)
                raw_dump.append({
                    "record_id": rec.record_id,
                    "file": str(img_path),
                    "mean_confidence": res.mean_confidence,
                    "detected_dtcs": res.detected_dtcs,
                    "text": res.full_text,
                })

        if raw_dump:
            out_json = self.config.processed_dir / "screenshot_ocr_records.json"
            out_json.write_text(json.dumps(raw_dump, indent=2, ensure_ascii=False), encoding="utf-8")
            self.logger.log(
                AuditAction.MEDIA_EXTRACTED,
                source_id="screenshot_ocr_records",
                status="SUCCESS",
                details={"screenshots_processed": len(raw_dump)},
            )
        return records
