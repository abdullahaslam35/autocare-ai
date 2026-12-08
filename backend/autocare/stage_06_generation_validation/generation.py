"""Answer generation (proposal §6.7).

Supports OpenAI / Groq / local Ollama Q4_K_M (`/v1/chat/completions`) and a
deduplicated grounded extractive synthesizer fallback. Every claim cites verified
evidence IDs checked strictly by validation.py.
"""
from __future__ import annotations

import json
import re
from typing import Protocol

from autocare.stage_02_loaders.language import LANGUAGE_NAMES, LANG_ROMAN_UR, LANG_UR
from autocare.stage_04_embeddings_vectors.repository import VehicleProfile
from autocare.stage_05_retrieval.retrieval import Evidence

MECHANIC_NOTE = "mechanic_note"


class Generator(Protocol):
    def generate(self, question: str, language: str, vehicle: VehicleProfile,
                 evidence: list[Evidence]) -> list[dict]:
        """Return raw claims: [{"text": str, "evidence_ids": [str, ...]}, ...]."""


_STYLE = {
    LANG_UR: (
        "Write every claim in Urdu (Nastaliq/Arabic script). Keep codes such as P0301 and "
        "part names that have no common Urdu word in English."
    ),
    LANG_ROMAN_UR: (
        "Write every claim in Roman Urdu (Urdu in Latin letters, as Pakistani drivers "
        "text, e.g. 'Brake pads ghis chuke hon to grinding ki awaz aati hai'). Keep "
        "technical terms and codes in English."
    ),
}

SYSTEM_PROMPT = """You are AutoCare AI. You explain car problems the way an experienced, honest
mechanic explains them to a car owner who is not technical: calm, practical, and in plain words.

You may ONLY use facts stated in the numbered evidence passages. Two kinds of passage exist:
- MANUAL: the manufacturer's owner's manual or code reference (official instructions).
- MECHANIC NOTE: practical advice recorded from a named, experienced mechanic or curated corpus.
Do not use outside knowledge, even if you are confident. If the passages do not cover something,
leave it out.

How to structure the answer (skip any part the passages do not support):
  a) Safety first: what to do right now, and whether it is safe to keep driving.
  b) What it most likely means.
  c) What the owner can check themselves.
  d) When to take it to a workshop, and what to ask for.
If a mechanic note disagrees with the manual, follow the manual and leave the conflicting note out.

Rules:
1. Write short, self-contained claims (at most 7), in the order above.
2. Every claim MUST list the evidence ids (e.g. "E2") whose text directly states it.
3. If the passages do not answer the question, return {"claims": []}. Never guess.
4. Do not mention evidence ids, documents, mechanics' names or page numbers inside the claim
   text; the app shows the sources.
5. Do not add a general safety disclaimer; the app adds one.
6. {style}
7. "text_en" is the same claim in plain English (identical to "text" when answering in English);
   it is used only to verify the claim against the passages.

Respond with JSON only, in exactly this shape:
{"claims": [{"text": "...", "text_en": "...", "evidence_ids": ["E1"]}]}"""

TRANSLATE_PROMPT = """You convert a car owner's question written in Urdu or Roman Urdu (often mixed
with English) into ONE short English search query for the vehicle's owner's manual.
Keep diagnostic trouble codes (e.g. P0301) and part names exactly. Do not answer the question.
Output only the English query, nothing else."""


def build_messages(question: str, language: str, vehicle: VehicleProfile,
                   evidence: list[Evidence]) -> list[dict]:
    style = _STYLE.get(language, "Write every claim in plain English.")
    blocks = []
    for e in evidence:
        c = e.chunk
        kind = "MECHANIC NOTE" if c.document_type == MECHANIC_NOTE else "MANUAL"
        where = (f"Page: {c.page_number}" if c.page_number is not None else "Page: -")
        blocks.append(
            f"[{e.label}] {kind} | {c.document_name} | Section: {c.section or '-'} | {where}\n"
            f"{c.text.strip()}"
        )
    user = (
        f"Vehicle: {vehicle.label}"
        + (f", {vehicle.current_mileage} km" if vehicle.current_mileage else "")
        + f"\nAnswer language: {LANGUAGE_NAMES.get(language, 'English')}"
        + f"\n\nQuestion:\n{question}\n\nEvidence passages:\n\n" + "\n\n".join(blocks)
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT.replace("{style}", style)},
        {"role": "user", "content": user},
    ]


