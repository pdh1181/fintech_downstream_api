"""
executive_processor.py
----------------------
Builds the daily executive summary KPIs from all downstream
data sources: transactions, portfolio, risk, and compliance.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

import pandas as pd


# ── T-01  Compute headline transaction metrics ────────────────────────────────
def compute_txn_metrics(txn_df: pd.DataFrame) -> dict:
    if txn_df.empty:
        return {
            "total_txn_count": 0, "total_txn_volume_usd": 0.0,
            "avg_txn_usd": 0.0, "high_value_txn_count": 0,
            "cross_border_txn_count": 0, "active_customers": 0,
        }
    amount_col = "amount_usd" if "amount_usd" in txn_df.columns else "transaction_amount_usd"
    return {
        "total_txn_count": len(txn_df),
        "total_txn_volume_usd": float(
            pd.to_numeric(txn_df[amount_col], errors="coerce").sum()
        ),
        "avg_txn_usd": float(
            pd.to_numeric(txn_df[amount_col], errors="coerce").mean() or 0
        ),
        "high_value_txn_count": int(txn_df.get("is_high_value", pd.Series(False)).sum()),
        "cross_border_txn_count": int(txn_df.get("is_cross_border", pd.Series(False)).sum()),
        "active_customers": int(txn_df["customer_token"].nunique()) if "customer_token" in txn_df.columns else 0,
    }


# ── T-02  Compute total revenue from margin contributions ────────────────────
def compute_revenue(txn_df: pd.DataFrame) -> dict:
    if txn_df.empty or "margin_contribution_usd" not in txn_df.columns:
        return {"total_revenue_usd": 0.0}
    return {
        "total_revenue_usd": float(
            pd.to_numeric(txn_df["margin_contribution_usd"], errors="coerce").sum()
        )
    }


# ── T-03  Compute portfolio growth vs prior day ───────────────────────────────
def compute_portfolio_growth(
    today_positions: pd.DataFrame,
    yesterday_positions: Optional[pd.DataFrame],
) -> dict:
    if today_positions.empty:
        return {"portfolio_growth_pct": None}
    today_total = pd.to_numeric(today_positions.get("net_position_usd", 0), errors="coerce").sum()
    if yesterday_positions is None or yesterday_positions.empty:
        return {"portfolio_growth_pct": None}
    yesterday_total = pd.to_numeric(yesterday_positions.get("net_position_usd", 0), errors="coerce").sum()
    if yesterday_total == 0:
        return {"portfolio_growth_pct": None}
    growth = round((today_total - yesterday_total) / yesterday_total * 100, 4)
    return {"portfolio_growth_pct": float(growth)}


# ── T-04  Find top performing branch ─────────────────────────────────────────
def compute_top_branch(txn_df: pd.DataFrame) -> dict:
    if txn_df.empty or "branch_id" not in txn_df.columns:
        return {"top_branch_id": None}
    amount_col = "amount_usd" if "amount_usd" in txn_df.columns else "transaction_amount_usd"
    top = (
        txn_df.groupby("branch_id")[amount_col]
              .sum()
              .idxmax()
    )
    return {"top_branch_id": str(top)}


# ── T-05  Find top performing customer segment ────────────────────────────────
def compute_top_segment(txn_df: pd.DataFrame) -> dict:
    if txn_df.empty or "portfolio_segment" not in txn_df.columns:
        return {"top_segment": None}
    top = txn_df["portfolio_segment"].value_counts().idxmax()
    return {"top_segment": str(top)}


# ── T-06  Compute new high-risk customers ────────────────────────────────────
def compute_new_high_risk(risk_df: pd.DataFrame, lookback_days: int = 1) -> dict:
    if risk_df.empty or "composite_risk_tier" not in risk_df.columns:
        return {"new_high_risk_customers": 0}
    cutoff = (date.today() - timedelta(days=lookback_days)).isoformat()
    new_high = risk_df[
        (risk_df["composite_risk_tier"] == "HIGH")
        & (risk_df.get("snapshot_date", pd.Series([""])) >= cutoff)
    ]
    return {"new_high_risk_customers": len(new_high)}


# ── T-07  Extract compliance KPIs from the dashboard ────────────────────────
def extract_compliance_kpis(compliance_df: pd.DataFrame) -> dict:
    if compliance_df.empty:
        return {"aml_alert_count": 0, "ctr_filings_due": 0, "sar_filings_due": 0}
    row = compliance_df.iloc[0]
    return {
        "aml_alert_count": int(row.get("aml_open_alerts", 0) or 0),
        "ctr_filings_due": int(row.get("ctr_pending", 0) or 0),
        "sar_filings_due": int(row.get("sar_critical", 0) or 0) + int(row.get("sar_high", 0) or 0),
    }


# ── T-08  Compute average composite risk across all customers ─────────────────
def compute_avg_risk(risk_df: pd.DataFrame) -> dict:
    if risk_df.empty or "composite_risk_score" not in risk_df.columns:
        return {"risk_composite_avg": None}
    avg = pd.to_numeric(risk_df["composite_risk_score"], errors="coerce").mean()
    return {"risk_composite_avg": round(float(avg), 2) if pd.notna(avg) else None}


# ── T-09  Annotate with summary date ─────────────────────────────────────────
def add_summary_date(metrics: dict, summary_date: str) -> dict:
    metrics["summary_date"] = summary_date
    return metrics


# ── T-10  Validate completeness and fill defaults ────────────────────────────
def fill_defaults(metrics: dict) -> dict:
    """Ensure all required keys are present with sensible defaults."""
    defaults = {
        "total_txn_count": 0,
        "total_txn_volume_usd": 0.0,
        "total_revenue_usd": 0.0,
        "avg_txn_usd": 0.0,
        "high_value_txn_count": 0,
        "cross_border_txn_count": 0,
        "active_customers": 0,
        "new_high_risk_customers": 0,
        "aml_alert_count": 0,
        "ctr_filings_due": 0,
        "sar_filings_due": 0,
        "portfolio_growth_pct": None,
        "top_branch_id": None,
        "top_segment": None,
        "risk_composite_avg": None,
    }
    return {**defaults, **metrics}


# ── T-11  Round all float fields for display ─────────────────────────────────
def round_float_fields(metrics: dict) -> dict:
    for key, val in metrics.items():
        if isinstance(val, float):
            metrics[key] = round(val, 4)
    return metrics


# ── Executive summary pipeline ────────────────────────────────────────────────
def build_executive_summary(
    txn_df: pd.DataFrame,
    risk_df: pd.DataFrame,
    compliance_df: pd.DataFrame,
    today_positions: pd.DataFrame,
    yesterday_positions: Optional[pd.DataFrame],
    summary_date: Optional[str] = None,
) -> pd.DataFrame:
    """
    Assemble the full executive summary row for a given day.
    Returns a single-row DataFrame ready for ds.executive_summary.
    """
    if not summary_date:
        summary_date = date.today().isoformat()

    metrics: dict = {}
    metrics.update(compute_txn_metrics(txn_df))
    metrics.update(compute_revenue(txn_df))
    metrics.update(compute_portfolio_growth(today_positions, yesterday_positions))
    metrics.update(compute_top_branch(txn_df))
    metrics.update(compute_top_segment(txn_df))
    metrics.update(compute_new_high_risk(risk_df))
    metrics.update(extract_compliance_kpis(compliance_df))
    metrics.update(compute_avg_risk(risk_df))
    metrics = add_summary_date(metrics, summary_date)
    metrics = fill_defaults(metrics)
    metrics = round_float_fields(metrics)
    return pd.DataFrame([metrics])
