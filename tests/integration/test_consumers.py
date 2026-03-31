"""
tests/integration/test_consumers.py
------------------------------------
Integration tests for downstream consumers using respx to mock
the Upstream API HTTP calls.  No real network calls are made.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pandas as pd
import pytest
import respx
import httpx


# ── Shared fixtures ────────────────────────────────────────────────────────────

UPSTREAM_BASE = "http://localhost:8000"

MOCK_TXN = {
    "transaction_id": "T001",
    "transaction_datetime": "2024-01-15T10:30:00Z",
    "transaction_date": "2024-01-15",
    "transaction_type": "DEBIT",
    "status": "SETTLED",
    "amount_usd": "5000.00",
    "currency_code": "USD",
    "fx_rate": "1.0",
    "source_account_id": "ACC001",
    "target_account_id": None,
    "counterparty_id": "CPT001",
    "branch_id": "BR01",
    "customer_token": "tok_000001",
    "card_number": "************1234",
    "is_high_value": False,
    "is_cross_border": False,
    "is_ctr_eligible": False,
    "fraud_risk_tier": "LOW",
    "amount_bucket": "MEDIUM",
    "risk_flags": "",
    "day_of_week_label": "Monday",
    "is_weekend": False,
    "process_date": "2024-01-15",
}

MOCK_PAGINATED_TXN = {
    "data": [MOCK_TXN],
    "meta": {"page": 1, "page_size": 500, "total_records": 1, "total_pages": 1},
}

MOCK_RISK_SCORE = {
    "customer_token": "tok_000001",
    "score_type": "AML",
    "score_value": "65.0",
    "score_tier": "MEDIUM",
    "score_date": "2024-01-15",
    "trend": "STABLE",
}

MOCK_AML_ALERT = {
    "alert_id": "A001",
    "transaction_id": "T001",
    "customer_token": "tok_000001",
    "transaction_amount_usd": "15000.00",
    "transaction_datetime": "2024-01-15T10:30:00Z",
    "aml_score": 75,
    "aml_risk_tier": "HIGH",
    "fraud_score": 40,
    "structuring_flag": False,
    "rapid_round_trips": True,
    "sanctioned_country": False,
    "is_cross_border": True,
    "counterparty_country": "MX",
    "alert_status": "OPEN",
    "score_explanation": "Round-trip transfers observed",
    "created_at": "2024-01-15T11:00:00Z",
}


# ── UpstreamClient tests ───────────────────────────────────────────────────────

class TestUpstreamClient:

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_transactions_single_page(self):
        respx.get(f"{UPSTREAM_BASE}/v1/transactions").mock(
            return_value=httpx.Response(200, json=MOCK_PAGINATED_TXN)
        )
        with patch("src.config.settings.Settings.upstream_api_url", UPSTREAM_BASE):
            from src.utils.upstream_client import UpstreamClient
            client = UpstreamClient()
            results = await client.get_transactions(start_date="2024-01-15", end_date="2024-01-15")
        assert len(results) == 1
        assert results[0]["transaction_id"] == "T001"

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_transactions_multi_page(self):
        """Verify autopagination follows total_pages correctly."""
        page1 = {
            "data": [MOCK_TXN],
            "meta": {"page": 1, "page_size": 1, "total_records": 2, "total_pages": 2},
        }
        txn2 = {**MOCK_TXN, "transaction_id": "T002"}
        page2 = {
            "data": [txn2],
            "meta": {"page": 2, "page_size": 1, "total_records": 2, "total_pages": 2},
        }
        route = respx.get(f"{UPSTREAM_BASE}/v1/transactions")
        route.side_effect = [
            httpx.Response(200, json=page1),
            httpx.Response(200, json=page2),
        ]
        with patch("src.config.settings.Settings.upstream_api_url", UPSTREAM_BASE):
            from src.utils.upstream_client import UpstreamClient
            client = UpstreamClient()
            results = await client.get_transactions()
        assert len(results) == 2
        assert {r["transaction_id"] for r in results} == {"T001", "T002"}

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_transaction_single(self):
        respx.get(f"{UPSTREAM_BASE}/v1/transactions/T001").mock(
            return_value=httpx.Response(200, json={"data": MOCK_TXN})
        )
        with patch("src.config.settings.Settings.upstream_api_url", UPSTREAM_BASE):
            from src.utils.upstream_client import UpstreamClient
            client = UpstreamClient()
            result = await client.get_transaction("T001")
        assert result is not None
        assert result["transaction_id"] == "T001"

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_transaction_404_returns_none(self):
        respx.get(f"{UPSTREAM_BASE}/v1/transactions/MISSING").mock(
            return_value=httpx.Response(404, json={"detail": "Not found"})
        )
        with patch("src.config.settings.Settings.upstream_api_url", UPSTREAM_BASE):
            from src.utils.upstream_client import UpstreamClient
            client = UpstreamClient()
            result = await client.get_transaction("MISSING")
        assert result is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_risk_scores(self):
        respx.get(f"{UPSTREAM_BASE}/v1/risk/scores").mock(
            return_value=httpx.Response(200, json={
                "data": [MOCK_RISK_SCORE],
                "meta": {"page": 1, "page_size": 500, "total_records": 1, "total_pages": 1},
            })
        )
        with patch("src.config.settings.Settings.upstream_api_url", UPSTREAM_BASE):
            from src.utils.upstream_client import UpstreamClient
            client = UpstreamClient()
            results = await client.get_risk_scores(score_date="2024-01-15")
        assert len(results) == 1
        assert results[0]["score_type"] == "AML"

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_aml_alerts(self):
        respx.get(f"{UPSTREAM_BASE}/v1/risk/alerts/aml").mock(
            return_value=httpx.Response(200, json={
                "data": [MOCK_AML_ALERT],
                "meta": {"page": 1, "page_size": 500, "total_records": 1, "total_pages": 1},
            })
        )
        with patch("src.config.settings.Settings.upstream_api_url", UPSTREAM_BASE):
            from src.utils.upstream_client import UpstreamClient
            client = UpstreamClient()
            results = await client.get_aml_alerts(alert_status="OPEN")
        assert len(results) == 1
        assert results[0]["aml_score"] == 75


# ── TransactionConsumer tests ─────────────────────────────────────────────────

class TestTransactionConsumer:

    @pytest.mark.asyncio
    async def test_ingest_processes_and_writes(self):
        mock_records = [MOCK_TXN]

        with (
            patch(
                "src.consumers.transaction_consumer.get_upstream_client"
            ) as mock_client_factory,
            patch(
                "src.consumers.transaction_consumer.TransactionRepository"
            ) as mock_repo_cls,
        ):
            mock_client = AsyncMock()
            mock_client.get_transactions.return_value = mock_records
            mock_client_factory.return_value = mock_client

            mock_repo = AsyncMock()
            mock_repo.upsert_many.return_value = 1
            mock_repo_cls.return_value = mock_repo

            from src.consumers.transaction_consumer import TransactionConsumer
            written = await TransactionConsumer().ingest(
                start_date="2024-01-15", end_date="2024-01-15"
            )

        assert written == 1
        mock_repo.upsert_many.assert_called_once()
        call_args = mock_repo.upsert_many.call_args[0][0]
        assert isinstance(call_args, pd.DataFrame)
        assert len(call_args) == 1

    @pytest.mark.asyncio
    async def test_ingest_returns_zero_when_no_records(self):
        with patch("src.consumers.transaction_consumer.get_upstream_client") as mock_cf:
            mock_client = AsyncMock()
            mock_client.get_transactions.return_value = []
            mock_cf.return_value = mock_client
            from src.consumers.transaction_consumer import TransactionConsumer
            written = await TransactionConsumer().ingest()
        assert written == 0


# ── RiskConsumer tests ─────────────────────────────────────────────────────────

class TestRiskConsumer:

    @pytest.mark.asyncio
    async def test_ingest_risk_scores_produces_summaries(self):
        mock_scores = [
            {"customer_token": "tok_1", "score_type": "AML",    "score_value": 70.0, "score_date": "2024-01-15"},
            {"customer_token": "tok_1", "score_type": "CREDIT", "score_value": 700.0, "score_date": "2024-01-15"},
            {"customer_token": "tok_1", "score_type": "FRAUD",  "score_value": 45.0, "score_date": "2024-01-15"},
        ]
        mock_alerts = [MOCK_AML_ALERT]

        with (
            patch("src.consumers.risk_consumer.get_upstream_client") as mock_cf,
            patch("src.consumers.risk_consumer.RiskRepository") as mock_repo_cls,
        ):
            mock_client = AsyncMock()
            mock_client.get_risk_scores.return_value = mock_scores
            mock_client.get_aml_alerts.return_value = mock_alerts
            mock_cf.return_value = mock_client

            mock_repo = AsyncMock()
            mock_repo.upsert_risk_summaries.return_value = 1
            mock_repo_cls.return_value = mock_repo

            from src.consumers.risk_consumer import RiskConsumer
            written = await RiskConsumer().ingest_risk_scores()

        assert written == 1
        call_df = mock_repo.upsert_risk_summaries.call_args[0][0]
        assert isinstance(call_df, pd.DataFrame)
        assert "composite_risk_score" in call_df.columns
        assert "recommended_action" in call_df.columns


# ── ComplianceConsumer tests ──────────────────────────────────────────────────

class TestComplianceConsumer:

    @pytest.mark.asyncio
    async def test_ingest_builds_dashboard(self):
        mock_ctr = [{
            "filing_reference": "CTR-001", "customer_token": "tok_1",
            "total_cash_usd": "12000", "filing_status": "PENDING",
            "full_name": "Test User", "branch_id": "BR01",
            "report_date": "2024-01-15",
        }]
        mock_sar = []
        mock_alerts = [MOCK_AML_ALERT]

        with (
            patch("src.consumers.compliance_consumer.get_upstream_client") as mock_cf,
            patch("src.consumers.compliance_consumer.ComplianceRepository") as mock_repo_cls,
        ):
            mock_client = AsyncMock()
            mock_client.get_ctr_reports.return_value = mock_ctr
            mock_client.get_sar_candidates.return_value = mock_sar
            mock_client.get_aml_alerts.return_value = mock_alerts
            mock_cf.return_value = mock_client

            mock_repo = AsyncMock()
            mock_repo.upsert_compliance_dashboard.return_value = 1
            mock_repo_cls.return_value = mock_repo

            from src.consumers.compliance_consumer import ComplianceConsumer
            written = await ComplianceConsumer().ingest_compliance_data()

        assert written == 1
        call_df = mock_repo.upsert_compliance_dashboard.call_args[0][0]
        assert isinstance(call_df, pd.DataFrame)
        assert "compliance_score" in call_df.columns
        assert call_df["ctr_total"].iloc[0] == 1
