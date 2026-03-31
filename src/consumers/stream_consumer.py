"""
stream_consumer.py
------------------
Long-running background tasks that connect to the Upstream API's
SSE streams and process events in real time as they arrive.
"""
from __future__ import annotations

import asyncio

import structlog

from src.utils.upstream_client import get_upstream_client

log = structlog.get_logger(__name__)


async def listen_transaction_stream() -> None:
    """
    Continuously listens to the upstream SSE transaction stream.
    Each new settled transaction is immediately enriched and upserted
    into ds.transaction_enriched — providing near-real-time latency
    without polling overhead.
    """
    import pandas as pd
    from src.processors.portfolio_processor import enrich_with_portfolio_context
    from src.repositories.transaction_repo import TransactionRepository

    client = get_upstream_client()
    repo = TransactionRepository()
    buffer: list[dict] = []
    BUFFER_SIZE = 20

    log.info("sse_transaction_listener_started")

    async for event in client.stream_transactions(poll_interval=10):
        event_type = event.get("event")
        if event_type != "transaction":
            continue

        payload = event.get("payload", {})
        buffer.append(payload)

        if len(buffer) >= BUFFER_SIZE:
            df = pd.DataFrame(buffer)
            df = enrich_with_portfolio_context(df)
            written = await repo.upsert_many(df)
            log.info("sse_batch_flushed", written=written)
            buffer.clear()


async def listen_aml_alert_stream() -> None:
    """
    Continuously listens to the upstream SSE AML alert stream.
    New HIGH-severity alerts are immediately routed to the correct
    compliance team and written to ds.alert_routing.
    """
    import pandas as pd
    from src.processors.compliance_processor import route_aml_alerts
    from src.repositories.compliance_repo import ComplianceRepository

    client = get_upstream_client()
    repo = ComplianceRepository()

    log.info("sse_alert_listener_started")

    async for event in client.stream_aml_alerts():
        event_type = event.get("event")
        if event_type != "aml_alert":
            continue

        payload = event.get("payload", {})
        log.info(
            "sse_alert_received",
            alert_id=payload.get("alert_id"),
            aml_score=payload.get("aml_score"),
        )
        df = pd.DataFrame([payload])
        routed_df = route_aml_alerts(df)
        await repo.upsert_alert_routing(routed_df)


async def start_all_stream_listeners() -> None:
    """Launch all SSE listeners as concurrent asyncio tasks."""
    await asyncio.gather(
        listen_transaction_stream(),
        listen_aml_alert_stream(),
        return_exceptions=True,
    )
