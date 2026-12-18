"""Mileage Verification & Odometer Discrepancy Detection (Section 12).

Maintains a non-destructive chronological audit trail of mileage submissions,
preserves OCR-extracted vs user-confirmed values, and flags rollbacks/conflicts
as SUSPICIOUS while distinguishing VERIFIED vs UNVERIFIED readings.
"""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

MILEAGE_STATUSES = ("VERIFIED", "UNVERIFIED", "SUSPICIOUS")
VERIFIED_SOURCES = ("workshop_inspection", "authorized_service", "obd_supported_record")


class MileageVerificationService:
    def __init__(self, db) -> None:
        self.db = db
        self._ensure_table()

    def _ensure_table(self) -> None:
        self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS mileage_audit_log (
                entry_id          TEXT PRIMARY KEY,
                user_vehicle_id   TEXT NOT NULL,
                mileage_km        INTEGER NOT NULL,
                ocr_extracted_km  INTEGER,
                submission_source TEXT NOT NULL,
                photo_ref         TEXT,
                verification_status TEXT NOT NULL,
                discrepancy_note  TEXT,
                explanation       TEXT,
                submitted_by      TEXT NOT NULL,
                submitted_at      TEXT NOT NULL
            )
            """
        )

    def get_history(self, user_vehicle_id: str) -> list[dict[str, Any]]:
        return self.db.query(
            """
            SELECT entry_id, user_vehicle_id, mileage_km, ocr_extracted_km,
                   submission_source, photo_ref, verification_status,
                   discrepancy_note, explanation, submitted_by, submitted_at
            FROM mileage_audit_log
            WHERE user_vehicle_id = :uvid
            ORDER BY submitted_at ASC, rowid ASC
            """,
            {"uvid": user_vehicle_id},
        )

    def submit_mileage(
        self,
        user_vehicle_id: str,
        mileage_km: int,
        submission_source: str = "manual_owner",
        submitted_by: str = "owner",
        ocr_extracted_km: int | None = None,
        photo_ref: str | None = None,
        explanation: str | None = None,
    ) -> dict[str, Any]:
        if mileage_km < 0 or mileage_km > 2_000_000:
            raise ValueError("mileage_km must be between 0 and 2,000,000.")

        history = self.get_history(user_vehicle_id)
        prev_max = max((int(r["mileage_km"]) for r in history), default=None)

        discrepancy_note = None
        if prev_max is not None and mileage_km < prev_max:
            status = "SUSPICIOUS"
            delta = prev_max - mileage_km
            discrepancy_note = (
                f"Submitted reading ({mileage_km:,} km) is {delta:,} km lower than previous "
                f"recorded maximum ({prev_max:,} km). Flagged for verification."
            )
        elif submission_source in VERIFIED_SOURCES:
            status = "VERIFIED"
        else:
            status = "UNVERIFIED"

        entry = {
            "entry_id": f"mil_{uuid.uuid4().hex[:12]}",
            "user_vehicle_id": user_vehicle_id,
            "mileage_km": int(mileage_km),
            "ocr_extracted_km": int(ocr_extracted_km) if ocr_extracted_km is not None else None,
            "submission_source": submission_source,
            "photo_ref": photo_ref,
            "verification_status": status,
            "discrepancy_note": discrepancy_note,
            "explanation": explanation,
            "submitted_by": submitted_by,
            "submitted_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        }

        self.db.execute(
            """
            INSERT INTO mileage_audit_log (
                entry_id, user_vehicle_id, mileage_km, ocr_extracted_km,
                submission_source, photo_ref, verification_status,
                discrepancy_note, explanation, submitted_by, submitted_at
            ) VALUES (
                :entry_id, :user_vehicle_id, :mileage_km, :ocr_extracted_km,
                :submission_source, :photo_ref, :verification_status,
                :discrepancy_note, :explanation, :submitted_by, :submitted_at
            )
            """,
            entry,
        )
        return entry
