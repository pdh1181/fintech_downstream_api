"""
risk_consumer.py  –  Pulls risk scores and AML alerts from the Upstream API.
"""
from __future__ import annotations
from datetime import date
from typing import Optional
import pandas as pd
import structlog
from src.processors.risk_aggregator import aggregate_customer_risk
from src.repositories.risk_repo import RiskRepository
from src.utils.upstream_client import get_upstream_client

log = structlog.get_logger(__name__)


class RiskConsumer:

    def __init__(self) -> None:
        self.client = get_upstream_client()

    async def ingest_risk_scores(self, score_date: Optional[str] = None) -> int:
        if not score_date:
            score_date = date.today().isoformat()
        log.info("risk_score_ingest_start", score_date=score_date)

        scores = await self.client.get_risk_scores(score_date=score_date)
        alerts = await self.client.get_aml_alerts(
            alert_status="OPEN", start_date=score_date, end_date=score_date
        )
        if not scores and not alerts:
            return 0

        scores_df = pd.DataFrame(scores) if scores else pd.DataFrame()
        alerts_df = pd.DataFrame(alerts) if alerts else pd.DataFrame()

        summary_df = aggregate_customer_risk(scores_df, alerts_df)
        repo = RiskRepository()
        written = await repo.upsert_risk_summaries(summary_df)
        log.info("risk_score_ingest_complete", written=written)
        return written

    async def ingest_aml_alerts(self) -> int:
        log.info("aml_alert_ingest_start")
        alerts = await self.client.get_aml_alerts(alert_status="OPEN")
        if not alerts:
            return 0
        from src.repositories.compliance_repo import ComplianceRepository
        from src.processors.compliance_processor import route_aml_alerts
        df = pd.DataFrame(alerts)
        routed_df = route_aml_alerts(df)
        repo = ComplianceRepository()
        written = await repo.upsert_alert_routing(routed_df)
        log.info("aml_alert_ingest_complete", written=written)
        return written
