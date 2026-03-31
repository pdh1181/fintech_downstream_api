"""
tests/integration/test_api_routes.py
--------------------------------------
Integration tests for the Downstream API endpoints using TestClient
with mocked DB sessions (no real PostgreSQL needed).
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    """Create a test client with DB and scheduler patched out."""
    with (
        patch("src.utils.scheduler.register_jobs"),
        patch("src.utils.scheduler.scheduler"),
        patch("src.consumers.stream_consumer.start_all_stream_listeners", new_callable=AsyncMock),
        patch("src.utils.db.get_session"),
    ):
        from src.api.main import create_app
        app = create_app()
        with TestClient(app, raise_server_exceptions=False) as c:
            yield c


# ── Health ────────────────────────────────────────────────────────────────────

class TestDownstreamHealth:

    def test_ready_returns_200(self, client):
        resp = client.get("/ready")
        assert resp.status_code == 200
        assert resp.json()["ready"] is True

    def test_health_endpoint_exists(self, client):
        with patch("src.api.routers.health.get_session"), \
             patch("src.api.routers.health.get_upstream_client"):
            resp = client.get("/health")
            # Health may be degraded in test but should return a response
            assert resp.status_code in (200, 503)


# ── Portfolio ─────────────────────────────────────────────────────────────────

class TestPortfolioEndpoints:

    def _mock_positions(self):
        return [MagicMock(
            id=1, customer_token="tok_000001", position_date=date.today(),
            wealth_segment="PREMIER", clv_tier="GOLD",
            total_assets_usd=Decimal("150000"), total_liabilities_usd=Decimal("0"),
            net_position_usd=Decimal("150000"), product_count=3,
            concentration_risk_pct=Decimal("33.33"), var_95_usd=Decimal("2500"),
            monthly_txn_volume_usd=Decimal("10000"), avg_txn_usd=Decimal("500"),
            portfolio_tier="TIER_2", rebalance_recommended=False,
            created_at=datetime.now(), updated_at=datetime.now(),
        )]

    def test_list_portfolio_positions(self, client):
        with patch("src.api.routers.portfolio.get_session") as mock_session:
            mock_execute = AsyncMock()
            mock_execute.scalars.return_value.all.return_value = self._mock_positions()
            mock_ctx = AsyncMock()
            mock_ctx.__aenter__ = AsyncMock(return_value=mock_ctx)
            mock_ctx.__aexit__ = AsyncMock(return_value=None)
            mock_ctx.execute = AsyncMock(return_value=mock_execute)
            mock_session.return_value = mock_ctx
            resp = client.get("/v1/portfolio")
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body

    def test_portfolio_page_size_validation(self, client):
        resp = client.get("/v1/portfolio?page_size=9999")
        assert resp.status_code == 422


# ── Risk Summary ──────────────────────────────────────────────────────────────

class TestRiskSummaryEndpoints:

    def _mock_risk_row(self):
        return MagicMock(
            id=1, customer_token="tok_000001", snapshot_date=date.today(),
            credit_score=Decimal("720"), credit_tier="LOW_RISK",
            aml_score=Decimal("30"), aml_tier="LOW",
            fraud_score=Decimal("20"), fraud_tier="LOW",
            composite_risk_score=Decimal("25"), composite_risk_tier="LOW",
            open_alert_count=0, structuring_flag_count=0,
            sanctioned_country_flag=False, requires_edd=False,
            credit_trend="STABLE", aml_trend="STABLE",
            recommended_action="ROUTINE_MONITORING",
            next_review_date=date.today(),
            created_at=datetime.now(), updated_at=datetime.now(),
        )

    def test_list_risk_summaries(self, client):
        with patch("src.api.routers.risk_summary.get_session") as mock_session:
            mock_execute = AsyncMock()
            mock_execute.scalars.return_value.all.return_value = [self._mock_risk_row()]
            mock_ctx = AsyncMock()
            mock_ctx.__aenter__ = AsyncMock(return_value=mock_ctx)
            mock_ctx.__aexit__ = AsyncMock(return_value=None)
            mock_ctx.execute = AsyncMock(return_value=mock_execute)
            mock_session.return_value = mock_ctx
            resp = client.get("/v1/risk")
        assert resp.status_code == 200
        assert "data" in resp.json()

    def test_filter_by_risk_tier(self, client):
        with patch("src.api.routers.risk_summary.get_session") as mock_session:
            mock_execute = AsyncMock()
            mock_execute.scalars.return_value.all.return_value = []
            mock_ctx = AsyncMock()
            mock_ctx.__aenter__ = AsyncMock(return_value=mock_ctx)
            mock_ctx.__aexit__ = AsyncMock(return_value=None)
            mock_ctx.execute = AsyncMock(return_value=mock_execute)
            mock_session.return_value = mock_ctx
            resp = client.get("/v1/risk?composite_risk_tier=HIGH")
        assert resp.status_code == 200


# ── Compliance Dashboard ──────────────────────────────────────────────────────

class TestComplianceDashboardEndpoints:

    def _mock_dashboard(self):
        return MagicMock(
            id=1, report_date=date.today(),
            ctr_total=5, ctr_pending=3, ctr_filed=2,
            ctr_total_amount_usd=Decimal("75000"),
            sar_total=2, sar_critical=1, sar_high=1, sar_past_deadline=0,
            aml_open_alerts=10, aml_high_severity=3, aml_escalated=1,
            structuring_cases=2, sanctioned_country_hits=0,
            compliance_score=Decimal("82.5"),
            created_at=datetime.now(), updated_at=datetime.now(),
        )

    def test_get_compliance_dashboard(self, client):
        with patch("src.api.routers.compliance_dashboard.get_session") as mock_session:
            mock_execute = AsyncMock()
            mock_execute.scalar_one_or_none.return_value = self._mock_dashboard()
            mock_ctx = AsyncMock()
            mock_ctx.__aenter__ = AsyncMock(return_value=mock_ctx)
            mock_ctx.__aexit__ = AsyncMock(return_value=None)
            mock_ctx.execute = AsyncMock(return_value=mock_execute)
            mock_session.return_value = mock_ctx
            resp = client.get("/v1/compliance/dashboard")
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body

    def test_compliance_dashboard_404_when_empty(self, client):
        with patch("src.api.routers.compliance_dashboard.get_session") as mock_session:
            mock_execute = AsyncMock()
            mock_execute.scalar_one_or_none.return_value = None
            mock_ctx = AsyncMock()
            mock_ctx.__aenter__ = AsyncMock(return_value=mock_ctx)
            mock_ctx.__aexit__ = AsyncMock(return_value=None)
            mock_ctx.execute = AsyncMock(return_value=mock_execute)
            mock_session.return_value = mock_ctx
            resp = client.get("/v1/compliance/dashboard?report_date=1900-01-01")
        assert resp.status_code == 404


# ── Executive Summary ─────────────────────────────────────────────────────────

class TestExecutiveEndpoints:

    def _mock_summary(self):
        return MagicMock(
            id=1, summary_date=date.today(),
            total_txn_count=1500, total_txn_volume_usd=Decimal("7500000"),
            total_revenue_usd=Decimal("22500"), avg_txn_usd=Decimal("5000"),
            high_value_txn_count=45, cross_border_txn_count=120,
            active_customers=850, new_high_risk_customers=3,
            aml_alert_count=12, ctr_filings_due=5, sar_filings_due=2,
            portfolio_growth_pct=Decimal("1.2350"),
            top_branch_id="BR01", top_segment="COMMERCIAL",
            risk_composite_avg=Decimal("32.5"),
            created_at=datetime.now(), updated_at=datetime.now(),
        )

    def test_get_executive_summary(self, client):
        with patch("src.api.routers.executive.get_session") as mock_session:
            mock_execute = AsyncMock()
            mock_execute.scalar_one_or_none.return_value = self._mock_summary()
            mock_ctx = AsyncMock()
            mock_ctx.__aenter__ = AsyncMock(return_value=mock_ctx)
            mock_ctx.__aexit__ = AsyncMock(return_value=None)
            mock_ctx.execute = AsyncMock(return_value=mock_execute)
            mock_session.return_value = mock_ctx
            resp = client.get("/v1/executive/summary")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert "total_txn_count" in data
        assert "total_revenue_usd" in data

    def test_executive_summary_404_when_empty(self, client):
        with patch("src.api.routers.executive.get_session") as mock_session:
            mock_execute = AsyncMock()
            mock_execute.scalar_one_or_none.return_value = None
            mock_ctx = AsyncMock()
            mock_ctx.__aenter__ = AsyncMock(return_value=mock_ctx)
            mock_ctx.__aexit__ = AsyncMock(return_value=None)
            mock_ctx.execute = AsyncMock(return_value=mock_execute)
            mock_session.return_value = mock_ctx
            resp = client.get("/v1/executive/summary")
        assert resp.status_code == 404
