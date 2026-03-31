"""
portfolio_processor.py
----------------------
Downstream transformations that build portfolio positions and
enrich transaction records with portfolio-level context.

All functions take a pandas DataFrame and return a transformed DataFrame.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

import numpy as np
import pandas as pd

FEE_RATE = 0.003          # 30 basis points — estimated margin per transaction
VAR_LOOKBACK_DAYS = 30    # Historical window for VaR estimate
CONCENTRATION_LIMIT = 0.25  # Flag if single product > 25% of portfolio


# ── T-01  Normalise incoming column names ─────────────────────────────────────
def normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [c.strip().lower() for c in df.columns]
    return df


# ── T-02  Classify revenue category per transaction ──────────────────────────
def add_revenue_category(df: pd.DataFrame) -> pd.DataFrame:
    """
    Map transaction type to a P&L revenue category used in management reporting.
    """
    category_map = {
        "DEBIT":    "PAYMENT_PROCESSING",
        "CREDIT":   "DEPOSIT_INCOME",
        "TRANSFER": "TRANSFER_FEES",
        "FEE":      "FEE_INCOME",
        "INTEREST": "NET_INTEREST_INCOME",
        "REFUND":   "REFUND_COST",
    }
    df["revenue_category"] = df["transaction_type"].map(category_map).fillna("OTHER")
    return df


# ── T-03  Compute margin contribution per transaction ────────────────────────
def add_margin_contribution(df: pd.DataFrame) -> pd.DataFrame:
    """
    Estimate the institution's margin contribution from each transaction.
    Refunds and failed transactions have zero or negative margin.
    """
    amount_col = "amount_usd" if "amount_usd" in df.columns else "transaction_amount_usd"
    df["margin_contribution_usd"] = df.apply(
        lambda row: (
            -float(row.get(amount_col, 0)) * FEE_RATE
            if row.get("transaction_type") == "REFUND"
            else float(row.get(amount_col, 0)) * FEE_RATE
        ),
        axis=1,
    )
    return df


# ── T-04  Assign portfolio segment from transaction context ──────────────────
def add_portfolio_segment(df: pd.DataFrame) -> pd.DataFrame:
    """
    Classify each transaction into a portfolio segment based on
    account type and amount for downstream P&L attribution.
    """
    amount_col = "amount_usd" if "amount_usd" in df.columns else "transaction_amount_usd"

    def _segment(row) -> str:
        acct_type = str(row.get("source_account_type", "")).upper()
        amount = float(row.get(amount_col, 0) or 0)
        if acct_type in ("INVESTMENT", "SAVINGS") and amount >= 100_000:
            return "WEALTH_MANAGEMENT"
        if acct_type in ("MORTGAGE", "LOAN"):
            return "LENDING"
        if acct_type == "CREDIT_CARD":
            return "CARDS"
        if amount >= 10_000:
            return "COMMERCIAL"
        return "RETAIL_BANKING"

    df["portfolio_segment"] = df.apply(_segment, axis=1)
    return df


# ── T-05  Flag weekend / after-hours for operational cost modelling ───────────
def add_operational_cost_flag(df: pd.DataFrame) -> pd.DataFrame:
    """
    Weekend and after-hours processing incurs higher operational costs.
    Flag these for cost attribution in the management accounts.
    """
    if "is_weekend" in df.columns:
        df["premium_processing"] = df["is_weekend"].fillna(False)
    else:
        df["premium_processing"] = False
    return df


# ── T-06  Build per-customer portfolio positions ──────────────────────────────
def build_portfolio_positions(customer_df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute a daily portfolio position snapshot per customer
    from the Customer 360 data pulled from upstream.
    """
    if customer_df.empty:
        return pd.DataFrame()

    customer_df = normalise_columns(customer_df)

    def _portfolio_tier(balance) -> str:
        b = float(balance or 0)
        if b >= 1_000_000:
            return "TIER_1"
        if b >= 100_000:
            return "TIER_2"
        if b >= 10_000:
            return "TIER_3"
        return "TIER_4"

    df = customer_df.copy()
    balance_col = "total_balance_usd"

    df["total_assets_usd"] = pd.to_numeric(df.get(balance_col, 0), errors="coerce").fillna(0)
    df["total_liabilities_usd"] = 0  # Simplified — extend with loan data
    df["net_position_usd"] = df["total_assets_usd"] - df["total_liabilities_usd"]
    df["product_count"] = pd.to_numeric(df.get("total_accounts", 0), errors="coerce").fillna(0)
    df["portfolio_tier"] = df["total_assets_usd"].apply(_portfolio_tier)
    df["position_date"] = date.today().isoformat()

    # Concentration risk: if product_diversity is 1, all balance is in one product
    df["concentration_risk_pct"] = df.apply(
        lambda r: 100.0 if r.get("product_diversity", 1) == 1 else
                  round(100.0 / max(r.get("product_diversity", 1), 1), 2),
        axis=1,
    )
    df["rebalance_recommended"] = df["concentration_risk_pct"] > (CONCENTRATION_LIMIT * 100)

    # Monthly volume proxy
    df["monthly_txn_volume_usd"] = (
        pd.to_numeric(df.get("txn_volume_usd_12m", 0), errors="coerce").fillna(0) / 12
    )
    df["avg_txn_usd"] = pd.to_numeric(df.get("avg_txn_usd_12m", 0), errors="coerce").fillna(0)

    # VaR (95%) — simplified: 1.645 * std of daily returns; proxy with avg * volatility factor
    df["var_95_usd"] = df["monthly_txn_volume_usd"] * 0.0165   # 1.65% daily VaR proxy

    keep_cols = [
        "customer_token", "position_date", "wealth_segment", "clv_tier",
        "total_assets_usd", "total_liabilities_usd", "net_position_usd",
        "product_count", "concentration_risk_pct", "var_95_usd",
        "monthly_txn_volume_usd", "avg_txn_usd",
        "portfolio_tier", "rebalance_recommended",
    ]
    return df[[c for c in keep_cols if c in df.columns]]


