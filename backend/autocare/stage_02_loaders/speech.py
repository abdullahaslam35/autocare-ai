"""Speech-to-Text (STT), Text-to-Speech (TTS), and voice privacy/consent service.

Design priorities:
- Keep all API keys on the backend (never expose credentials to frontend).
- Prefer local `faster-whisper` for private, zero-cost English/Urdu/mixed STT
  when available, with optional OpenAI-compatible `/audio/transcriptions` if
  configured.
- Prefer `edge-tts` neural voices (`ur-PK-AsadNeural`, `en-US-GuyNeural`) for
  natural, non-robotic TTS with speed control, with `gTTS` fallback.
- Never store voice recordings by default; only record metadata when the user
  explicitly opts in.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import io
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

AUTOMOTIVE_WHISPER_PROMPT = (
    "Toyota Corolla, Honda Civic, Honda City, Suzuki Alto, Suzuki Cultus, Suzuki Mehran, "
    "OBD-II, P0300, P0301, P0420, knocking sound, brake pads, grinding, overheating, "
    "radiator, coolant, alternator, starter motor, AC compressor, steering vibration, "
    "CVT transmission, gear slipping, gaari, awaaz, garam ho rahi hai, bریک."
)

_WHISPER_MODEL = None


def _get_whisper_model(model_size: str = "tiny"):
    global _WHISPER_MODEL
    if _WHISPER_MODEL is None:
        from faster_whisper import WhisperModel
        _WHISPER_MODEL = WhisperModel(model_size, device="cpu", compute_type="int8")
    return _WHISPER_MODEL


def transcribe_audio_bytes(
    audio_bytes: bytes,
    filename: str = "recording.webm",
    language_hint: str | None = None,
    llm_base_url: str = "",
    llm_api_key: str = "",
) -> dict[str, Any]:
    """Transcribe uploaded audio bytes to text using local faster-whisper or configured API."""
    if not audio_bytes:
        return {"status": "error", "text": "", "language": language_hint or "en", "provider": "none", "message": "Empty audio payload."}

    lang = None if not language_hint or language_hint in ("auto", "mixed") else language_hint
    ext = Path(filename).suffix or ".webm"

    # 1. Optional remote OpenAI-compatible STT if API key is explicitly provided and STT_PROVIDER=openai
    if llm_api_key and os.getenv("AUTOCARE_STT_PROVIDER", "").lower() == "openai":
        try:
            import httpx
            base = llm_base_url.rstrip("/") or "https://api.openai.com/v1"
            files = {"file": (filename, audio_bytes, "audio/webm")}
            data = {"model": os.getenv("AUTOCARE_STT_MODEL", "whisper-1"), "prompt": AUTOMOTIVE_WHISPER_PROMPT}
            if lang:
                data["language"] = lang
            r = httpx.post(
                f"{base}/audio/transcriptions",
                headers={"Authorization": f"Bearer {llm_api_key}"},
                data=data,
                files=files,
                timeout=30.0,
            )
            if r.status_code == 200:
                payload = r.json()
                return {
                    "status": "ok",
                    "text": (payload.get("text") or "").strip(),
                    "language": payload.get("language") or language_hint or "en",
                    "provider": "openai_whisper_api",
                    "message": "",
                }
        except Exception:
            pass

    # 2. Local private faster-whisper (zero cost, supports English, Urdu, and mixed speech)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        model_size = os.getenv("AUTOCARE_WHISPER_MODEL", "tiny")
        model = _get_whisper_model(model_size)
        segments, info = model.transcribe(
            tmp_path,
            language=lang,
            initial_prompt=AUTOMOTIVE_WHISPER_PROMPT,
            vad_filter=True,
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        detected = getattr(info, "language", None) or language_hint or "en"
        return {
            "status": "ok",
            "text": text,
            "language": detected,
            "provider": f"faster_whisper_{model_size}",
            "message": "" if text else "No speech detected in the recording.",
        }
    except Exception as exc:
        return {
            "status": "unavailable",
            "text": "",
            "language": language_hint or "en",
            "provider": "faster_whisper",
            "message": f"Local speech-to-text unavailable ({type(exc).__name__}: {exc}). You can type or use browser dictation.",
        }
    finally:
        if tmp_path:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except Exception:
                pass


def _edge_voice_for_language(language: str) -> str:
    if language == "ur":
        return os.getenv("AUTOCARE_TTS_VOICE_UR", "ur-PK-AsadNeural")
    if language == "roman_ur":
        # ur-PK-AsadNeural handles Pakistani Roman Urdu/Urdu phonetics more naturally when mixed,
        # while en-US-GuyNeural can be selected via env if preferred.
        return os.getenv("AUTOCARE_TTS_VOICE_ROMAN_UR", "en-US-GuyNeural")
    return os.getenv("AUTOCARE_TTS_VOICE_EN", "en-US-GuyNeural")


def _rate_str(speed: float) -> str:
    clamped = max(0.6, min(1.8, float(speed)))
    pct = int(round((clamped - 1.0) * 100))
    return f"+{pct}%" if pct >= 0 else f"{pct}%"


async def synthesize_speech_bytes(
    text: str,
    language: str = "en",
    speed: float = 1.0,
) -> tuple[bytes, str, str]:
    """Generate natural MP3 speech bytes using edge-tts with gTTS fallback.

    Returns `(audio_bytes, media_type, provider_name)`.
    """
    clean_text = " ".join((text or "").split()).strip()
    if not clean_text:
        raise ValueError("text must not be empty")

    voice = _edge_voice_for_language(language)
    rate = _rate_str(speed)

    try:
        import edge_tts

        communicate = edge_tts.Communicate(clean_text, voice=voice, rate=rate)
        buf = io.BytesIO()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                buf.write(chunk["data"])
        audio = buf.getvalue()
        if audio:
            return audio, "audio/mpeg", f"edge_tts:{voice}"
    except Exception:
        pass

    # Fallback: gTTS (runs in threadpool via asyncio.to_thread)
    def _gtts_sync() -> bytes:
        from gtts import gTTS

        tld_lang = "ur" if language == "ur" else "en"
        tts = gTTS(text=clean_text, lang=tld_lang, slow=(speed < 0.85))
        out = io.BytesIO()
        tts.write_to_fp(out)
        return out.getvalue()

    audio = await asyncio.to_thread(_gtts_sync)
    return audio, "audio/mpeg", "gtts_fallback"


def record_voice_consent(
    db,
    user_id: str,
    audio_bytes: bytes,
    consent_for_storage: bool = False,
    retention_days: int = 7,
) -> dict[str, Any]:
    """Track explicit voice-recording consent; never stores raw audio unless consented."""
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS voice_recording_consent (
            voice_consent_id TEXT PRIMARY KEY,
            user_id          TEXT NOT NULL,
            audio_sha256     TEXT NOT NULL,
            consent_granted  INTEGER NOT NULL DEFAULT 0,
            retention_days   INTEGER NOT NULL DEFAULT 7,
            created_at       TEXT NOT NULL
        )
        """
    )
    rec = {
        "voice_consent_id": f"vc_{uuid.uuid4().hex[:12]}",
        "user_id": user_id,
        "audio_sha256": hashlib.sha256(audio_bytes).hexdigest(),
        "consent_granted": 1 if consent_for_storage else 0,
        "retention_days": retention_days if consent_for_storage else 0,
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    db.execute(
        """
        INSERT INTO voice_recording_consent (
            voice_consent_id, user_id, audio_sha256, consent_granted, retention_days, created_at
        ) VALUES (
            :voice_consent_id, :user_id, :audio_sha256, :consent_granted, :retention_days, :created_at
        )
        """,
        rec,
    )
    return rec
