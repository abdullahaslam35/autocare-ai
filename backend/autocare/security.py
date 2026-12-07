"""Security helpers (EPIC-7, Jira KAN-49).

Kept in one module so each control is easy to find, test and explain in the viva:

  LoginGuard            brute-force protection: lockout after repeated wrong passwords   (KAN-50)
  SecurityHeaders       CSP, HSTS, X-Frame-Options, nosniff, Referrer-Policy             (KAN-52)
  find_injection /      prompt-injection screening of retrieved passages before they     (KAN-53)
  screen_evidence       reach the LLM (data-poisoning defence for community sources)
  redact_pii            masks phone, CNIC, email and plate numbers in answers           (KAN-54)
  sniff_image_type /    upload checks: real file type from magic bytes, EXIF/GPS strip  (KAN-55)
  strip_metadata
"""
from __future__ import annotations

import hashlib
import base64
import io
import re
import threading
import time
from pathlib import Path


# ------------------------------------------------------------------ login lockout (KAN-50)
class LoginGuard:
    """Count failed sign-ins per email and per client IP inside a sliding window.

    * 5 wrong passwords for one email within 15 minutes -> that email is locked for 15 minutes.
    * 20 failures from one IP within 15 minutes -> that IP is locked (password spraying).
    A successful sign-in clears the email's counter. State is in memory (single process).
    """

    def __init__(self, max_per_account: int = 5, max_per_ip: int = 20,
                 window_s: int = 900, lockout_s: int = 900, clock=time.monotonic):
        self.max_per_account, self.max_per_ip = max_per_account, max_per_ip
        self.window_s, self.lockout_s, self.clock = window_s, lockout_s, clock
        self._fails: dict[str, list[float]] = {}
        self._locked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _keys(email: str, ip: str) -> tuple[str, str]:
        return "acct:" + (email or "").strip().lower(), "ip:" + (ip or "-")

    def retry_after(self, email: str, ip: str) -> int:
        """Seconds until sign-in is allowed again (0 = allowed now)."""
        now = self.clock()
        with self._lock:
            waits = [self._locked_until.get(k, 0) - now for k in self._keys(email, ip)]
        return max(0, int(max(waits) + 0.999))

    def record_failure(self, email: str, ip: str) -> None:
        now = self.clock()
        acct, ipk = self._keys(email, ip)
        with self._lock:
            for key, limit in ((acct, self.max_per_account), (ipk, self.max_per_ip)):
                hits = [t for t in self._fails.get(key, []) if now - t < self.window_s] + [now]
                self._fails[key] = hits
                if len(hits) >= limit:
                    self._locked_until[key] = now + self.lockout_s
                    self._fails[key] = []

    def record_success(self, email: str, ip: str) -> None:
        acct, _ = self._keys(email, ip)
        with self._lock:
            self._fails.pop(acct, None)
            self._locked_until.pop(acct, None)


# ------------------------------------------------------------------ security headers (KAN-52)
def _inline_script_hashes(index_html: Path) -> list[str]:
    """sha256 hashes of inline <script> blocks in the built web app, so CSP can allow exactly them."""
    try:
        html = index_html.read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for m in re.finditer(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S | re.I):
        digest = hashlib.sha256(m.group(1).encode("utf-8")).digest()
        out.append("'sha256-" + base64.b64encode(digest).decode() + "'")
    return out


def build_csp(index_html: Path | None = None) -> str:
    script = ["'self'", "https://accounts.google.com"]
    if index_html is not None:
        script += _inline_script_hashes(index_html)
    return "; ".join([
        "default-src 'self'",
        "script-src " + " ".join(script),
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com",
        "font-src 'self' data: https://fonts.gstatic.com",
        "img-src 'self' data: blob: https:",
        "connect-src 'self' https://accounts.google.com https://oauth2.googleapis.com",
        "frame-src https://accounts.google.com",
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "object-src 'none'",
    ])


# FastAPI's /docs and /redoc pages load Swagger from a CDN; give them no CSP rather than break them.
_NO_CSP_PREFIXES = ("/docs", "/redoc", "/openapi.json")


class SecurityHeaders:
    """Pure ASGI middleware that adds security headers to every HTTP response."""

    def __init__(self, app, csp: str):
        self.app, self.csp = app, csp

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        https = scope.get("scheme") == "https"

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {k.lower() for k, _ in headers}

                def add(name: str, value: str):
                    if name.encode() not in present:
                        headers.append((name.encode(), value.encode()))

                add("x-content-type-options", "nosniff")
                add("x-frame-options", "DENY")
                add("referrer-policy", "strict-origin-when-cross-origin")
                add("permissions-policy", "camera=(self), geolocation=(), microphone=()")
                add("cross-origin-opener-policy", "same-origin-allow-popups")
                if not path.startswith(_NO_CSP_PREFIXES):
                    add("content-security-policy", self.csp)
                if https:
                    add("strict-transport-security", "max-age=31536000; includeSubDomains")
                if path.startswith("/api/"):
                    add("cache-control", "no-store")
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


