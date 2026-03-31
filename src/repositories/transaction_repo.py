"""
transaction_repo.py  –  Upsert logic for ds.transaction_enriched.
"""
from __future__ import annotations
import structlog
import pandas as pd
from sqlalchemy.dialects.postgresql import insert
from src.models.db_models import TransactionEnriched
from src.utils.db import get_session

log = structlog.get_logger(__name__)


class TransactionRepository:

    async def upsert_many(self, df: pd.DataFrame) -> int:
        if df.empty:
            return 0
        records = df.where(pd.notna(df), None).to_dict("records")
        async with get_session() as session:
            stmt = insert(TransactionEnriched).values(records)
            stmt = stmt.on_conflict_do_update(
                index_elements=["transaction_id"],
                set_={
                    c.name: stmt.excluded[c.name]
                    for c in TransactionEnriched.__table__.columns
                    if c.name not in ("id", "transaction_id", "ingested_at")
                },
            )
            await session.execute(stmt)
        log.info("transaction_upsert", count=len(records))
        return len(records)
