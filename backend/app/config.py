from __future__ import annotations

from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env file."""

    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Primary Google AI Studio API Key (backend only)
    gemini_api_key: str = ""

    # Secondary LLM Fallback: Groq (fast live turns; skipped if prompt exceeds 7k est. tokens)
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    groq_max_estimated_tokens: int = 7000

    # Tertiary LLM Fallback: OpenRouter (large-context dossiers & evaluations)
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "nvidia/nemotron-3.5-super-vl:free"

    # Optional legacy secondary LLM provider (backward compatibility)
    secondary_llm_api_key: str = ""
    secondary_llm_base_url: str = "https://api.groq.com/openai/v1"
    secondary_llm_model: str = "llama-3.3-70b-versatile"

    # Voice Providers (TTS router + STT fallback)
    elevenlabs_api_key: str = ""
    elevenlabs_judge_voice_id: str = ""
    elevenlabs_advocate_voice_id: str = ""
    deepgram_api_key: str = ""
    disable_elevenlabs: bool = False

    # Database / Vector Store
    use_local_db: bool = True
    local_db_path: str = str(BACKEND_DIR / "data" / "moot_court.db")
    supabase_url: str = ""
    supabase_service_role_key: str = ""

    # Model Routing (Google AI Studio Free Tier)
    judge_model: str = "gemini-4-hydrogen"       # Post-hearing Evaluator
    live_judge_model: str = "gemini-3.8-flash"   # Fast live Bench turns
    advocate_model: str = "gemini-3.8-flash"
    fallback_model: str = "gemini-3.5-flash-lite"
    stt_model: str = "gemini-transcribe-live-1"
    stt_fallback_model: str = "gemini-3.8-flash"
    tts_model: str = "gemini-3.8-flash-lite-tts"
    embedding_model: str = "gemini-embedding-001"

    # Timeouts & Limits
    llm_timeout_seconds: float = 8.0

    # Server
    backend_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Data Paths
    cases_dir: Path = BACKEND_DIR / "data" / "cases"
    docs_dir: Path = BACKEND_DIR / "data" / "docs"
    legal_corpus_path: Path = BACKEND_DIR / "data" / "legal_corpus.json"
    audio_cache_dir: Path = BACKEND_DIR / "static" / "audio_cache"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.backend_cors_origins.split(",") if o.strip()]

    @property
    def has_gemini_key(self) -> bool:
        key = self.gemini_api_key.strip()
        return bool(key) and key != "your_gemini_api_key_here"

    @property
    def has_groq_key(self) -> bool:
        return bool(self.groq_api_key.strip())

    @property
    def has_openrouter_key(self) -> bool:
        return bool(self.openrouter_api_key.strip())

    @property
    def has_secondary_llm_key(self) -> bool:
        return bool(self.secondary_llm_api_key.strip())

    @property
    def has_elevenlabs_key(self) -> bool:
        return bool(self.elevenlabs_api_key.strip()) and not self.disable_elevenlabs

    @property
    def has_deepgram_key(self) -> bool:
        return bool(self.deepgram_api_key.strip())


settings = Settings()
