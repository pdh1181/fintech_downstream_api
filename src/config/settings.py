"""
settings.py  –  Downstream API configuration.
"""
from __future__ import annotations
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # ── App ────────────────────────────────────────────────────────────
    app_name: str = "fintech-downstream-api"
    app_version: str = "1.0.0"
    app_env: str = Field("dev", env="APP_ENV")
    debug: bool = Field(False, env="DEBUG")
    log_level: str = Field("INFO", env="LOG_LEVEL")

    # ── Server ──────────────────────────────────────────────────────────
    host: str = Field("0.0.0.0", env="HOST")
    port: int = Field(8001, env="PORT")

    # ── Upstream API ────────────────────────────────────────────────────
    upstream_api_url: str = Field("http://localhost:8000", env="UPSTREAM_API_URL")
    upstream_api_key: str = Field("dev-key-replace-me", env="UPSTREAM_API_KEY")
    upstream_timeout_seconds: int = Field(30, env="UPSTREAM_TIMEOUT_SECONDS")
    upstream_max_retries: int = Field(3, env="UPSTREAM_MAX_RETRIES")
    upstream_page_size: int = Field(500, env="UPSTREAM_PAGE_SIZE")

    # ── Downstream DB (PostgreSQL) ──────────────────────────────────────
    database_url: str = Field(
        "postgresql+asyncpg://fintech:fintech@localhost:5432/downstream_db",
        env="DATABASE_URL",
    )
    db_pool_size: int = Field(10, env="DB_POOL_SIZE")
    db_max_overflow: int = Field(20, env="DB_MAX_OVERFLOW")

    # ── Redis ───────────────────────────────────────────────────────────
    redis_url: str = Field("redis://localhost:6379/1", env="REDIS_URL")

    # ── Scheduler ───────────────────────────────────────────────────────
    transaction_poll_interval_minutes: int = Field(5, env="TXN_POLL_INTERVAL_MINUTES")
    risk_poll_interval_minutes: int = Field(15, env="RISK_POLL_INTERVAL_MINUTES")
    alert_poll_interval_minutes: int = Field(5, env="ALERT_POLL_INTERVAL_MINUTES")

    # ── Business thresholds ─────────────────────────────────────────────
    portfolio_concentration_limit: float = Field(0.25, env="PORTFOLIO_CONCENTRATION_LIMIT")
    var_confidence_level: float = Field(0.95, env="VAR_CONFIDENCE_LEVEL")
    executive_summary_hour_utc: int = Field(7, env="EXECUTIVE_SUMMARY_HOUR_UTC")

    class Config:
        env_file = ".env"
        case_sensitive = False


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
