"""
routers/compliance_dashboard.py  –  Compliance dashboard and alert routing endpoints.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select, text

from src.models.db_models import AlertRouting, ComplianceDashboard
from src.utils.db import get_session

router = APIRouter()


@router.get("/dashboard")
async def get_compliance_dashboard(
    report_date: Optional[str] = Query(None, description="YYYY-MM-DD, defaults to today"),
):
    """
    Returns the compliance KPI dashboard for a given date.
    Includes CTR counts, SAR pipeline status, AML alert summary,
    and an overall compliance health score.
    """
    async with get_session() as session:
        if report_date:
            q = select(ComplianceDashboard).where(
                ComplianceDashboard.report_date == report_date
            )
        else:
            q = (
                select(ComplianceDashboard)
                .order_by(ComplianceDashboard.report_date.desc())
                .limit(1)
            )
        result = await session.execute(q)
        row = result.scalar_one_or_none()

    if not row:
        raise HTTPException(
            status_code=404,
            detail=f"No compliance dashboard found for date: {report_date or 'today'}",
        )
    d = {c.name: getattr(row, c.name) for c in ComplianceDashboard.__table__.columns}
    return {"data": d}


@router.get("/dashboard/trend")
async def compliance_trend(days: int = Query(30, ge=7, le=90)):
    """Returns the last N days of compliance scores as a time series."""
    async with get_session() as session:
        result = await session.execute(
            text(f"""
                SELECT report_date, compliance_score,
                       aml_open_alerts, ctr_total, sar_total,
                       sanctioned_country_hits, structuring_cases
                FROM ds.compliance_dashboard
                ORDER BY report_date DESC
                LIMIT :days
            """),
            {"days": days},
        )
        rows = result.mappings().all()
    return {"data": [dict(r) for r in rows]}


@router.get("/alerts")
async def list_alert_routing(
    priority: Optional[str] = Query(None, description="P1 | P2 | P3"),
    assigned_team: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
):
    """
    Returns routed AML alerts with their team assignment, priority,
    due date, and routing rationale.
    """
    async with get_session() as session:
        q = select(AlertRouting)
        if priority:
            q = q.where(AlertRouting.priority == priority)
        if assigned_team:
            q = q.where(AlertRouting.assigned_team == assigned_team)
        if status:
            q = q.where(AlertRouting.status == status)
        q = (
            q.order_by(AlertRouting.priority.asc(), AlertRouting.due_date.asc())
             .offset((page - 1) * page_size)
             .limit(page_size)
        )
        result = await session.execute(q)
        rows = result.scalars().all()
    data = [
        {c.name: getattr(r, c.name) for c in AlertRouting.__table__.columns}
        for r in rows
    ]
    return {"data": data, "page": page, "page_size": page_size}


@router.get("/alerts/{alert_id}")
async def get_alert(alert_id: str):
    """Retrieve a single routed alert by ID."""
    async with get_session() as session:
        q = select(AlertRouting).where(AlertRouting.alert_id == alert_id)
        result = await session.execute(q)
        row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found.")
    return {
        "data": {c.name: getattr(row, c.name) for c in AlertRouting.__table__.columns}
    }


@router.get("/alerts/summary/by-team")
async def alerts_by_team():
    """Aggregate open alert counts and P1 count per assigned team."""
    async with get_session() as session:
        result = await session.execute(
            text("""
                SELECT
                    assigned_team,
                    COUNT(*) AS total_alerts,
                    COUNT(*) FILTER (WHERE priority = 'P1') AS p1_count,
                    COUNT(*) FILTER (WHERE priority = 'P2') AS p2_count,
                    COUNT(*) FILTER (WHERE status = 'PENDING_ASSIGNMENT') AS unassigned,
                    MIN(due_date) AS earliest_due
                FROM ds.alert_routing
                WHERE status NOT IN ('CLOSED', 'RESOLVED')
                GROUP BY assigned_team
                ORDER BY p1_count DESC
            """)
        )
        rows = result.mappings().all()
    return {"data": [dict(r) for r in rows]}
