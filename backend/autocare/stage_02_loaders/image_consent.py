"""Consent-based customer image governance & PII/retention controls (Section 4).

Strictly separates:
- diagnostic_only: used only for the customer's diagnostic report (default)
- training_consented: explicitly approved by customer for model improvement
- public_dataset: publicly licensed training images
"""
from __future__ import annotations

import datetime as dt
import hashlib
import uuid
from typing import Any

IMAGE_PURPOSES = ("diagnostic_only", "training_consented", "public_dataset")


class ImageConsentManager:
    def __init__(self, db) -> None:
        self.db = db
        self._ensure_table()

    def _ensure_table(self) -> None:
        self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS customer_image_consent (
                consent_id      TEXT PRIMARY KEY,
                user_id         TEXT NOT NULL,
                vehicle_id      TEXT,
                image_sha256    TEXT NOT NULL,
                purpose         TEXT NOT NULL,
                consent_granted INTEGER NOT NULL DEFAULT 0,
                pii_redacted    INTEGER NOT NULL DEFAULT 0,
                retention_days  INTEGER NOT NULL DEFAULT 30,
                deleted         INTEGER NOT NULL DEFAULT 0,
                created_at      TEXT NOT NULL
            )
            """
        )

    def record_upload(
        self,
        user_id: str,
        image_bytes: bytes,
        vehicle_id: str | None = None,
        consent_for_training: bool = False,
        pii_redacted: bool = True,
        retention_days: int = 30,
    ) -> dict[str, Any]:
        purpose = "training_consented" if consent_for_training else "diagnostic_only"
        sha = hashlib.sha256(image_bytes).hexdigest()
        rec = {
            "consent_id": f"imgc_{uuid.uuid4().hex[:12]}",
            "user_id": user_id,
            "vehicle_id": vehicle_id,
            "image_sha256": sha,
            "purpose": purpose,
            "consent_granted": 1 if consent_for_training else 0,
            "pii_redacted": 1 if pii_redacted else 0,
            "retention_days": int(retention_days),
            "deleted": 0,
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        self.db.execute(
            """
            INSERT INTO customer_image_consent (
                consent_id, user_id, vehicle_id, image_sha256, purpose,
                consent_granted, pii_redacted, retention_days, deleted, created_at
            ) VALUES (
                :consent_id, :user_id, :vehicle_id, :image_sha256, :purpose,
                :consent_granted, :pii_redacted, :retention_days, :deleted, :created_at
            )
            """,
            rec,
        )
        return rec

    def revoke_and_delete(self, consent_id: str, user_id: str) -> bool:
        sql = "SELECT consent_id FROM customer_image_consent WHERE consent_id = :c AND user_id = :u"
        params = {"c": consent_id, "u": user_id}
        if hasattr(self.db, "query"):
            rows = self.db.query(sql, params)
        else:
            rows = self.db.execute(sql, params).fetchall()
        if not rows:
            return False
        self.db.execute(
            "UPDATE customer_image_consent SET deleted = 1, consent_granted = 0, purpose = 'diagnostic_only' WHERE consent_id = :c",
            {"c": consent_id},
        )
        return True
