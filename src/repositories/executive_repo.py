"""
executive_repo.py  –  Upsert for ds.executive_summary.
"""
from __future__ import annotations
import pandas as pd
import structlog
from sqlalchemy.dialects.postgresql import insert
from src.models.db_models import ExecutiveSummary
from src.utils.db import get_session

log = structlog.get_logger(__name__)


class ExecutiveRepository:

    async def upsert_executive_summary(self, df: pd.DataFrame) -> int:
        if df.empty:
            return 0
        records = df.where(pd.notna(df), None).to_dict("records")
        async with get_session() as session:
            stmt = insert(ExecutiveSummary).values(records)
            stmt = stmt.on_conflict_do_update(
                index_elements=["summary_date"],
                set_={
                    c.name: stmt.excluded[c.name]
                    for c in ExecutiveSummary.__table__.columns
                    if c.name not in ("id", "summary_date", "created_at")
                },
            )
            await session.execute(stmt)
        return len(records)
