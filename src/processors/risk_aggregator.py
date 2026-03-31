"""
risk_aggregator.py
------------------
Downstream transformations that consolidate upstream risk scores
and AML alerts into a unified CustomerRiskSummary per customer.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

import pandas as pd

REVIEW_CYCLE_DAYS = {
    "HIGH": 30,
    "MEDIUM": 90,
    "LOW": 180,
}


# ── T-01  Pivot risk scores to wide format ────────────────────────────────────
def pivot_risk_scores(scores_df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert long-format risk scores (one row per score_type) to
    a wide per-customer view with credit_score, aml_score, fraud_score columns.
    """
    if scores_df.empty:
        return pd.DataFrame(columns=["customer_token", "credit_score", "aml_score", "fraud_score"])
    pivot = (
        scores_df.pivot_table(
            index="customer_token",
            columns="score_type",
            values="score_value",
            aggfunc="first",
        )
        .reset_index()
    )
    pivot.columns.name = None
    for col in ["CREDIT", "AML", "FRAUD"]:
        if col not in pivot.columns:
            pivot[col] = None
    pivot = pivot.rename(columns={"CREDIT": "credit_score", "AML": "aml_score", "FRAUD": "fraud_score"})
    return pivot


# ── T-02  Derive tier labels from score values ────────────────────────────────
def add_risk_tier_labels(df: pd.DataFrame) -> pd.DataFrame:
    """Convert numeric scores to categorical tier labels for each score type."""

    def _credit_tier(v) -> Optional[str]:
        if pd.isna(v):
            return None
        v = float(v)
        return "LOW_RISK" if v >= 720 else "MEDIUM_RISK" if v >= 580 else "HIGH_RISK"

    def _aml_fraud_tier(v) -> Optional[str]:
        if pd.isna(v):
            return None
        v = float(v)
        return "HIGH" if v >= 70 else "MEDIUM" if v >= 40 else "LOW"

    df["credit_tier"] = df["credit_score"].apply(_credit_tier)
    df["aml_tier"] = df["aml_score"].apply(_aml_fraud_tier)
    df["fraud_tier"] = df["fraud_score"].apply(_aml_fraud_tier)
    return df


# ── T-03  Compute composite risk score ───────────────────────────────────────
def add_composite_risk_score(df: pd.DataFrame) -> pd.DataFrame:
    """
    Weighted composite score [0-100]:
      AML 40% + Fraud 35% + Credit risk 25% (inverted for high-score-is-bad scale).
    """
    def _composite(row) -> Optional[float]:
        aml = float(row.get("aml_score") or 0)
        fraud = float(row.get("fraud_score") or 0)
        credit = float(row.get("credit_score") or 650)
        # Invert credit: 850 → 0 risk, 300 → 100 risk
        credit_risk = max(0, min(100, (850 - credit) / 5.5))
        return round(aml * 0.40 + fraud * 0.35 + credit_risk * 0.25, 2)

    df["composite_risk_score"] = df.apply(_composite, axis=1)
    df["composite_risk_tier"] = df["composite_risk_score"].apply(
        lambda v: "HIGH" if v >= 65 else "MEDIUM" if v >= 35 else "LOW"
    )
    return df


# ── T-04  Aggregate AML alert signals per customer ───────────────────────────
def aggregate_alert_signals(alerts_df: pd.DataFrame) -> pd.DataFrame:
    """
    Produce per-customer alert statistics from the open alerts DataFrame.
    """
    if alerts_df.empty:
        return pd.DataFrame(
            columns=["customer_token", "open_alert_count", "structuring_flag_count",
                     "sanctioned_country_flag"]
        )
    return (
        alerts_df.groupby("customer_token")
          .agg(
              open_alert_count=("alert_id" if "alert_id" in alerts_df.columns else "transaction_id", "count"),
              structuring_flag_count=("structuring_flag", lambda x: x.sum() if hasattr(x, "sum") else 0),
              sanctioned_country_flag=("sanctioned_country", "any"),
          )
          .reset_index()
    )


