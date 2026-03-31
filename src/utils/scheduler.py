"""
scheduler.py  –  APScheduler job definitions for all background ingestion tasks.
Jobs are registered on app startup and run in-process.
"""
from __future__ import annotations

import asyncio
from datetime import date

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from src.config.settings import get_settings

log = structlog.get_logger(__name__)
settings = get_settings()

scheduler = AsyncIOScheduler(timezone="UTC")


# ── Job definitions ───────────────────────────────────────────────────────────

async def _ingest_transactions() -> None:
    from src.consumers.transaction_consumer import TransactionConsumer
    today = date.today().isoformat()
    written = await TransactionConsumer().ingest(start_date=today, end_date=today)
    log.info("scheduled_txn_ingest", written=written)


async def _ingest_risk_scores() -> None:
    from src.consumers.risk_consumer import RiskConsumer
    written = await RiskConsumer().ingest_risk_scores()
    log.info("scheduled_risk_ingest", written=written)


async def _ingest_aml_alerts() -> None:
    from src.consumers.risk_consumer import RiskConsumer
    written = await RiskConsumer().ingest_aml_alerts()
    log.info("scheduled_alert_ingest", written=written)


async def _ingest_compliance() -> None:
    from src.consumers.compliance_consumer import ComplianceConsumer
    written = await ComplianceConsumer().ingest_compliance_data()
    log.info("scheduled_compliance_ingest", written=written)


async def _build_executive_summary() -> None:
    from src.consumers.transaction_consumer import TransactionConsumer
    from src.consumers.risk_consumer import RiskConsumer
    from src.consumers.compliance_consumer import ComplianceConsumer
    from src.processors.executive_processor import build_executive_summary
    from src.repositories.executive_repo import ExecutiveRepository
    import pandas as pd

    today = date.today().isoformat()
    txn_data = await TransactionConsumer().ingest(start_date=today)
    risk_data = await RiskConsumer().ingest_risk_scores()
    comp_data = await ComplianceConsumer().ingest_compliance_data()

    # Fetch cached DataFrames from DB for the processor
    summary_df = build_executive_summary(
        txn_df=pd.DataFrame(),     # Populated from DB in full impl
        risk_df=pd.DataFrame(),
        compliance_df=pd.DataFrame(),
        today_positions=pd.DataFrame(),
        yesterday_positions=None,
        summary_date=today,
    )
    written = await ExecutiveRepository().upsert_executive_summary(summary_df)
    log.info("scheduled_executive_summary", written=written)


# ── Register jobs ─────────────────────────────────────────────────────────────

def register_jobs() -> None:
    """Add all scheduled jobs to the scheduler instance."""
    # Poll transactions every N minutes
    scheduler.add_job(
        _ingest_transactions,
        trigger=IntervalTrigger(minutes=settings.transaction_poll_interval_minutes),
        id="ingest_transactions",
        replace_existing=True,
        misfire_grace_time=60,
    )

    # Poll risk scores every N minutes
    scheduler.add_job(
        _ingest_risk_scores,
        trigger=IntervalTrigger(minutes=settings.risk_poll_interval_minutes),
        id="ingest_risk_scores",
        replace_existing=True,
        misfire_grace_time=120,
    )

    # Poll AML alerts every N minutes
    scheduler.add_job(
        _ingest_aml_alerts,
        trigger=IntervalTrigger(minutes=settings.alert_poll_interval_minutes),
        id="ingest_aml_alerts",
        replace_existing=True,
        misfire_grace_time=60,
    )

    # Compliance dashboard: daily at 05:30 UTC
    scheduler.add_job(
        _ingest_compliance,
        trigger=CronTrigger(hour=5, minute=30, timezone="UTC"),
        id="ingest_compliance",
        replace_existing=True,
    )

    # Executive summary: daily at configured hour UTC
    scheduler.add_job(
        _build_executive_summary,
        trigger=CronTrigger(
            hour=settings.executive_summary_hour_utc, minute=0, timezone="UTC"
        ),
        id="executive_summary",
        replace_existing=True,
    )

    log.info("scheduler_jobs_registered", job_count=len(scheduler.get_jobs()))
