"""
routers/health.py  –  Health and readiness probes for the downstream API.
"""
from __future__ import annotations

from datetime import datetime, timezone

import structlog
from fastapi import APIRouter
from sqlalchemy import text

from src.config.settings import get_settings
from src.utils.db import get_session
from src.utils.upstream_client import get_upstream_client

router = APIRouter()
log = structlog.get_logger(__name__)


@router.get("/health", include_in_schema=False)
async def health():
    settings = get_settings()
    checks: dict = {}

    # ── Check downstream DB ───────────────────────────────────────────
    try:
        async with get_session() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:
        checks["database"] = f"error: {exc}"

    # ── Check upstream API reachability ───────────────────────────────
    try:
        client = get_upstream_client()
        await client._get("/health")
        checks["upstream_api"] = "ok"
    except Exception as exc:
        checks["upstream_api"] = f"error: {exc}"

    # ── Check scheduler ───────────────────────────────────────────────
    try:
        from src.utils.scheduler import scheduler
        checks["scheduler"] = "running" if scheduler.running else "stopped"
    except Exception as exc:
        checks["scheduler"] = f"error: {exc}"

    overall = "healthy" if all(v in ("ok", "running") for v in checks.values()) else "degraded"
    return {
        "status": overall,
        "version": settings.app_version,
        "environment": settings.app_env,
        "checks": checks,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/ready", include_in_schema=False)
async def ready():
    return {"ready": True}
