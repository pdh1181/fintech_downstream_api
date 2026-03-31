"""
compliance_consumer.py  –  Pulls CTR/SAR data from upstream for dashboard.
"""
from __future__ import annotations
from datetime import date, timedelta
from typing import Optional
import pandas as pd
import structlog
from src.processors.compliance_processor import build_compliance_dashboard
from src.repositories.compliance_repo import ComplianceRepository
from src.utils.upstream_client import get_upstream_client

log = structlog.get_logger(__name__)


class ComplianceConsumer:

    def __init__(self) -> None:
        self.client = get_upstream_client()

    async def ingest_compliance_data(
        self, report_date: Optional[str] = None
    ) -> int:
        if not report_date:
            report_date = date.today().isoformat()
        start = (date.fromisoformat(report_date) - timedelta(days=30)).isoformat()

        log.info("compliance_ingest_start", report_date=report_date)
        ctrs = await self.client.get_ctr_reports(start_date=start, end_date=report_date)
        sars = await self.client.get_sar_candidates()
        alerts = await self.client.get_aml_alerts(alert_status="OPEN")

        ctr_df = pd.DataFrame(ctrs) if ctrs else pd.DataFrame()
        sar_df = pd.DataFrame(sars) if sars else pd.DataFrame()
        alert_df = pd.DataFrame(alerts) if alerts else pd.DataFrame()

        dashboard_df = build_compliance_dashboard(ctr_df, sar_df, alert_df, report_date)
        repo = ComplianceRepository()
        written = await repo.upsert_compliance_dashboard(dashboard_df)
        log.info("compliance_ingest_complete", written=written)
        return written
