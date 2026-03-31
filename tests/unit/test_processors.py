"""
tests/unit/test_processors.py
------------------------------
Unit tests for all downstream processor transformation functions.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from src.processors.portfolio_processor import (
    add_margin_contribution,
    add_portfolio_segment,
    add_revenue_category,
    build_branch_pnl,
    build_portfolio_positions,
    enrich_with_portfolio_context,
    segment_revenue_by_product,
)
from src.processors.risk_aggregator import (
    add_composite_risk_score,
    add_next_review_date,
    add_recommended_action,
    add_risk_tier_labels,
    aggregate_alert_signals,
    aggregate_customer_risk,
    pivot_risk_scores,
)
from src.processors.compliance_processor import (
    add_alert_priority,
    add_due_date,
    add_initial_status,
    add_routing_reason,
    assign_routing_team,
    build_compliance_dashboard,
    compute_compliance_score,
    route_aml_alerts,
)
from src.processors.executive_processor import (
    build_executive_summary,
    compute_avg_risk,
    compute_revenue,
    compute_top_branch,
    compute_top_segment,
    compute_txn_metrics,
    fill_defaults,
)


# ─────────────────────────────────────────────────────────────────────────────
# Portfolio Processor
# ─────────────────────────────────────────────────────────────────────────────

class TestPortfolioProcessor:

    def _txn_df(self, **overrides) -> pd.DataFrame:
        base = {
            "transaction_id": ["T001"],
            "transaction_type": ["DEBIT"],
            "amount_usd": [5_000.0],
            "source_account_type": ["CHECKING"],
            "branch_id": ["BR01"],
            "customer_token": ["cust1"],
            "is_weekend": [False],
            "is_high_value": [False],
            "is_cross_border": [False],
        }
        base.update(overrides)
        return pd.DataFrame(base)

    def test_add_revenue_category_debit(self):
        df = pd.DataFrame({"transaction_type": ["DEBIT"]})
        assert add_revenue_category(df)["revenue_category"].iloc[0] == "PAYMENT_PROCESSING"

    def test_add_revenue_category_interest(self):
        df = pd.DataFrame({"transaction_type": ["INTEREST"]})
        assert add_revenue_category(df)["revenue_category"].iloc[0] == "NET_INTEREST_INCOME"

    def test_add_revenue_category_refund_negative_margin(self):
        df = pd.DataFrame({"transaction_type": ["REFUND"], "amount_usd": [200.0]})
        df = add_revenue_category(df)
        df = add_margin_contribution(df)
        assert df["margin_contribution_usd"].iloc[0] < 0

    def test_add_margin_contribution_standard(self):
        df = pd.DataFrame({"transaction_type": ["CREDIT"], "amount_usd": [10_000.0]})
        result = add_margin_contribution(df)
        assert abs(result["margin_contribution_usd"].iloc[0] - 30.0) < 0.01  # 30 bps

    def test_add_portfolio_segment_wealth_management(self):
        df = pd.DataFrame({
            "transaction_type": ["DEBIT"],
            "source_account_type": ["INVESTMENT"],
            "amount_usd": [500_000.0],
        })
        result = add_portfolio_segment(df)
        assert result["portfolio_segment"].iloc[0] == "WEALTH_MANAGEMENT"

    def test_add_portfolio_segment_cards(self):
        df = pd.DataFrame({
            "transaction_type": ["DEBIT"],
            "source_account_type": ["CREDIT_CARD"],
            "amount_usd": [200.0],
        })
        assert add_portfolio_segment(df)["portfolio_segment"].iloc[0] == "CARDS"

    def test_add_portfolio_segment_lending(self):
        df = pd.DataFrame({
            "transaction_type": ["DEBIT"],
            "source_account_type": ["MORTGAGE"],
            "amount_usd": [2_000.0],
        })
        assert add_portfolio_segment(df)["portfolio_segment"].iloc[0] == "LENDING"

    def test_enrich_pipeline_adds_all_columns(self):
        df = self._txn_df()
        result = enrich_with_portfolio_context(df)
        assert "revenue_category" in result.columns
        assert "margin_contribution_usd" in result.columns
        assert "portfolio_segment" in result.columns
        assert "premium_processing" in result.columns

    def test_build_portfolio_positions_returns_correct_columns(self):
        cust_df = pd.DataFrame([{
            "customer_token": "cust1",
            "wealth_segment": "PREMIER",
            "clv_tier": "GOLD",
            "total_balance_usd": 150_000.0,
            "total_accounts": 3,
            "product_diversity": 3,
            "txn_volume_usd_12m": 120_000.0,
            "avg_txn_usd_12m": 1_000.0,
        }])
        result = build_portfolio_positions(cust_df)
        assert "portfolio_tier" in result.columns
        assert "concentration_risk_pct" in result.columns
        assert result["portfolio_tier"].iloc[0] == "TIER_2"

    def test_build_portfolio_positions_concentration_risk(self):
        """Single product → 100% concentration risk → rebalance recommended."""
        cust_df = pd.DataFrame([{
            "customer_token": "cust2",
            "wealth_segment": "RETAIL",
            "total_balance_usd": 10_000.0,
            "total_accounts": 1,
            "product_diversity": 1,
            "txn_volume_usd_12m": 5_000.0,
            "avg_txn_usd_12m": 500.0,
        }])
        result = build_portfolio_positions(cust_df)
        assert result["rebalance_recommended"].iloc[0] is True

    def test_build_branch_pnl_structure(self):
        df = self._txn_df()
        df = enrich_with_portfolio_context(df)
        result = build_branch_pnl(df)
        assert "branch_id" in result.columns
        assert "total_margin_usd" in result.columns

    def test_segment_revenue_by_product(self):
        df = pd.DataFrame({
            "portfolio_segment": ["RETAIL_BANKING", "CARDS", "RETAIL_BANKING"],
            "margin_contribution_usd": [30.0, 15.0, 25.0],
        })
        result = segment_revenue_by_product(df)
        retail_row = result[result["portfolio_segment"] == "RETAIL_BANKING"]
        assert float(retail_row["total_margin_usd"].iloc[0]) == pytest.approx(55.0)


# ─────────────────────────────────────────────────────────────────────────────
# Risk Aggregator
# ─────────────────────────────────────────────────────────────────────────────

class TestRiskAggregator:

    def _scores_df(self) -> pd.DataFrame:
        return pd.DataFrame([
            {"customer_token": "cust1", "score_type": "AML",    "score_value": 75.0},
            {"customer_token": "cust1", "score_type": "CREDIT", "score_value": 680.0},
            {"customer_token": "cust1", "score_type": "FRAUD",  "score_value": 55.0},
            {"customer_token": "cust2", "score_type": "AML",    "score_value": 20.0},
            {"customer_token": "cust2", "score_type": "CREDIT", "score_value": 750.0},
            {"customer_token": "cust2", "score_type": "FRAUD",  "score_value": 10.0},
        ])

    def test_pivot_risk_scores_wide_format(self):
        result = pivot_risk_scores(self._scores_df())
        assert "aml_score" in result.columns
        assert "credit_score" in result.columns
        assert "fraud_score" in result.columns
        assert len(result) == 2

    def test_add_risk_tier_labels_aml_high(self):
        df = pd.DataFrame([{"credit_score": 680, "aml_score": 75, "fraud_score": 55}])
        result = add_risk_tier_labels(df)
        assert result["aml_tier"].iloc[0] == "HIGH"
        assert result["credit_tier"].iloc[0] == "MEDIUM_RISK"

    def test_add_composite_risk_score_range(self):
        df = pd.DataFrame([{"credit_score": 500, "aml_score": 80, "fraud_score": 70}])
        result = add_composite_risk_score(df)
        score = result["composite_risk_score"].iloc[0]
        assert 0 <= score <= 100

    def test_add_composite_risk_tier_high(self):
        df = pd.DataFrame([{"credit_score": 400, "aml_score": 85, "fraud_score": 75}])
        result = add_composite_risk_score(df)
        assert result["composite_risk_tier"].iloc[0] == "HIGH"

    def test_aggregate_alert_signals(self):
        alerts = pd.DataFrame([
            {"customer_token": "cust1", "transaction_id": "T1", "structuring_flag": True,  "sanctioned_country": False},
            {"customer_token": "cust1", "transaction_id": "T2", "structuring_flag": True,  "sanctioned_country": True},
            {"customer_token": "cust2", "transaction_id": "T3", "structuring_flag": False, "sanctioned_country": False},
        ])
        result = aggregate_alert_signals(alerts)
        cust1 = result[result["customer_token"] == "cust1"].iloc[0]
        assert cust1["open_alert_count"] == 2
        assert cust1["structuring_flag_count"] == 2
        assert cust1["sanctioned_country_flag"] is True

    def test_add_recommended_action_escalate_sanctions(self):
        df = pd.DataFrame([{
            "composite_risk_tier": "HIGH",
            "open_alert_count": 1,
            "sanctioned_country_flag": True,
            "structuring_flag_count": 0,
        }])
        result = add_recommended_action(df)
        assert result["recommended_action"].iloc[0] == "ESCALATE_TO_SANCTIONS_TEAM"

    def test_add_recommended_action_sar_candidate(self):
        df = pd.DataFrame([{
            "composite_risk_tier": "HIGH",
            "open_alert_count": 2,
            "sanctioned_country_flag": False,
            "structuring_flag_count": 3,
        }])
        result = add_recommended_action(df)
        assert result["recommended_action"].iloc[0] == "FILE_SAR_CANDIDATE"

    def test_add_next_review_date_high(self):
        df = pd.DataFrame([{"composite_risk_tier": "HIGH"}])
        result = add_next_review_date(df)
        review = date.fromisoformat(result["next_review_date"].iloc[0])
        expected = date.today() + timedelta(days=30)
        assert review == expected

    def test_aggregate_customer_risk_end_to_end(self):
        scores_df = self._scores_df()
        alerts_df = pd.DataFrame([{
            "customer_token": "cust1",
            "transaction_id": "T1",
            "structuring_flag": True,
            "sanctioned_country": False,
        }])
        result = aggregate_customer_risk(scores_df, alerts_df)
        assert len(result) == 2
        cust1 = result[result["customer_token"] == "cust1"].iloc[0]
        assert cust1["aml_tier"] == "HIGH"
        assert "recommended_action" in result.columns


# ─────────────────────────────────────────────────────────────────────────────
# Compliance Processor
# ─────────────────────────────────────────────────────────────────────────────

class TestComplianceProcessor:

    def _alert_df(self) -> pd.DataFrame:
        return pd.DataFrame([
            {
                "transaction_id": "A001", "customer_token": "cust1",
                "aml_score": 85, "aml_risk_tier": "HIGH",
                "structuring_flag": False, "rapid_round_trips": False,
                "sanctioned_country": True, "is_cross_border": True,
            },
            {
                "transaction_id": "A002", "customer_token": "cust2",
                "aml_score": 60, "aml_risk_tier": "HIGH",
                "structuring_flag": True, "rapid_round_trips": False,
                "sanctioned_country": False, "is_cross_border": False,
            },
            {
                "transaction_id": "A003", "customer_token": "cust3",
                "aml_score": 35, "aml_risk_tier": "MEDIUM",
                "structuring_flag": False, "rapid_round_trips": False,
                "sanctioned_country": False, "is_cross_border": False,
            },
        ])

    def test_add_alert_priority_p1_sanctioned(self):
        df = pd.DataFrame([{"aml_score": 50, "sanctioned_country": True}])
        result = add_alert_priority(df)
        assert result["priority"].iloc[0] == "P1"

    def test_add_alert_priority_p1_high_score(self):
        df = pd.DataFrame([{"aml_score": 92, "sanctioned_country": False}])
        result = add_alert_priority(df)
        assert result["priority"].iloc[0] == "P1"

    def test_add_alert_priority_p3(self):
        df = pd.DataFrame([{"aml_score": 30, "sanctioned_country": False}])
        result = add_alert_priority(df)
        assert result["priority"].iloc[0] == "P3"

    def test_assign_routing_team_sanctions(self):
        df = pd.DataFrame([{
            "aml_score": 80, "sanctioned_country": True,
            "sar_typology": "SANCTIONS_EVASION", "priority": "P1",
        }])
        result = assign_routing_team(df)
        assert result["assigned_team"].iloc[0] == "SANCTIONS_TEAM"

    def test_assign_routing_team_structuring(self):
        df = pd.DataFrame([{
            "aml_score": 65, "sanctioned_country": False,
            "sar_typology": "STRUCTURING", "priority": "P1",
        }])
        result = assign_routing_team(df)
        assert result["assigned_team"].iloc[0] == "AML_INVESTIGATIONS"

    def test_add_routing_reason_includes_score(self):
        df = pd.DataFrame([{
            "aml_score": 75, "sanctioned_country": False,
            "structuring_flag": True, "rapid_round_trips": False,
        }])
        result = add_routing_reason(df)
        assert "75" in result["routing_reason"].iloc[0]
        assert "structuring" in result["routing_reason"].iloc[0].lower()

    def test_add_due_date_p1_is_tomorrow(self):
        df = pd.DataFrame([{"priority": "P1"}])
        result = add_due_date(df)
        due = date.fromisoformat(result["due_date"].iloc[0])
        assert due == date.today() + timedelta(days=1)

    def test_add_initial_status_p1_escalated(self):
        df = pd.DataFrame([{"priority": "P1"}])
        result = add_initial_status(df)
        assert result["status"].iloc[0] == "ESCALATED"

    def test_add_initial_status_p2_pending(self):
        df = pd.DataFrame([{"priority": "P2"}])
        result = add_initial_status(df)
        assert result["status"].iloc[0] == "PENDING_ASSIGNMENT"

    def test_route_aml_alerts_end_to_end(self):
        df = self._alert_df()
        result = route_aml_alerts(df)
        assert "assigned_team" in result.columns
        assert "priority" in result.columns
        assert "due_date" in result.columns
        assert "status" in result.columns
        # Sanctioned country alert → P1 / SANCTIONS_TEAM
        sanctions_row = result[result["alert_id"] == "A001"].iloc[0]
        assert sanctions_row["priority"] == "P1"

    def test_compute_compliance_score_penalty_for_alerts(self):
        metrics = {
            "aml_high_severity": 5,
            "sar_past_deadline": 2,
            "sanctioned_country_hits": 1,
            "structuring_cases": 3,
        }
        score = compute_compliance_score(metrics)
        assert score < 100
        assert score >= 0

    def test_build_compliance_dashboard_single_row(self):
        ctr_df = pd.DataFrame([{"filing_status": "PENDING", "total_cash_usd": 15_000}])
        sar_df = pd.DataFrame([{"deadline_urgency": "CRITICAL", "filing_deadline_30d": date.today() - timedelta(days=1)}])
        alert_df = pd.DataFrame([{"alert_status": "OPEN", "aml_risk_tier": "HIGH",
                                   "structuring_flag": False, "sanctioned_country": False}])
        result = build_compliance_dashboard(ctr_df, sar_df, alert_df, date.today().isoformat())
        assert len(result) == 1
        assert "compliance_score" in result.columns
        assert result["ctr_total"].iloc[0] == 1


# ─────────────────────────────────────────────────────────────────────────────
# Executive Processor
# ─────────────────────────────────────────────────────────────────────────────

class TestExecutiveProcessor:

    def _txn_df(self) -> pd.DataFrame:
        return pd.DataFrame([
            {"transaction_id": "T1", "amount_usd": 5_000, "is_high_value": False,
             "is_cross_border": False, "customer_token": "c1",
             "branch_id": "BR01", "portfolio_segment": "RETAIL_BANKING",
             "margin_contribution_usd": 15.0},
            {"transaction_id": "T2", "amount_usd": 50_000, "is_high_value": True,
             "is_cross_border": True, "customer_token": "c2",
             "branch_id": "BR01", "portfolio_segment": "COMMERCIAL",
             "margin_contribution_usd": 150.0},
        ])

    def test_compute_txn_metrics_counts(self):
        result = compute_txn_metrics(self._txn_df())
        assert result["total_txn_count"] == 2
        assert result["high_value_txn_count"] == 1
        assert result["cross_border_txn_count"] == 1
        assert result["active_customers"] == 2

    def test_compute_txn_metrics_volume(self):
        result = compute_txn_metrics(self._txn_df())
        assert result["total_txn_volume_usd"] == pytest.approx(55_000.0)

    def test_compute_revenue_sums_margin(self):
        result = compute_revenue(self._txn_df())
        assert result["total_revenue_usd"] == pytest.approx(165.0)

    def test_compute_top_branch(self):
        result = compute_top_branch(self._txn_df())
        assert result["top_branch_id"] == "BR01"

    def test_compute_top_segment(self):
        df = self._txn_df()
        # Add a 3rd RETAIL row to make RETAIL the top
        extra = df.iloc[0:1].copy()
        extra["portfolio_segment"] = "RETAIL_BANKING"
        df2 = pd.concat([df, extra], ignore_index=True)
        result = compute_top_segment(df2)
        assert result["top_segment"] == "RETAIL_BANKING"

    def test_compute_avg_risk(self):
        risk_df = pd.DataFrame([
            {"customer_token": "c1", "composite_risk_score": 40.0},
            {"customer_token": "c2", "composite_risk_score": 60.0},
        ])
        result = compute_avg_risk(risk_df)
        assert result["risk_composite_avg"] == pytest.approx(50.0)

    def test_fill_defaults_adds_missing_keys(self):
        result = fill_defaults({"total_txn_count": 5})
        assert "total_revenue_usd" in result
        assert result["aml_alert_count"] == 0

    def test_build_executive_summary_returns_single_row(self):
        result = build_executive_summary(
            txn_df=self._txn_df(),
            risk_df=pd.DataFrame([{"customer_token": "c1", "composite_risk_score": 45.0,
                                    "composite_risk_tier": "MEDIUM", "snapshot_date": date.today().isoformat()}]),
            compliance_df=pd.DataFrame([{"aml_open_alerts": 3, "ctr_pending": 1,
                                          "sar_critical": 0, "sar_high": 1}]),
            today_positions=pd.DataFrame([{"customer_token": "c1", "net_position_usd": 100_000}]),
            yesterday_positions=pd.DataFrame([{"customer_token": "c1", "net_position_usd": 95_000}]),
        )
        assert len(result) == 1
        assert result["total_txn_count"].iloc[0] == 2
        assert result["total_revenue_usd"].iloc[0] == pytest.approx(165.0)
