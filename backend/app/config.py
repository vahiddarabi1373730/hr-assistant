"""Application settings (env-prefixed ``HR_``, optional ``.env`` in backend/)."""

import secrets
from platform import system
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_local_migration_database_url() -> str:
    if system() == "Windows":
        return "postgresql+asyncpg://postgres@127.0.0.1:5432/postgres"
    return "postgresql+asyncpg://peyman@/postgres?host=/var/run/postgresql"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HR_", env_file=".env", extra="ignore")

    # Connection the app itself uses: non-superuser role created by migration 0002.
    app_database_url: str = "postgresql+asyncpg://hr_app:hr_app_dev@127.0.0.1:5432/hr_dev"
    # Privileged connection used only by Alembic (schema owner runs migrations).
    migration_database_url: str = _default_local_migration_database_url()
    # Password assigned to the hr_app login role when migrations (re)create it.
    app_db_password: str = "hr_app_dev"

    cookie_secure: bool = True  # false only for plain-http local dev
    session_lifetime_seconds: int = 60 * 60 * 24 * 30  # 30 days

    # Secrets for fastapi-users token features (verification/reset arrive with
    # ticket 18's System Mailbox; present now so the manager is wired once).
    reset_password_token_secret: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    verification_token_secret: str = Field(default_factory=lambda: secrets.token_urlsafe(48))

    # Where `vite build` output lives, served by FastAPI when present.
    frontend_dist: str = "../frontend/dist"

    # --- Resume parsing (ticket 11, spec §7.3) ---
    # Model names live in config, never in code (spec §4.5): workhorse and
    # escalation tier for the one strict structured-output call. base_url
    # points the SDK at a gateway when one is in use.
    openai_api_key: str = ""
    openai_base_url: str | None = None
    resume_ai_provider: Literal["openai", "ollama", "groq"] = "openai"
    ollama_base_url: str = "http://127.0.0.1:11434/v1/"
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    resume_extract_model: str = "gpt-5.6-luna"
    resume_extract_model_escalation: str = "gpt-6.1-sol"
    resume_summary_model: str | None = None
    resume_extract_confidence_threshold: float = 0.6
    resume_text_cap_chars: int = 24_000
    resume_max_bytes: int = 10 * 1024 * 1024
    # Poll cadence for the Postgres jobs-table worker loop.
    worker_poll_seconds: float = 1.0

    inbound_domain: str = ""
    inbound_webhook_secret: str = ""
    inbound_storage_dir: str = ".data/inbound"
    employer_jobs_storage_dir: str = ".data/employer-jobs"
    inbound_s3_bucket: str = ""
    inbound_s3_endpoint_url: str | None = None
    inbound_max_bytes: int = 25 * 1024 * 1024
    inbound_max_parts: int = 30
    clamav_command: str = "clamscan"
    document_command_timeout: int = 120
    ocr_enabled: bool = True
    ocr_command: str = "ocrmypdf"
    legacy_conversion_enabled: bool = False
    libreoffice_command: str = "soffice"
    resume_max_pages: int = 20
    vision_enabled: bool = True

    search_query_model: str = ""
    search_api_key: str = ""
    search_base_url: str | None = None
    search_embedding_model: str = ""
    search_embedding_dimensions: int = Field(default=1536, ge=1, le=16000)
    search_embedding_api_key: str = ""
    search_embedding_base_url: str | None = None

    # --- Google scheduling ---
    # These values stay server-side.  OAuth access/refresh tokens are encrypted
    # before persistence with ``google_token_encryption_key``.
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://127.0.0.1:8000/api/google/callback"
    google_system_mailbox_redirect_uri: str = (
        "http://127.0.0.1:8000/api/system-mailbox/google/callback"
    )
    google_token_encryption_key: str = ""
    public_frontend_url: str = "http://127.0.0.1:5173"


settings = Settings()
