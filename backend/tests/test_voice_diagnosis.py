"""Tests for voice-based vehicle diagnosis: STT, TTS, privacy consent, conversational explanations, and safety."""
from __future__ import annotations

import asyncio
import sqlite3
from types import SimpleNamespace

from autocare.platform.schemas import Claim, DiagnoseRequest, DiagnoseResponse, VehicleOut
from autocare.stage_02_loaders.speech import (
    record_voice_consent,
    synthesize_speech_bytes,
    transcribe_audio_bytes,
)
from autocare.stage_06_generation_validation.conversational import build_conversational_explanation


AUTOMOTIVE_SCENARIOS = [
    ("en", "My car makes a knocking sound when I accelerate, especially when going uphill."),
    ("en", "My brakes make a grinding noise when I press the pedal."),
    ("en", "The car cranks slowly and will not start in the morning."),
    ("en", "My AC blows warm air when stuck in traffic."),
    ("en", "The engine is overheating and coolant is leaking from the radiator."),
    ("en", "The steering wheel vibrates above 80 km per hour."),
    ("en", "The gear slips when shifting from second to third."),
    ("roman_ur", "Gaari garam ho rahi hai jab AC on hota hai."),
]


def test_conversational_explanation_natural_and_non_rigid():
    for lang, query in AUTOMOTIVE_SCENARIOS:
        claims = [
            Claim(text="Worn brake pads or a warped rotor can cause grinding or vibration", citations=[1]),
            Claim(text="Check fluid level and inspect the component before driving further", citations=[1]),
        ]
        out = build_conversational_explanation(
            query=query,
            language=lang,
            vehicle_label="2020 Toyota Corolla",
            status="answered",
            claims=claims,
            chains=["overheating -> coolant_leak"],
        )
        assert isinstance(out, str) and len(out) > 40
        # Must NOT emit rigid template headings
        for forbidden in ("Diagnosis:", "Root Cause:", "Severity:", "Confidence Score:"):
            assert forbidden not in out


def test_safety_critical_and_abstained_conversational_guidance():
    brake_abstain = build_conversational_explanation(
        query="My brakes failed and steering feels loose",
        language="en",
        vehicle_label="2019 Honda Civic",
        status="abstained",
        claims=[],
    )
    assert "safety-critical" in brake_abstain.lower() or "qualified mechanic" in brake_abstain.lower()

    ur_abstain = build_conversational_explanation(
        query="بریک لگاتے وقت آواز آتی ہے",
        language="ur",
        vehicle_label="2021 Suzuki Alto",
        status="abstained",
        claims=[],
    )
    assert "مکینک" in ur_abstain


def test_voice_consent_defaults_to_not_stored():
    db = sqlite3.connect(":memory:")
    rec = record_voice_consent(db, user_id="u-1", audio_bytes=b"sample-audio", consent_for_storage=False)
    assert rec["consent_granted"] == 0
    assert rec["retention_days"] == 0


def test_diagnose_request_accepts_voice_source():
    req = DiagnoseRequest(user_vehicle_id="uv-1", query="Engine knocking uphill", code_source="voice")
    assert req.code_source == "voice"

    resp = DiagnoseResponse(
        case_id="c1",
        status="answered",
        query_language="en",
        answer_language="en",
        vehicle=VehicleOut(user_vehicle_id="uv-1", manufacturer="Toyota", model="Corolla", variant="GLi", year=2020),
        detected_codes=[],
        codes_found={},
        claims=[Claim(text="Check fuel quality and ignition timing.", citations=[1])],
        citations=[],
        abstention=None,
        retrieved_but_insufficient=[],
        notices=[],
        dropped_claim_count=0,
        signals={},
        conversational_explanation="A knocking sound during acceleration can happen due to fuel quality or timing.",
        disclaimer="For guidance only.",
    )
    assert "knocking sound" in resp.conversational_explanation


def test_tts_and_stt_roundtrip_or_graceful_fallback():
    sample_en = "My car makes a knocking sound when I accelerate uphill."
    audio_en, mime, provider = asyncio.run(synthesize_speech_bytes(sample_en, language="en", speed=1.0))
    assert mime == "audio/mpeg"
    assert len(audio_en) > 1000
    assert provider.startswith("edge_tts:") or provider == "gtts_fallback"

    audio_ur, mime_ur, provider_ur = asyncio.run(
        synthesize_speech_bytes("بریک لگاتے وقت آواز آتی ہے تو فوراً مکینک سے چیک کروائیں۔", language="ur", speed=1.0)
    )
    assert mime_ur == "audio/mpeg"
    assert len(audio_ur) > 1000

    stt = transcribe_audio_bytes(audio_en, filename="knocking.mp3", language_hint="en")
    assert stt["status"] in ("ok", "unavailable")
    if stt["status"] == "ok":
        assert "knock" in stt["text"].lower() or "car" in stt["text"].lower()
