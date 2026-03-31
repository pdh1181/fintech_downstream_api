"""
routers/portfolio.py  –  Portfolio position endpoints.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Query
from sqlalchemy import select, text
from src.models.db_models import PortfolioPosition
from src.utils.db import get_session

router = APIRouter()


@router.get("")
async def list_portfolio_positions(
    wealth_segment: Optional[str] = Query(None),
    portfolio_tier: Optional[str] = Query(None),
    rebalance_only: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
):
    """List portfolio positions with optional filters."""
    async with get_session() as session:
        q = select(PortfolioPosition)
        if wealth_segment:
            q = q.where(PortfolioPosition.wealth_segment == wealth_segment)
        if portfolio_tier:
            q = q.where(PortfolioPosition.portfolio_tier == portfolio_tier)
        if rebalance_only:
            q = q.where(PortfolioPosition.rebalance_recommended == True)
        q = q.order_by(PortfolioPosition.net_position_usd.desc())
        q = q.offset((page - 1) * page_size).limit(page_size)
        result = await session.execute(q)
        rows = result.scalars().all()
    return {"data": [r.__dict__ for r in rows], "page": page, "page_size": page_size}


@router.get("/summary")
async def portfolio_summary():
    """Aggregate portfolio statistics across all customers."""
    async with get_session() as session:
        result = await session.execute(text("""
            SELECT
                COUNT(DISTINCT customer_token) AS customer_count,
                SUM(total_assets_usd) AS total_assets_usd,
                SUM(net_position_usd) AS total_net_position_usd,
                AVG(concentration_risk_pct) AS avg_concentration_risk_pct,
                COUNT(*) FILTER (WHERE rebalance_recommended) AS rebalance_candidates,
                wealth_segment,
                portfolio_tier
            FROM ds.portfolio_positions
            WHERE position_date = CURRENT_DATE
            GROUP BY wealth_segment, portfolio_tier
            ORDER BY total_assets_usd DESC
        """))
        rows = result.mappings().all()
    return {"data": [dict(r) for r in rows]}
