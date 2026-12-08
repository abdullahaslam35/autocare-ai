"""Runtime settings, read from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[2]


def _load_dotenv_once() -> None:
    """Populate default env vars from backend/.env without overriding explicit OS/test env."""
    env_path = _BACKEND_DIR / ".env"
    if not env_path.exists():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and val and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


def _resolve_db_url(raw: str) -> str:
    if raw.startswith("sqlite:///") and not raw.startswith("sqlite:///:"):
        db_part = raw[len("sqlite:///"):]
        p = Path(db_part)
        if not p.is_absolute():
            return f"sqlite:///{(_BACKEND_DIR / p).resolve().as_posix()}"
    return raw


def _resolve_backend_path(raw: str) -> str:
    if not raw:
        return raw
    p = Path(raw)
    if not p.is_absolute():
        return str((_BACKEND_DIR / p).resolve())
    return raw

DEFAULT_SUPPORTED = {
    ("toyota", "corolla"): (2015, 2025),
    ("honda", "civic"): (2015, 2025),
    ("suzuki", "swift"): (2015, 2025),
}


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, default))


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, default))


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///autocare.db"

    # "onnx" / "models" = Fine-tuned AutoCare E5-Small INT8 + MiniLM Reranker INT8 (ONNX CPU AVX-512)
    # "pytorch"         = Full HuggingFace SentenceTransformers (`BAAI/bge-m3`, `Qwen/Qwen3-Embedding-0.6B`)
    # "lite"            = Deterministic lexical stand-ins (unit tests only)
    ml_backend: str = "models"
    embedding_model: str = "autocare-e5-small-onnx-int8"
    reranker_model: str = "autocare-msmarco-minilm-int8"

    # "llm"        = OpenAI / Groq / local Ollama /v1 chat endpoint
    # "extractive" = Grounded extractive claim synthesizer (English, strict verification)
    generation_mode: str = "llm"
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_api_key: str = ""
    llm_model: str = "llama-3.3-70b-versatile"
    llm_timeout_s: float = 60.0

    # Retrieval
    rag_engine: str = "langchain"    # "langchain" (LangGraph + ChromaDB + BM25 + Rerank) | "hybrid" (FAISS + BM25)
    candidate_k: int = 20
    final_k: int = 5
    hybrid_alpha: float = 0.65

    # Gates
    min_evidence_score: float = 0.30
    min_claim_support: float = 0.25

    max_query_chars: int = 1000

    # M2 classifier
    triage_model_path: str = "models/triage.pkl"
    triage_data_path: str = ""

    # M3 scanner code reader ("auto" = Vision VLM if key/Ollama present, else local RapidOCR ONNX)
    code_reader: str = "auto"
    vision_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    max_image_bytes: int = 6_000_000
    damage_assessor: str = "vision"
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://localhost:3000")
    supported_vehicles: dict = field(default_factory=lambda: dict(DEFAULT_SUPPORTED))


def load_settings() -> Settings:
    _load_dotenv_once()
    db_raw = os.getenv("AUTOCARE_DATABASE_URL", Settings.database_url)
    triage_raw = os.getenv("AUTOCARE_TRIAGE_MODEL", Settings.triage_model_path)
    triage_data_raw = os.getenv("AUTOCARE_TRIAGE_DATA", "")
    return Settings(
        database_url=_resolve_db_url(db_raw),
        ml_backend=os.getenv("AUTOCARE_ML_BACKEND", Settings.ml_backend),
        embedding_model=os.getenv("AUTOCARE_EMBEDDING_MODEL", Settings.embedding_model),
        reranker_model=os.getenv("AUTOCARE_RERANKER_MODEL", Settings.reranker_model),
        generation_mode=os.getenv(
            "AUTOCARE_GENERATION_MODE",
            "llm" if os.getenv("AUTOCARE_LLM_API_KEY") else "extractive",
        ),
        llm_base_url=os.getenv("AUTOCARE_LLM_BASE_URL", Settings.llm_base_url),
        llm_api_key=os.getenv("AUTOCARE_LLM_API_KEY", ""),
        llm_model=os.getenv("AUTOCARE_LLM_MODEL", Settings.llm_model),
        llm_timeout_s=_float("AUTOCARE_LLM_TIMEOUT_S", Settings.llm_timeout_s),
        rag_engine=os.getenv("AUTOCARE_RAG_ENGINE", Settings.rag_engine),
        candidate_k=_int("AUTOCARE_CANDIDATE_K", Settings.candidate_k),
        final_k=_int("AUTOCARE_FINAL_K", Settings.final_k),
        hybrid_alpha=_float("AUTOCARE_HYBRID_ALPHA", Settings.hybrid_alpha),
        min_evidence_score=_float("AUTOCARE_MIN_EVIDENCE_SCORE", Settings.min_evidence_score),
        min_claim_support=_float("AUTOCARE_MIN_CLAIM_SUPPORT", Settings.min_claim_support),
        triage_model_path=_resolve_backend_path(triage_raw),
        triage_data_path=_resolve_backend_path(triage_data_raw) if triage_data_raw else "",
        code_reader=os.getenv("AUTOCARE_CODE_READER", Settings.code_reader),
        vision_model=os.getenv("AUTOCARE_VISION_MODEL", Settings.vision_model),
        damage_assessor=os.getenv("AUTOCARE_DAMAGE_ASSESSOR", Settings.damage_assessor),
        cors_origins=tuple(
            o.strip()
            for o in os.getenv("AUTOCARE_CORS_ORIGINS", ",".join(Settings.cors_origins)).split(",")
            if o.strip()
        ),
    )


PLANNED_MODELS = (("Honda", "Civic", 2015, 2025), ("Suzuki", "Swift", 2015, 2025))


def triage_data_path(settings: Settings) -> str:
    if settings.triage_data_path:
        return settings.triage_data_path
    here = str(Path(__file__).resolve().parents[2] / "data")
    real = os.path.join(here, "symptom_labels.csv")
    return real if os.path.exists(real) else os.path.join(here, "symptom_labels.starter.csv")


def is_supported(settings: Settings, manufacturer: str, model: str, year: int) -> bool:
    rng = settings.supported_vehicles.get((manufacturer.strip().lower(), model.strip().lower()))
    return rng is not None and rng[0] <= int(year) <= rng[1]


def supported_label(settings: Settings) -> str:
    return ", ".join(
        f"{m.title()} {mo.title()} {a}–{b}" for (m, mo), (a, b) in settings.supported_vehicles.items()
    )