# ── T-07  Enrich transactions with portfolio context ─────────────────────────
def enrich_with_portfolio_context(df: pd.DataFrame) -> pd.DataFrame:
    """
    Full downstream enrichment pipeline applied to each batch of
    upstream transaction records before writing to ds.transaction_enriched.
    """
    return (
        df.pipe(normalise_columns)
          .pipe(add_revenue_category)
          .pipe(add_margin_contribution)
          .pipe(add_portfolio_segment)
          .pipe(add_operational_cost_flag)
    )


# ── T-08  Compute branch-level P&L roll-up ───────────────────────────────────
def build_branch_pnl(df: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregate transaction-level margin into a branch P&L summary.
    """
    if df.empty or "branch_id" not in df.columns:
        return pd.DataFrame()
    amount_col = "amount_usd" if "amount_usd" in df.columns else "transaction_amount_usd"
    return (
        df.groupby(["branch_id", "revenue_category"], dropna=False)
          .agg(
              txn_count=("transaction_id" if "transaction_id" in df.columns else amount_col, "count"),
              total_volume_usd=(amount_col, "sum"),
              total_margin_usd=("margin_contribution_usd", "sum"),
              avg_txn_usd=(amount_col, "mean"),
          )
          .reset_index()
          .assign(margin_rate_pct=lambda d: (d["total_margin_usd"] / d["total_volume_usd"] * 100).round(4))
    )


# ── T-09  Compute simple rolling VaR from transaction history ─────────────────
def compute_rolling_var(
    df: pd.DataFrame, customer_token: str, confidence: float = 0.95
) -> Optional[float]:
    """
    Compute a historical VaR at `confidence` level for a given customer
    using their recent transaction amounts as a proxy for daily P&L.
    """
    amount_col = "amount_usd" if "amount_usd" in df.columns else "transaction_amount_usd"
    cust_amounts = df[df["customer_token"] == customer_token][amount_col].dropna().astype(float)
    if len(cust_amounts) < 5:
        return None
    return float(np.percentile(cust_amounts, (1 - confidence) * 100))


# ── T-10  Segment revenue by product type ─────────────────────────────────────
def segment_revenue_by_product(df: pd.DataFrame) -> pd.DataFrame:
    """
    Pivot margin contributions by portfolio_segment to produce
    a product-level revenue breakdown for the executive dashboard.
    """
    if df.empty or "portfolio_segment" not in df.columns:
        return pd.DataFrame()
    return (
        df.groupby("portfolio_segment")["margin_contribution_usd"]
          .agg(["sum", "count", "mean"])
          .rename(columns={"sum": "total_margin_usd", "count": "txn_count", "mean": "avg_margin_usd"})
          .reset_index()
          .sort_values("total_margin_usd", ascending=False)
    )
