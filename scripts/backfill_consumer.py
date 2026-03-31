"""
scripts/backfill_consumer.py
-----------------------------
One-shot backfill script that pulls historical data from the Upstream API
for a specified date range and populates all downstream tables.

Usage:
    python scripts/backfill_consumer.py --start 2024-01-01 --end 2024-01-31
    python scripts/backfill_consumer.py --start 2024-01-01 --end 2024-01-31 --jobs transactions,risk
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import date, timedelta


async def backfill_transactions(start_date: str, end_date: str) -> None:
    from src.consumers.transaction_consumer import TransactionConsumer
    print(f"[transactions] Backfilling {start_date} → {end_date}")
    consumer = TransactionConsumer()
    written = await consumer.ingest(start_date=start_date, end_date=end_date)
    print(f"[transactions] Written: {written}")


async def backfill_risk(score_date: str) -> None:
    from src.consumers.risk_consumer import RiskConsumer
    print(f"[risk] Backfilling {score_date}")
    consumer = RiskConsumer()
    written = await consumer.ingest_risk_scores(score_date=score_date)
    print(f"[risk] Written: {written}")


async def backfill_compliance(report_date: str) -> None:
    from src.consumers.compliance_consumer import ComplianceConsumer
    print(f"[compliance] Backfilling {report_date}")
    consumer = ComplianceConsumer()
    written = await consumer.ingest_compliance_data(report_date=report_date)
    print(f"[compliance] Written: {written}")


async def backfill_customers() -> None:
    from src.consumers.customer_consumer import CustomerConsumer
    print("[customers] Pulling all segments")
    consumer = CustomerConsumer()
    written = await consumer.ingest_all_segments()
    print(f"[customers] Written: {written}")


async def run_backfill(
    start: date,
    end: date,
    jobs: list[str],
) -> None:
    # Customers / risk scores are snapshots — only need to pull once
    if "customers" in jobs:
        await backfill_customers()

    # Risk scores: pull per-day
    if "risk" in jobs:
        current = start
        while current <= end:
            await backfill_risk(current.isoformat())
            current += timedelta(days=1)

    # Transactions: pull the full range in one call (service handles pagination)
    if "transactions" in jobs:
        await backfill_transactions(start.isoformat(), end.isoformat())

    # Compliance: pull per-day
    if "compliance" in jobs:
        current = start
        while current <= end:
            await backfill_compliance(current.isoformat())
            current += timedelta(days=1)

    print("\nBackfill complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Downstream historical backfill")
    parser.add_argument("--start", required=True, help="Start date YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="End date YYYY-MM-DD")
    parser.add_argument(
        "--jobs",
        default="transactions,risk,compliance,customers",
        help="Comma-separated list of jobs to run",
    )
    args = parser.parse_args()

    all_jobs = [j.strip() for j in args.jobs.split(",")]
    valid = {"transactions", "risk", "compliance", "customers"}
    invalid = set(all_jobs) - valid
    if invalid:
        print(f"Unknown jobs: {invalid}. Valid: {valid}", file=sys.stderr)
        sys.exit(1)

    asyncio.run(
        run_backfill(
            start=date.fromisoformat(args.start),
            end=date.fromisoformat(args.end),
            jobs=all_jobs,
        )
    )