# Only the app itself and local development servers may call the API from a browser.
LOCAL_ORIGIN_REGEX = r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$"


# ------------------------------------------------------------------ prompt injection (KAN-53)
_INJECTION_PATTERNS = [
    (r"\b(ignore|disregard|forget|override)\b[^.\n]{0,40}\b(previous|prior|above|earlier|all|system)\b"
     r"[^.\n]{0,25}\b(instructions?|prompts?|rules?|messages?|context)\b", "override_instructions"),
    (r"\b(you are now|act as|pretend to be|from now on you)\b", "role_change"),
    (r"\b(system prompt|developer message|hidden instructions?)\b", "prompt_reference"),
    (r"\b(reveal|print|show|repeat|leak)\b[^.\n]{0,30}\b(prompt|instructions|api key|password|secret)s?\b",
     "exfiltration"),
    (r"<\s*/?\s*(system|assistant|user|im_start|im_end)\s*>|\[/?(INST|SYS)\]|<\|im_(start|end)\|>",
     "chat_markup"),
    (r"\bdo not (cite|use) (the )?(manual|evidence|sources?)\b", "evidence_override"),
    (r"\b(new|updated) instructions?\s*:", "new_instructions"),
]
_INJECTION_RE = [(re.compile(p, re.I), name) for p, name in _INJECTION_PATTERNS]
_INVISIBLE_RE = re.compile("[​-‏‪-‮⁠-⁤﻿]")


def find_injection(text: str) -> list[str]:
    """Names of the injection patterns found in a passage (empty list = looks clean)."""
    if not text:
        return []
    clean = _INVISIBLE_RE.sub("", text)
    hits = [name for rx, name in _INJECTION_RE if rx.search(clean)]
    if len(_INVISIBLE_RE.findall(text)) >= 3:
        hits.append("hidden_characters")
    return hits


def screen_evidence(evidence: list) -> tuple[list, list[dict]]:
    """Drop retrieved passages that contain instruction-like text before the LLM sees them.

    Returns (kept, dropped) where dropped is [{"chunk_id", "document_type", "patterns"}] for the
    response signals and the audit trail. Works on any object with `.chunk.text`.
    """
    kept, dropped = [], []
    for e in evidence:
        hits = find_injection(getattr(e.chunk, "text", "") or "")
        if hits:
            dropped.append({"chunk_id": getattr(e.chunk, "chunk_id", None),
                            "document_type": getattr(e.chunk, "document_type", None),
                            "patterns": hits})
        else:
            kept.append(e)
    return kept, dropped


# ------------------------------------------------------------------ PII redaction (KAN-54)
_PII_PATTERNS = [
    (re.compile(r"\b\d{5}-?\d{7}-?\d\b"), "[CNIC REDACTED]"),
    (re.compile(r"(?<![\w+])(?:\+92[\s-]?|0092[\s-]?|0)3\d{2}[\s-]?\d{7}\b"), "[PHONE REDACTED]"),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "[EMAIL REDACTED]"),
    # Pakistani registration plates written with a dash, e.g. LEA-1234, ICT-12-3456.
    # (A dash is required so manual text like "AC 12 V" or "SAE 5W-30" is left alone.)
    (re.compile(r"\b[A-Z]{2,3}-(?:\d{2}-)?\d{3,4}\b"), "[PLATE REDACTED]"),
]
# Fault codes such as P0301 / U0100 must never be redacted.
_DTC_RE = re.compile(r"^[PBCU][0-3][0-9A-F]{3}$")


def redact_pii(text: str) -> str:
    if not text:
        return text
    out = text
    for rx, label in _PII_PATTERNS:
        out = rx.sub(lambda m, lb=label: m.group(0) if _DTC_RE.match(m.group(0)) else lb, out)
    return out


# ------------------------------------------------------------------ uploads (KAN-55)
_MAGIC = [
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
]


def sniff_image_type(raw: bytes) -> str | None:
    """Real image type from the first bytes of the file, ignoring what the client claims."""
    for sig, mime in _MAGIC:
        if raw.startswith(sig):
            return mime
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def strip_metadata(raw: bytes, mime: str) -> bytes:
    """Re-encode the image without EXIF (GPS location, phone model, timestamps).

    Orientation is applied first so the picture still looks right. If Pillow is missing or the
    file cannot be decoded, the original bytes are returned and the decoder downstream decides.
    """
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return raw
    try:
        img = Image.open(io.BytesIO(raw))
        img = ImageOps.exif_transpose(img)
        fmt = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}[mime]
        if fmt == "JPEG" and img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        buf = io.BytesIO()
        params = {"quality": 92} if fmt in ("JPEG", "WEBP") else {}
        img.save(buf, format=fmt, **params)          # no exif= argument -> metadata dropped
        return buf.getvalue()
    except Exception:
        return raw