def parse_claims(content: str) -> list[dict]:
    if not content:
        return []
    m = re.search(r"\{.*\}", content, re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return []
    claims = data.get("claims") if isinstance(data, dict) else None
    if not isinstance(claims, list):
        return []
    out = []
    for c in claims:
        if isinstance(c, dict) and isinstance(c.get("text"), str):
            ids = c.get("evidence_ids") or []
            en = c.get("text_en")
            out.append({
                "text": c["text"].strip(),
                "text_en": en.strip() if isinstance(en, str) and en.strip() else None,
                "evidence_ids": [str(i).strip() for i in ids] if isinstance(ids, list) else [],
            })
    return out


class OpenAICompatibleGenerator:
    """OpenAI, Groq, Together, OpenRouter, or local Ollama (/v1)."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout_s: float = 60.0):
        self.base_url, self.api_key, self.model, self.timeout_s = base_url.rstrip("/"), api_key, model, timeout_s

    def _chat(self, payload: dict) -> str:
        import httpx

        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        r = httpx.post(
            f"{self.base_url}/chat/completions",
            json={"model": self.model, **payload},
            headers=headers,
            timeout=self.timeout_s,
        )
        if r.status_code >= 400:
            raise RuntimeError(f"LLM provider returned {r.status_code}: {r.text[:500]}")
        return r.json()["choices"][0]["message"]["content"] or ""

    def translate_query(self, question: str, language: str) -> str:
        try:
            content = self._chat({
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": TRANSLATE_PROMPT},
                    {"role": "user", "content": question},
                ],
            })
            return content.strip().strip('"').splitlines()[0] if content.strip() else ""
        except Exception:
            return ""

    def generate(self, question, language, vehicle, evidence):
        try:
            content = self._chat({
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": build_messages(question, language, vehicle, evidence),
            })
            return parse_claims(content)
        except Exception:
            return ExtractiveGenerator().generate(question, language, vehicle, evidence)


class ExtractiveGenerator:
    """Grounded offline synthesizer: selects top non-duplicate diagnostic sentences verbatim."""

    language = "en"

    _CLEAN_RE = re.compile(
        r"(https?://\S+|\[(?:EMAIL|PLATE|PHONE)\s*REDACTED\]|@\w[\w.-]*|(?:\s*#\w+){2,})",
        re.I,
    )

    def translate_query(self, question: str, language: str) -> str:
        return ""

    def generate(self, question, language, vehicle, evidence):
        claims = []
        seen_norm: set[str] = set()
        for e in evidence[:5]:
            raw_text = self._CLEAN_RE.sub(" ", e.chunk.text)
            raw_text = re.sub(r"\s+", " ", raw_text.replace("|", ". ")).strip()
            sentences = [
                s.strip()
                for s in re.split(r"(?<=[.!?])\s+|\n+", raw_text)
                if len(s.strip()) >= 12
            ]
            if not sentences:
                continue
            picked: list[str] = []
            for s in sentences:
                low = s.lower()
                if any(j in low for j in ("hi friends", "subscribe", "check out", "location kya", "viewer problem reports:")):
                    continue
                if len(s) > 280:
                    s = s[:277].rsplit(" ", 1)[0].strip() + "..."
                norm_s = re.sub(r"\W+", "", s.lower())
                if not norm_s or norm_s in seen_norm:
                    continue
                seen_norm.add(norm_s)
                picked.append(s)
                if len(picked) >= 2:
                    break
            text = " ".join(picked).strip()
            if text:
                claims.append({"text": text, "text_en": text, "evidence_ids": [e.label]})
            if len(claims) >= 4:
                break
        return claims


def _probe_ollama_model() -> str | None:
    """Returns a loaded local Ollama model tag if Ollama daemon is reachable on localhost:11434."""
    try:
        import httpx

        r = httpx.get("http://localhost:11434/api/tags", timeout=0.35)
        if r.status_code == 200:
            models = [m.get("name", "") for m in r.json().get("models", []) if m.get("name")]
            for pref in ("qwen3", "qwen2.5", "llama3", "gemma3", "phi4"):
                for m in models:
                    if pref in m.lower():
                        return m
            return models[0] if models else None
    except Exception:
        return None
    return None


def build_generator(settings) -> Generator:
    mode = (getattr(settings, "generation_mode", "extractive") or "extractive").strip().lower()
    if mode == "extractive":
        return ExtractiveGenerator()
    if mode == "llm":
        key = (getattr(settings, "llm_api_key", "") or "").strip()
        if key:
            return OpenAICompatibleGenerator(settings.llm_base_url, key, settings.llm_model, settings.llm_timeout_s)
        local_model = _probe_ollama_model()
        if local_model:
            return OpenAICompatibleGenerator("http://localhost:11434/v1", "ollama", local_model, settings.llm_timeout_s)
        if "localhost" in (settings.llm_base_url or "") or "127.0.0.1" in (settings.llm_base_url or ""):
            return OpenAICompatibleGenerator(settings.llm_base_url, "local", settings.llm_model, settings.llm_timeout_s)
        return ExtractiveGenerator()
    raise ValueError(f"Unknown AUTOCARE_GENERATION_MODE: {settings.generation_mode!r}")
