"""
db_models.py
------------
SQLAlchemy ORM models for all downstream PostgreSQL tables.
Schema: ds.*
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger, Boolean, Date, DateTime, ForeignKey,
    Integer, Numeric, String, Text, func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.utils.db import Base


class TransactionEnriched(Base):
    """
    ds.transaction_enriched
    Downstream-enriched version of upstream transaction data.
    Adds portfolio context, counterparty resolution, and derived metrics.
    """
    __tablename__ = "transaction_enriched"
    __table_args__ = {"schema": "ds"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    transaction_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(64), index=True)
    transaction_datetime: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    transaction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    amount_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(8), nullable=False)
    fx_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    source_account_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_account_id: Mapped[str | None] = mapped_column(String(64))
    counterparty_id: Mapped[str | None] = mapped_column(String(64))
    customer_token: Mapped[str | None] = mapped_column(String(64), index=True)
    branch_id: Mapped[str | None] = mapped_column(String(32))
    is_high_value: Mapped[bool] = mapped_column(Boolean, default=False)
    is_cross_border: Mapped[bool] = mapped_column(Boolean, default=False)
    is_ctr_eligible: Mapped[bool] = mapped_column(Boolean, default=False)
    fraud_risk_tier: Mapped[str | None] = mapped_column(String(16))
    amount_bucket: Mapped[str | None] = mapped_column(String(16))
    risk_flags: Mapped[str | None] = mapped_column(String(256))
    day_of_week_label: Mapped[str | None] = mapped_column(String(16))
    is_weekend: Mapped[bool | None] = mapped_column(Boolean)
    # Downstream-added fields
    portfolio_segment: Mapped[str | None] = mapped_column(String(32))
    margin_contribution_usd: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    revenue_category: Mapped[str | None] = mapped_column(String(32))
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PortfolioPosition(Base):
    """
    ds.portfolio_positions
    Aggregated per-customer portfolio view computed from enriched transactions.
    """
    __tablename__ = "portfolio_positions"
    __table_args__ = {"schema": "ds"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    customer_token: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    position_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    wealth_segment: Mapped[str | None] = mapped_column(String(32))
    clv_tier: Mapped[str | None] = mapped_column(String(16))
    total_assets_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=0)
    total_liabilities_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=0)
    net_position_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=0)
    product_count: Mapped[int] = mapped_column(Integer, default=0)
    concentration_risk_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    var_95_usd: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    monthly_txn_volume_usd: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    avg_txn_usd: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    portfolio_tier: Mapped[str | None] = mapped_column(String(16))
    rebalance_recommended: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CustomerRiskSummary(Base):
    """
    ds.customer_risk_summary
    Consolidated, downstream-enriched risk view per customer.
    """
    __tablename__ = "customer_risk_summary"
    __table_args__ = {"schema": "ds"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    customer_token: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    credit_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    credit_tier: Mapped[str | None] = mapped_column(String(16))
    aml_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    aml_tier: Mapped[str | None] = mapped_column(String(16))
    fraud_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    fraud_tier: Mapped[str | None] = mapped_column(String(16))
    composite_risk_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    composite_risk_tier: Mapped[str | None] = mapped_column(String(16))
    open_alert_count: Mapped[int] = mapped_column(Integer, default=0)
    structuring_flag_count: Mapped[int] = mapped_column(Integer, default=0)
    sanctioned_country_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_edd: Mapped[bool] = mapped_column(Boolean, default=False)
    credit_trend: Mapped[str | None] = mapped_column(String(8))
    aml_trend: Mapped[str | None] = mapped_column(String(8))
    recommended_action: Mapped[str | None] = mapped_column(String(64))
    next_review_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ComplianceDashboard(Base):
    """
    ds.compliance_dashboard
    Daily compliance KPI rollups — CTR counts, SAR pipeline, OFAC hits.
    """
    __tablename__ = "compliance_dashboard"
    __table_args__ = {"schema": "ds"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    report_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True, index=True)
    ctr_total: Mapped[int] = mapped_column(Integer, default=0)
    ctr_pending: Mapped[int] = mapped_column(Integer, default=0)
    ctr_filed: Mapped[int] = mapped_column(Integer, default=0)
    ctr_total_amount_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=0)
    sar_total: Mapped[int] = mapped_column(Integer, default=0)
    sar_critical: Mapped[int] = mapped_column(Integer, default=0)
    sar_high: Mapped[int] = mapped_column(Integer, default=0)
    sar_past_deadline: Mapped[int] = mapped_column(Integer, default=0)
    aml_open_alerts: Mapped[int] = mapped_column(Integer, default=0)
    aml_high_severity: Mapped[int] = mapped_column(Integer, default=0)
    aml_escalated: Mapped[int] = mapped_column(Integer, default=0)
    structuring_cases: Mapped[int] = mapped_column(Integer, default=0)
    sanctioned_country_hits: Mapped[int] = mapped_column(Integer, default=0)
    compliance_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ExecutiveSummary(Base):
    """
    ds.executive_summary
    Daily executive dashboard: revenue, volume, risk, and compliance KPIs.
    """
    __tablename__ = "executive_summary"
    __table_args__ = {"schema": "ds"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    summary_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True, index=True)
    total_txn_count: Mapped[int] = mapped_column(Integer, default=0)
    total_txn_volume_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=0)
    total_revenue_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=0)
    avg_txn_usd: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    high_value_txn_count: Mapped[int] = mapped_column(Integer, default=0)
    cross_border_txn_count: Mapped[int] = mapped_column(Integer, default=0)
    active_customers: Mapped[int] = mapped_column(Integer, default=0)
    new_high_risk_customers: Mapped[int] = mapped_column(Integer, default=0)
    aml_alert_count: Mapped[int] = mapped_column(Integer, default=0)
    ctr_filings_due: Mapped[int] = mapped_column(Integer, default=0)
    sar_filings_due: Mapped[int] = mapped_column(Integer, default=0)
    portfolio_growth_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    top_branch_id: Mapped[str | None] = mapped_column(String(32))
    top_segment: Mapped[str | None] = mapped_column(String(32))
    risk_composite_avg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AlertRouting(Base):
    """
    ds.alert_routing
    Routes AML alerts to the appropriate compliance team / analyst.
    """
    __tablename__ = "alert_routing"
    __table_args__ = {"schema": "ds"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    alert_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    customer_token: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    aml_score: Mapped[int] = mapped_column(Integer, nullable=False)
    aml_risk_tier: Mapped[str] = mapped_column(String(16), nullable=False)
    typology: Mapped[str | None] = mapped_column(String(64))
    assigned_team: Mapped[str | None] = mapped_column(String(64))
    assigned_analyst: Mapped[str | None] = mapped_column(String(64))
    priority: Mapped[str | None] = mapped_column(String(16))
    routing_reason: Mapped[str | None] = mapped_column(Text)
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(32), default="PENDING_ASSIGNMENT")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
