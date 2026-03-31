"""
compliance_processor.py
-----------------------
Downstream transformations for compliance dashboard and AML alert routing.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

import pandas as pd

# ── Routing rules: typology → team mapping ───────────────────────────────────
TYPOLOGY_ROUTING = {
    "SANCTIONS_EVASION":       ("SANCTIONS_TEAM", "P1"),
    "STRUCTURING":             ("AML_INVESTIGATIONS", "P1"),
    "LAYERING":                ("AML_INVESTIGATIONS", "P2"),
    "MONEY_LAUNDERING":        ("AML_INVESTIGATIONS", "P1"),
    "OTHER_SUSPICIOUS_ACTIVITY": ("AML_REVIEW", "P3"),
}

DEFAULT_TEAM = ("AML_REVIEW", "P3")


# ── T-01  Normalise alert fields ──────────────────────────────────────────────
def normalise_alerts(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [c.strip().lower() for c in df.columns]
    for col in ["structuring_flag", "rapid_round_trips", "sanctioned_country", "is_cross_border"]:
        if col in df.columns:
            df[col] = df[col].fillna(False).astype(bool)
    for col in ["aml_score", "fraud_score"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df


# ── T-02  Determine priority based on AML score and flags ─────────────────────
def add_alert_priority(df: pd.DataFrame) -> pd.DataFrame:
    def _priority(row) -> str:
        score = float(row.get("aml_score", 0))
        sanctioned = bool(row.get("sanctioned_country", False))
        if sanctioned or score >= 90:
            return "P1"
        if score >= 70:
            return "P2"
        return "P3"
    df["priority"] = df.apply(_priority, axis=1)
    return df


# ── T-03  Assign routing team by typology ────────────────────────────────────
def assign_routing_team(df: pd.DataFrame) -> pd.DataFrame:
    def _team_priority(row):
        typology = str(row.get("sar_typology") or row.get("typology") or "OTHER_SUSPICIOUS_ACTIVITY")
        team, prio = TYPOLOGY_ROUTING.get(typology, DEFAULT_TEAM)
        # Priority from T-02 overrides the typology default if more urgent
        existing = row.get("priority", "P3")
        final_prio = existing if existing < prio else prio   # P1 < P2 < P3 lexicographically
        return pd.Series({"assigned_team": team, "priority": final_prio})
    df[["assigned_team", "priority"]] = df.apply(_team_priority, axis=1)
    return df


# ── T-04  Add routing reason narrative ───────────────────────────────────────
def add_routing_reason(df: pd.DataFrame) -> pd.DataFrame:
    def _reason(row) -> str:
        parts = []
        if row.get("sanctioned_country"):
            parts.append("Sanctioned jurisdiction hit")
        if row.get("structuring_flag"):
            parts.append("Structuring pattern")
        if row.get("rapid_round_trips"):
            parts.append("Round-trip transfers")
        score = row.get("aml_score", 0)
        parts.append(f"AML score={score}")
        return "; ".join(parts)
    df["routing_reason"] = df.apply(_reason, axis=1)
    return df


# ── T-05  Set due date based on priority ─────────────────────────────────────
def add_due_date(df: pd.DataFrame) -> pd.DataFrame:
    due_days = {"P1": 1, "P2": 3, "P3": 7}
    today = date.today()
    df["due_date"] = df["priority"].apply(
        lambda p: (today + timedelta(days=due_days.get(p, 7))).isoformat()
    )
    return df


# ── T-06  Set initial status ──────────────────────────────────────────────────
def add_initial_status(df: pd.DataFrame) -> pd.DataFrame:
    df["status"] = df["priority"].apply(
        lambda p: "ESCALATED" if p == "P1" else "PENDING_ASSIGNMENT"
    )
    return df


# ── T-07  Select final routing columns ───────────────────────────────────────
def select_routing_columns(df: pd.DataFrame) -> pd.DataFrame:
    alert_id_col = "alert_id" if "alert_id" in df.columns else "transaction_id"
    keep = [
        alert_id_col, "customer_token", "aml_score", "aml_risk_tier",
        "assigned_team", "priority", "routing_reason", "due_date", "status",
    ]
    # Rename alert_id_col to alert_id
    if alert_id_col != "alert_id" and alert_id_col in df.columns:
        df = df.rename(columns={alert_id_col: "alert_id"})
        keep[0] = "alert_id"
    return df[[c for c in keep if c in df.columns]]


# ── Alert routing pipeline ────────────────────────────────────────────────────
def route_aml_alerts(df: pd.DataFrame) -> pd.DataFrame:
    """Full alert routing pipeline. Returns a DataFrame ready for ds.alert_routing."""
    if df.empty:
        return df
    return (
        df.pipe(normalise_alerts)
          .pipe(add_alert_priority)
          .pipe(assign_routing_team)
          .pipe(add_routing_reason)
          .pipe(add_due_date)
          .pipe(add_initial_status)
          .pipe(select_routing_columns)
    )


# ── Compliance dashboard builder ──────────────────────────────────────────────

# ── T-08  Compute CTR metrics ────────────────────────────────────────────────
def compute_ctr_metrics(ctr_df: pd.DataFrame) -> dict:
    if ctr_df.empty:
        return {"ctr_total": 0, "ctr_pending": 0, "ctr_filed": 0, "ctr_total_amount_usd": 0}
    filing_status_col = "filing_status" if "filing_status" in ctr_df.columns else None
    return {
        "ctr_total": len(ctr_df),
        "ctr_pending": int((ctr_df[filing_status_col] == "PENDING").sum()) if filing_status_col else 0,
        "ctr_filed": int((ctr_df[filing_status_col] == "FILED").sum()) if filing_status_col else 0,
        "ctr_total_amount_usd": float(
            pd.to_numeric(ctr_df.get("total_cash_usd", pd.Series([0])), errors="coerce").sum()
        ),
    }


# ── T-09  Compute SAR metrics ────────────────────────────────────────────────
def compute_sar_metrics(sar_df: pd.DataFrame, report_date: str) -> dict:
    if sar_df.empty:
        return {"sar_total": 0, "sar_critical": 0, "sar_high": 0, "sar_past_deadline": 0}
    today = date.fromisoformat(report_date)
    return {
        "sar_total": len(sar_df),
        "sar_critical": int((sar_df.get("deadline_urgency", pd.Series()) == "CRITICAL").sum()),
        "sar_high": int((sar_df.get("deadline_urgency", pd.Series()) == "HIGH").sum()),
        "sar_past_deadline": int(
            pd.to_datetime(sar_df.get("filing_deadline_30d", pd.Series()), errors="coerce")
            .apply(lambda d: d.date() < today if pd.notna(d) else False)
            .sum()
        ),
    }


# ── T-10  Compute AML alert metrics ──────────────────────────────────────────
def compute_alert_metrics(alert_df: pd.DataFrame) -> dict:
    if alert_df.empty:
        return {"aml_open_alerts": 0, "aml_high_severity": 0, "aml_escalated": 0, "structuring_cases": 0, "sanctioned_country_hits": 0}
    return {
        "aml_open_alerts": int((alert_df.get("alert_status", pd.Series()) == "OPEN").sum()),
        "aml_high_severity": int((alert_df.get("aml_risk_tier", pd.Series()) == "HIGH").sum()),
        "aml_escalated": int((alert_df.get("alert_status", pd.Series()) == "ESCALATED").sum()),
        "structuring_cases": int(alert_df.get("structuring_flag", pd.Series(False)).sum()),
        "sanctioned_country_hits": int(alert_df.get("sanctioned_country", pd.Series(False)).sum()),
    }


# ── T-11  Compute compliance health score ────────────────────────────────────
def compute_compliance_score(metrics: dict) -> float:
    """
    Heuristic compliance health score [0-100]:
    Penalise for open alerts, past-deadline SARs, and sanctioned country hits.
    """
    score = 100.0
    score -= min(30, metrics.get("aml_high_severity", 0) * 2)
    score -= min(20, metrics.get("sar_past_deadline", 0) * 5)
    score -= min(30, metrics.get("sanctioned_country_hits", 0) * 10)
    score -= min(20, metrics.get("structuring_cases", 0) * 3)
    return round(max(0.0, score), 2)


# ── Dashboard pipeline ────────────────────────────────────────────────────────
def build_compliance_dashboard(
    ctr_df: pd.DataFrame,
    sar_df: pd.DataFrame,
    alert_df: pd.DataFrame,
    report_date: str,
) -> pd.DataFrame:
    """
    Assemble the full compliance dashboard row for a given report_date.
    Returns a single-row DataFrame ready for ds.compliance_dashboard.
    """
    metrics = {}
    metrics.update(compute_ctr_metrics(ctr_df))
    metrics.update(compute_sar_metrics(sar_df, report_date))
    metrics.update(compute_alert_metrics(alert_df))
    metrics["compliance_score"] = compute_compliance_score(metrics)
    metrics["report_date"] = report_date
    return pd.DataFrame([metrics])
