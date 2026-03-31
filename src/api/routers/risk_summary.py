"""
routers/risk_summary.py
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Query
from sqlalchemy import select
from src.models.db_models import CustomerRiskSummary
from src.utils.db import get_session

router = APIRouter()


@router.get("")
async def list_risk_summaries(
    composite_risk_tier: Optional[str] = Query(None),
    recommended_action: Optional[str] = Query(None),
    requires_edd: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
):
    async with get_session() as session:
        q = select(CustomerRiskSummary)
        if composite_risk_tier:
            q = q.where(CustomerRiskSummary.composite_risk_tier == composite_risk_tier)
        if recommended_action:
            q = q.where(CustomerRiskSummary.recommended_action == recommended_action)
        if requires_edd is not None:
            q = q.where(CustomerRiskSummary.requires_edd == requires_edd)
        q = q.order_by(CustomerRiskSummary.composite_risk_score.desc())
        q = q.offset((page - 1) * page_size).limit(page_size)
        result = await session.execute(q)
        rows = result.scalars().all()
    return {"data": [r.__dict__ for r in rows], "page": page, "page_size": page_size}


@router.get("/{customer_token}")
async def get_customer_risk_summary(customer_token: str):
    async with get_session() as session:
        q = select(CustomerRiskSummary).where(
            CustomerRiskSummary.customer_token == customer_token
        )
        result = await session.execute(q)
        row = result.scalar_one_or_none()
    if not row:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Customer risk summary not found.")
    return {"data": row.__dict__}
