"""
risk_repo.py  –  Upsert logic for ds.customer_risk_summary and ds.portfolio_positions.
"""
from __future__ import annotations
import structlog
import pandas as pd
from sqlalchemy.dialects.postgresql import insert
from src.models.db_models import CustomerRiskSummary, PortfolioPosition
from src.utils.db import get_session

log = structlog.get_logger(__name__)


class RiskRepository:

    async def upsert_risk_summaries(self, df: pd.DataFrame) -> int:
        if df.empty:
            return 0
        records = df.where(pd.notna(df), None).to_dict("records")
        async with get_session() as session:
            stmt = insert(CustomerRiskSummary).values(records)
            stmt = stmt.on_conflict_do_update(
                index_elements=["customer_token"],
                set_={
                    c.name: stmt.excluded[c.name]
                    for c in CustomerRiskSummary.__table__.columns
                    if c.name not in ("id", "customer_token", "created_at")
                },
            )
            await session.execute(stmt)
        log.info("risk_summary_upsert", count=len(records))
        return len(records)

    async def upsert_portfolio_positions(self, df: pd.DataFrame) -> int:
        if df.empty:
            return 0
        records = df.where(pd.notna(df), None).to_dict("records")
        async with get_session() as session:
            stmt = insert(PortfolioPosition).values(records)
            stmt = stmt.on_conflict_do_update(
                index_elements=["customer_token", "position_date"],
                set_={
                    c.name: stmt.excluded[c.name]
                    for c in PortfolioPosition.__table__.columns
                    if c.name not in ("id", "customer_token", "position_date", "created_at")
                },
            )
            await session.execute(stmt)
        return len(records)
