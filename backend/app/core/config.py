"""Application settings for DeckArchitect (Unified Enterprise AI Solutions Suite — App #3)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    app_name: str = "DeckArchitect — Universal AI Data-to-Deck Studio"
    app_version: str = "1.0.0"
    app_env: str = "development"
    cors_origins: str = "http://localhost:3000"

    llm_provider: Literal["gemini", "openai"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"

    # Shared Supabase Suite (`enterprise-ai-suite` — 100% synced with App #1 & App #2!)
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_jwt_secret: str = ""
    vault_master_key: str = "enterprise-rfp-local-dev-master-key-change-in-prod"

    storage_db_path: Path = PROJECT_ROOT / "backend" / "local_deck_workspace.db"
    duckdb_dir: Path = PROJECT_ROOT / "backend" / "duckdb_stores"
    template_dir: Path = PROJECT_ROOT / "backend" / "pptx_templates"

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_publishable_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
