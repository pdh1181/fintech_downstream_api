"""Initial downstream schema — create all ds.* tables

Revision ID: 0001
Revises: 
Create Date: 2024-01-01 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS ds")

    op.create_table(
        "transaction_enriched",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("transaction_id", sa.String(64), nullable=False),
        sa.Column("external_id", sa.String(64)),
        sa.Column("transaction_datetime", sa.DateTime(timezone=True), nullable=False),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("transaction_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("amount_usd", sa.Numeric(18, 4), nullable=False),
        sa.Column("currency_code", sa.String(8), nullable=False),
        sa.Column("fx_rate", sa.Numeric(18, 8)),
        sa.Column("source_account_id", sa.String(64), nullable=False),
        sa.Column("target_account_id", sa.String(64)),
        sa.Column("counterparty_id", sa.String(64)),
        sa.Column("customer_token", sa.String(64)),
        sa.Column("branch_id", sa.String(32)),
        sa.Column("is_high_value", sa.Boolean(), default=False),
        sa.Column("is_cross_border", sa.Boolean(), default=False),
        sa.Column("is_ctr_eligible", sa.Boolean(), default=False),
        sa.Column("fraud_risk_tier", sa.String(16)),
        sa.Column("amount_bucket", sa.String(16)),
        sa.Column("risk_flags", sa.String(256)),
        sa.Column("day_of_week_label", sa.String(16)),
        sa.Column("is_weekend", sa.Boolean()),
        sa.Column("portfolio_segment", sa.String(32)),
        sa.Column("margin_contribution_usd", sa.Numeric(18, 4)),
        sa.Column("revenue_category", sa.String(32)),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("transaction_id"),
        schema="ds",
    )
    op.create_index("ix_ds_txn_date", "transaction_enriched", ["transaction_date"], schema="ds")
    op.create_index("ix_ds_txn_customer", "transaction_enriched", ["customer_token"], schema="ds")

    op.create_table(
        "portfolio_positions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("customer_token", sa.String(64), nullable=False),
        sa.Column("position_date", sa.Date(), nullable=False),
        sa.Column("wealth_segment", sa.String(32)),
        sa.Column("clv_tier", sa.String(16)),
        sa.Column("total_assets_usd", sa.Numeric(18, 4), default=0),
        sa.Column("total_liabilities_usd", sa.Numeric(18, 4), default=0),
        sa.Column("net_position_usd", sa.Numeric(18, 4), default=0),
        sa.Column("product_count", sa.Integer(), default=0),
        sa.Column("concentration_risk_pct", sa.Numeric(5, 2)),
        sa.Column("var_95_usd", sa.Numeric(18, 4)),
        sa.Column("monthly_txn_volume_usd", sa.Numeric(18, 4)),
        sa.Column("avg_txn_usd", sa.Numeric(18, 4)),
        sa.Column("portfolio_tier", sa.String(16)),
        sa.Column("rebalance_recommended", sa.Boolean(), default=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("customer_token", "position_date"),
        schema="ds",
    )

    op.create_table(
        "customer_risk_summary",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("customer_token", sa.String(64), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("credit_score", sa.Numeric(5, 2)),
        sa.Column("credit_tier", sa.String(16)),
        sa.Column("aml_score", sa.Numeric(5, 2)),
        sa.Column("aml_tier", sa.String(16)),
        sa.Column("fraud_score", sa.Numeric(5, 2)),
        sa.Column("fraud_tier", sa.String(16)),
        sa.Column("composite_risk_score", sa.Numeric(5, 2)),
        sa.Column("composite_risk_tier", sa.String(16)),
        sa.Column("open_alert_count", sa.Integer(), default=0),
        sa.Column("structuring_flag_count", sa.Integer(), default=0),
        sa.Column("sanctioned_country_flag", sa.Boolean(), default=False),
        sa.Column("requires_edd", sa.Boolean(), default=False),
        sa.Column("credit_trend", sa.String(8)),
        sa.Column("aml_trend", sa.String(8)),
        sa.Column("recommended_action", sa.String(64)),
        sa.Column("next_review_date", sa.Date()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("customer_token"),
        schema="ds",
    )

    op.create_table(
        "compliance_dashboard",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("report_date", sa.Date(), nullable=False),
        sa.Column("ctr_total", sa.Integer(), default=0),
        sa.Column("ctr_pending", sa.Integer(), default=0),
        sa.Column("ctr_filed", sa.Integer(), default=0),
        sa.Column("ctr_total_amount_usd", sa.Numeric(18, 4), default=0),
        sa.Column("sar_total", sa.Integer(), default=0),
        sa.Column("sar_critical", sa.Integer(), default=0),
        sa.Column("sar_high", sa.Integer(), default=0),
        sa.Column("sar_past_deadline", sa.Integer(), default=0),
        sa.Column("aml_open_alerts", sa.Integer(), default=0),
        sa.Column("aml_high_severity", sa.Integer(), default=0),
        sa.Column("aml_escalated", sa.Integer(), default=0),
        sa.Column("structuring_cases", sa.Integer(), default=0),
        sa.Column("sanctioned_country_hits", sa.Integer(), default=0),
        sa.Column("compliance_score", sa.Numeric(5, 2)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("report_date"),
        schema="ds",
    )

    op.create_table(
        "executive_summary",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("summary_date", sa.Date(), nullable=False),
        sa.Column("total_txn_count", sa.Integer(), default=0),
        sa.Column("total_txn_volume_usd", sa.Numeric(18, 4), default=0),
        sa.Column("total_revenue_usd", sa.Numeric(18, 4), default=0),
        sa.Column("avg_txn_usd", sa.Numeric(18, 4)),
        sa.Column("high_value_txn_count", sa.Integer(), default=0),
        sa.Column("cross_border_txn_count", sa.Integer(), default=0),
        sa.Column("active_customers", sa.Integer(), default=0),
        sa.Column("new_high_risk_customers", sa.Integer(), default=0),
        sa.Column("aml_alert_count", sa.Integer(), default=0),
        sa.Column("ctr_filings_due", sa.Integer(), default=0),
        sa.Column("sar_filings_due", sa.Integer(), default=0),
        sa.Column("portfolio_growth_pct", sa.Numeric(8, 4)),
        sa.Column("top_branch_id", sa.String(32)),
        sa.Column("top_segment", sa.String(32)),
        sa.Column("risk_composite_avg", sa.Numeric(5, 2)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("summary_date"),
        schema="ds",
    )

    op.create_table(
        "alert_routing",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("alert_id", sa.String(64), nullable=False),
        sa.Column("customer_token", sa.String(64), nullable=False),
        sa.Column("aml_score", sa.Integer(), nullable=False),
        sa.Column("aml_risk_tier", sa.String(16), nullable=False),
        sa.Column("typology", sa.String(64)),
        sa.Column("assigned_team", sa.String(64)),
        sa.Column("assigned_analyst", sa.String(64)),
        sa.Column("priority", sa.String(16)),
        sa.Column("routing_reason", sa.Text()),
        sa.Column("due_date", sa.Date()),
        sa.Column("status", sa.String(32), default="PENDING_ASSIGNMENT"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("alert_id"),
        schema="ds",
    )
    op.create_index("ix_ds_alert_priority", "alert_routing", ["priority", "due_date"], schema="ds")


def downgrade() -> None:
    for table in [
        "alert_routing", "executive_summary", "compliance_dashboard",
        "customer_risk_summary", "portfolio_positions", "transaction_enriched",
    ]:
        op.drop_table(table, schema="ds")
    op.execute("DROP SCHEMA IF EXISTS ds CASCADE")
