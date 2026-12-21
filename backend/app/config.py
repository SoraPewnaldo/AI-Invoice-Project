"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime configuration for the AI Invoice Intelligence Agent."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Invoice Intelligence Agent"
    app_version: str = "1.0.0"

    # LLM configuration: auto | gemini | openai | mock
    llm_provider: Literal["auto", "gemini", "openai", "mock"] = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Database (SQLite local default, PostgreSQL supported via DATABASE_URL)
    database_url: str = f"sqlite:///{(BACKEND_ROOT / 'data' / 'invoice_agent.db').as_posix()}"

    # Vector store & file directories
    chroma_persist_dir: str = str(BACKEND_ROOT / "data" / "chroma")
    upload_dir: str = str(BACKEND_ROOT / "data" / "uploads")
    sample_dir: str = str(BACKEND_ROOT / "sample_invoices")

    # External integration API key (optional; empty disables enforcement)
    integration_api_key: str = ""

    # CORS origins (comma-separated)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def resolve_active_provider(self) -> Literal["gemini", "openai", "mock"]:
        """Resolve which LLM provider will actually be used."""
        if self.llm_provider == "gemini" and self.gemini_api_key.strip():
            return "gemini"
        if self.llm_provider == "openai" and self.openai_api_key.strip():
            return "openai"
        if self.llm_provider == "auto":
            if self.gemini_api_key.strip():
                return "gemini"
            if self.openai_api_key.strip():
                return "openai"
        return "mock"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
