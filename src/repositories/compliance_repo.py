"""
compliance_repo.py  –  Upsert for ds.compliance_dashboard and ds.alert_routing.
"""
from __future__ import annotations
import structlog
import pandas as pd
from sqlalchemy.dialects.postgresql import insert
from src.models.db_models import AlertRouting, ComplianceDashboard
from src.utils.db import get_session

log = structlog.get_logger(__name__)


class ComplianceRepository:

    async def upsert_compliance_dashboard(self, df: pd.DataFrame) -> int:
        if df.empty:
            return 0
        records = df.where(pd.notna(df), None).to_dict("records")
        async with get_session() as session:
            stmt = insert(ComplianceDashboard).values(records)
            stmt = stmt.on_conflict_do_update(
                index_elements=["report_date"],
                set_={
                    c.name: stmt.excluded[c.name]
                    for c in ComplianceDashboard.__table__.columns
                    if c.name not in ("id", "report_date", "created_at")
                },
            )
            await session.execute(stmt)
        return len(records)

    async def upsert_alert_routing(self, df: pd.DataFrame) -> int:
        if df.empty:
            return 0
        records = df.where(pd.notna(df), None).to_dict("records")
        async with get_session() as session:
            stmt = insert(AlertRouting).values(records)
            stmt = stmt.on_conflict_do_update(
                index_elements=["alert_id"],
                set_={
                    c.name: stmt.excluded[c.name]
                    for c in AlertRouting.__table__.columns
                    if c.name not in ("id", "alert_id", "created_at")
                },
            )
            await session.execute(stmt)
        return len(records)
