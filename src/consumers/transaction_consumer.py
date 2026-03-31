"""
transaction_consumer.py
-----------------------
Polls the Upstream API for new settled transactions,
applies downstream transformations, and writes to ds.transaction_enriched.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

import pandas as pd
import structlog

from src.processors.portfolio_processor import enrich_with_portfolio_context
from src.repositories.transaction_repo import TransactionRepository
from src.utils.upstream_client import get_upstream_client

log = structlog.get_logger(__name__)


class TransactionConsumer:

    def __init__(self) -> None:
        self.client = get_upstream_client()

    async def ingest(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> int:
        """
        Pull all settled transactions for the given date range from upstream,
        enrich them, and upsert into ds.transaction_enriched.
        Returns the number of records written.
        """
        if not start_date:
            start_date = (date.today() - timedelta(days=1)).isoformat()
        if not end_date:
            end_date = date.today().isoformat()

        log.info("transaction_ingest_start", start_date=start_date, end_date=end_date)

        raw = await self.client.get_transactions(
            start_date=start_date, end_date=end_date, status="SETTLED"
        )
        if not raw:
            log.info("transaction_ingest_no_records")
            return 0

        df = pd.DataFrame(raw)
        df = enrich_with_portfolio_context(df)

        repo = TransactionRepository()
        written = await repo.upsert_many(df)
        log.info("transaction_ingest_complete", written=written)
        return written
