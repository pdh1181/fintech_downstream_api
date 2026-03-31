"""
routers/executive.py  –  Executive dashboard endpoints.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select, text

from src.models.db_models import ExecutiveSummary
from src.utils.db import get_session

router = APIRouter()


@router.get("/summary")
async def get_executive_summary(
    summary_date: Optional[str] = Query(None, description="YYYY-MM-DD, defaults to latest"),
):
    """
    Returns the daily executive summary KPIs: revenue, volume,
    risk headline, portfolio growth, and compliance status.
    """
    async with get_session() as session:
        if summary_date:
            q = select(ExecutiveSummary).where(
                ExecutiveSummary.summary_date == summary_date
            )
        else:
            q = (
                select(ExecutiveSummary)
                .order_by(ExecutiveSummary.summary_date.desc())
                .limit(1)
            )
        result = await session.execute(q)
        row = result.scalar_one_or_none()

    if not row:
        raise HTTPException(status_code=404, detail="No executive summary found.")
    return {
        "data": {c.name: getattr(row, c.name) for c in ExecutiveSummary.__table__.columns}
    }


@router.get("/summary/trend")
async def executive_trend(days: int = Query(30, ge=7, le=365)):
    """
    Time-series of executive KPIs over the last N days.
    Useful for charting revenue trend, volume trend, and risk evolution.
    """
    async with get_session() as session:
        result = await session.execute(
            text("""
                SELECT
                    summary_date,
                    total_txn_count,
                    total_txn_volume_usd,
                    total_revenue_usd,
                    active_customers,
                    aml_alert_count,
                    portfolio_growth_pct,
                    risk_composite_avg,
                    ctr_filings_due,
                    sar_filings_due
                FROM ds.executive_summary
                ORDER BY summary_date DESC
                LIMIT :days
            """),
            {"days": days},
        )
        rows = result.mappings().all()
    return {"data": [dict(r) for r in rows]}


@router.get("/summary/revenue-breakdown")
async def revenue_breakdown(
    summary_date: Optional[str] = Query(None),
):
    """
    Revenue breakdown by portfolio segment for a given day.
    Joins executive summary with enriched transactions.
    """
    date_filter = f"= '{summary_date}'" if summary_date else "= CURRENT_DATE"
    async with get_session() as session:
        result = await session.execute(
            text(f"""
                SELECT
                    portfolio_segment,
                    revenue_category,
                    COUNT(*) AS txn_count,
                    SUM(amount_usd) AS total_volume_usd,
                    SUM(margin_contribution_usd) AS total_margin_usd,
                    AVG(amount_usd) AS avg_txn_usd
                FROM ds.transaction_enriched
                WHERE transaction_date {date_filter}
                GROUP BY portfolio_segment, revenue_category
                ORDER BY total_margin_usd DESC
            """)
        )
        rows = result.mappings().all()
    return {"data": [dict(r) for r in rows]}


@router.get("/summary/risk-heatmap")
async def risk_heatmap():
    """
    Cross-tabulation of wealth_segment × composite_risk_tier —
    used to generate the executive risk heat map.
    """
    async with get_session() as session:
        result = await session.execute(
            text("""
                SELECT
                    p.wealth_segment,
                    r.composite_risk_tier,
                    COUNT(*) AS customer_count,
                    AVG(r.composite_risk_score) AS avg_risk_score,
                    SUM(p.net_position_usd) AS total_net_position_usd
                FROM ds.customer_risk_summary r
                JOIN ds.portfolio_positions p
                    ON r.customer_token = p.customer_token
                    AND p.position_date = CURRENT_DATE
                GROUP BY p.wealth_segment, r.composite_risk_tier
                ORDER BY p.wealth_segment, r.composite_risk_tier
            """)
        )
        rows = result.mappings().all()
    return {"data": [dict(r) for r in rows]}
