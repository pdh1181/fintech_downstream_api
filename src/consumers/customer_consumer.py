"""
customer_consumer.py  –  Pulls Customer 360 profiles from the Upstream API.
"""
from __future__ import annotations
import pandas as pd
import structlog
from src.utils.upstream_client import get_upstream_client

log = structlog.get_logger(__name__)

SEGMENTS = ["PRIVATE_BANKING", "PREMIER", "AFFLUENT", "RETAIL"]


class CustomerConsumer:

    def __init__(self) -> None:
        self.client = get_upstream_client()

    async def ingest_all_segments(self) -> int:
        """Pull all customers across every wealth segment."""
        all_records = []
        for segment in SEGMENTS:
            records = await self.client.get_customers_by_segment(segment)
            log.info("customer_segment_fetched", segment=segment, count=len(records))
            all_records.extend(records)

        if not all_records:
            return 0

        df = pd.DataFrame(all_records)
        # Portfolio processor needs the full profile — store in risk summary too
        from src.processors.portfolio_processor import build_portfolio_positions
        from src.repositories.risk_repo import RiskRepository
        portfolio_df = build_portfolio_positions(df)
        repo = RiskRepository()
        written = await repo.upsert_portfolio_positions(portfolio_df)
        log.info("customer_ingest_complete", written=written)
        return written