# ── T-05  Detect risk score trends ───────────────────────────────────────────
def add_risk_trends(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add trend indicators (UP/DOWN/STABLE) using the score tier trend
    columns supplied by the upstream transformer.
    """
    for score_col, trend_col in [("aml_score", "aml_trend"), ("credit_score", "credit_trend")]:
        if score_col not in df.columns:
            df[trend_col] = None
            continue
        # In practice this would compare to the previous snapshot;
        # here we use a placeholder from upstream's trend field if present.
        trend_src = f"{score_col.split('_')[0]}_trend"
        df[trend_col] = df[trend_src].where(trend_src in df.columns, other=None) \
            if trend_src in df.columns else None
    return df


# ── T-06  Determine recommended action ──────────────────────────────────────
def add_recommended_action(df: pd.DataFrame) -> pd.DataFrame:
    """
    Based on composite risk tier and alert signals, suggest the
    next action for the relationship/compliance team.
    """
    def _action(row) -> str:
        tier = row.get("composite_risk_tier", "LOW")
        alerts = int(row.get("open_alert_count", 0) or 0)
        sanctioned = bool(row.get("sanctioned_country_flag", False))
        structuring = int(row.get("structuring_flag_count", 0) or 0)

        if sanctioned:
            return "ESCALATE_TO_SANCTIONS_TEAM"
        if structuring >= 2:
            return "FILE_SAR_CANDIDATE"
        if tier == "HIGH" and alerts >= 3:
            return "ENHANCED_DUE_DILIGENCE"
        if tier == "HIGH":
            return "COMPLIANCE_REVIEW"
        if tier == "MEDIUM" and alerts >= 1:
            return "RELATIONSHIP_MANAGER_REVIEW"
        return "ROUTINE_MONITORING"

    df["recommended_action"] = df.apply(_action, axis=1)
    return df


# ── T-07  Compute next review date ───────────────────────────────────────────
def add_next_review_date(df: pd.DataFrame) -> pd.DataFrame:
    """Assign next review date based on composite risk tier."""
    def _review(tier) -> date:
        days = REVIEW_CYCLE_DAYS.get(tier, 180)
        return (date.today() + timedelta(days=days)).isoformat()

    df["next_review_date"] = df["composite_risk_tier"].apply(_review)
    return df


# ── T-08  Add EDD flag from upstream profile data ────────────────────────────
def merge_edd_flag(df: pd.DataFrame, customer_df: pd.DataFrame) -> pd.DataFrame:
    """
    Merge in the requires_edd flag from the Customer 360 profile if available.
    """
    if customer_df.empty or "requires_edd" not in customer_df.columns:
        df["requires_edd"] = False
        return df
    edd = customer_df[["customer_token", "requires_edd"]].drop_duplicates("customer_token")
    return df.merge(edd, on="customer_token", how="left").fillna({"requires_edd": False})


# ── T-09  Add snapshot date ───────────────────────────────────────────────────
def add_snapshot_date(df: pd.DataFrame) -> pd.DataFrame:
    df["snapshot_date"] = date.today().isoformat()
    return df


# ── T-10  Final field selection and type casting ──────────────────────────────
def finalise_risk_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Cast decimal columns and select only the columns needed for the DB model."""
    decimal_cols = ["credit_score", "aml_score", "fraud_score", "composite_risk_score"]
    for col in decimal_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    int_cols = ["open_alert_count", "structuring_flag_count"]
    for col in int_cols:
        if col in df.columns:
            df[col] = df[col].fillna(0).astype(int)
    bool_cols = ["sanctioned_country_flag", "requires_edd"]
    for col in bool_cols:
        if col in df.columns:
            df[col] = df[col].fillna(False).astype(bool)
    return df


# ── Pipeline orchestrator ─────────────────────────────────────────────────────
def aggregate_customer_risk(
    scores_df: pd.DataFrame,
    alerts_df: pd.DataFrame,
    customer_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """
    Full downstream risk aggregation pipeline.
    Returns one row per customer_token ready to upsert into ds.customer_risk_summary.
    """
    wide_scores = pivot_risk_scores(scores_df)
    alert_signals = aggregate_alert_signals(alerts_df)

    df = wide_scores.merge(alert_signals, on="customer_token", how="outer")
    df = df.fillna({
        "open_alert_count": 0,
        "structuring_flag_count": 0,
        "sanctioned_country_flag": False,
    })

    df = (
        df.pipe(add_risk_tier_labels)
          .pipe(add_composite_risk_score)
          .pipe(add_risk_trends)
          .pipe(add_recommended_action)
          .pipe(add_next_review_date)
          .pipe(add_snapshot_date)
          .pipe(lambda d: merge_edd_flag(d, customer_df or pd.DataFrame()))
          .pipe(finalise_risk_summary)
    )
    return df
