"""Validated application configuration. All secrets are read server-side from the environment."""
import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # env_ignore_empty: a variable left blank in a hosting dashboard falls back to the default here.
    model_config = SettingsConfigDict(env_prefix="FSH_", env_file=str(REPO_ROOT / ".env"), extra="ignore",
                                      env_ignore_empty=True)

    env: str = "development"
    database_url: str = "postgresql+psycopg://fsh:fsh_dev_password@localhost:5434/fsh"
    secret_key: str = Field(default="", repr=False)
    token_ttl_minutes: int = 8 * 60
    # Sign-in rate limits: failed attempts allowed within the window, per account and per client address.
    # Per account is the main guard (a client can fake its forwarded address); a success resets the account.
    login_window_minutes: int = 15
    login_max_failures_per_account: int = 5
    login_max_failures_per_ip: int = 30

    object_store_dir: Path = REPO_ROOT / "data" / "objects"
    http_cache_dir: Path = REPO_ROOT / "data" / "cache"
    http_timeout_seconds: float = 60.0
    http_max_retries: int = 3
    max_download_mb: int = 200
    http_min_interval_seconds: float = 1.0  # polite per-host rate limit

    demo_mode: bool = False
    # Heavy public answers are kept in memory until a source is loaded, and at most this long (0 = never kept).
    public_cache_seconds: int = 600

    # AI assistance (optional). "anthropic" plus a key enables it; anything else leaves every workflow manual.
    ai_provider: str = ""
    ai_api_key: str = Field(default="", repr=False)
    ai_model: str = "claude-opus-5-5"
    ai_effort: str = "medium"  # low|medium|high: thinking depth and token spend per request
    ai_max_tokens: int = 16000  # per request, thinking included
    ai_timeout_seconds: float = 120.0
    ai_max_input_chars: int = 150_000  # larger evidence payloads are refused, never truncated
    ai_monthly_token_limit: int = 2_000_000  # input + output, all users, calendar month (UTC)
    ai_monthly_cost_limit_usd: float = 25.0
    ai_price_input_per_mtok: float = 4.0  # for the cost estimate; set to the provider's current prices
    ai_price_output_per_mtok: float = 20.0
    ai_allow_restricted: bool = False  # restricted evidence packs are never sent to an external model unless set
    ai_server_fallbacks: bool = True  # let the API retry a declined request on its recommended fallback model

    comtrade_api_key: str = Field(default="", repr=False)
    ipc_api_key: str = Field(default="", repr=False)
    faostat_token: str = Field(default="", repr=False)
    ucdp_token: str = Field(default="", repr=False)  # UCDP API access token (x-ucdp-access-token header)
    dtm_api_key: str = Field(default="", repr=False)  # IOM DTM API v3 subscription key (Ocp-Apim-Subscription-Key)
    # IOM DTM values are stored restricted (never shown publicly) until IOM's data-sharing licence is recorded:
    # both the flag and a licence reference (e.g. "IOM DTM data-sharing licence signed 2027-01-15, ref ...") are
    # needed. Changing either takes effect at the next `ingest iom-dtm-baseline` run, which flips existing rows.
    dtm_public_display: bool = False
    dtm_licence_reference: str = ""
    cds_api_key: str = Field(default="", repr=False)  # Copernicus CDS personal access token (PRIVATE-TOKEN header)

    # Review: default human review stages for a new brief, and whether an author may clear their own brief.
    review_stages_default: list[str] = ["technical"]
    allow_self_review: bool = False
    # Optional TTF with broad Unicode coverage for PDF exports (e.g. DejaVuSans.ttf); otherwise text is
    # transliterated to Latin-1 for the built-in PDF font.
    pdf_font_path: str = ""

    # Operations: in-process scheduler (one runner per database, guarded by an advisory lock). Jobs run as
    # subprocesses so a large refresh cannot take the API's memory with it.
    scheduler_enabled: bool = False
    scheduler_tick_seconds: int = 60
    job_timeout_minutes: int = 180
    # Backups (pg_dump custom format + object-store archive) and the periodic restore test. 0 disables a job.
    backup_dir: Path = REPO_ROOT / "data" / "backups"
    backup_keep: int = 3
    backup_interval_days: int = 7
    restore_test_interval_days: int = 30
    watch_interval_hours: int = 24
    # Source lag: a dataset is "late" after its expected cadence and "overdue" after this multiple of it.
    source_overdue_factor: float = 2.0

    # Outgoing email (account confirmation, invitations, password resets, data-request receipts and deliveries).
    # Unset host = "not configured": the console says so and offers fallbacks (copyable invitation links,
    # downloadable files); nothing fails.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = Field(default="", repr=False)
    smtp_from: str = ""  # e.g. "ECA Food Security Hub <no-reply@example.org>"
    smtp_starttls: bool = True
    smtp_ssl: bool = False  # implicit TLS (port 465) instead of STARTTLS
    smtp_timeout_seconds: float = 20.0
    # Accounts: confirmation link lifetime, invitation lifetime, password-reset lifetime.
    email_verification_hours: int = 48
    invitation_days: int = 14
    password_reset_minutes: int = 30
    # Public API keys: requests per clock hour when a key has no limit of its own (never "unlimited").
    api_key_default_rate_per_hour: int = 1000
    # Monitor: the running release (defaults to the host's commit variable) and a commit-link prefix such as
    # https://github.com/<owner>/<repo>/commit/ (no link when blank).
    release_sha: str = ""
    commit_url_base: str = ""

    # A JSON list (["https://a", "https://b"]) or a comma-separated list (https://a, https://b).
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    # Optional regex for extra allowed origins, e.g. Vercel preview deployments:
    # ^https://food-security-hub(-[a-z0-9-]+)?\.vercel\.app$
    cors_origin_regex: str = ""
    # Public web address used in feed links; defaults to the first https CORS origin.
    public_web_url: str = ""

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _origin_list(cls, v):
        if isinstance(v, str):
            s = v.strip()
            items = json.loads(s) if s.startswith("[") else s.split(",")
            return [str(o).strip().strip('"').rstrip("/") for o in items if str(o).strip()]
        return v

    @field_validator("database_url", mode="after")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        # Hosted providers (Render, Heroku-style) hand out postgres:// or postgresql:// URLs.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @field_validator("object_store_dir", "http_cache_dir", "backup_dir", mode="after")
    @classmethod
    def _absolute(cls, v: Path) -> Path:
        return v if v.is_absolute() else (REPO_ROOT / v).resolve()

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    @property
    def mail_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    @property
    def running_sha(self) -> str:
        import os
        return (self.release_sha or os.environ.get("RENDER_GIT_COMMIT") or "")[:40]

    def require_secret(self) -> str:
        if not self.secret_key or self.secret_key == "change-me-in-every-environment":
            if self.is_production:
                raise RuntimeError("FSH_SECRET_KEY must be set in production")
            return "development-only-insecure-key"
        return self.secret_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
