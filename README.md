# 📥 FinTech Downstream API

Consumes financial data from the **Upstream API** (`fintech-upstream-api`), applies
domain-specific transformations, and persists enriched results into its own set of
purpose-built tables for reporting, portfolio analytics, and executive dashboards.

---

## Architecture

```
fintech-upstream-api
        │
        │  REST polls + SSE streams
        ▼
fintech-downstream-api  (this repo)
   ├── API consumers (pull & SSE)
   ├── Processors / transformers
   ├── Repositories (write to DB)
   └── Exposes its own REST API for reporting consumers
        │
        ▼
  downstream_db (PostgreSQL)
  ├── ds.portfolio_positions
  ├── ds.customer_risk_summary
  ├── ds.transaction_enriched
  ├── ds.compliance_dashboard
  ├── ds.executive_summary
  └── ds.alert_routing
```

---

## 📁 Structure

```
fintech-downstream-api/
├── src/
│   ├── api/
│   │   ├── main.py
│   │   └── routers/
│   │       ├── portfolio.py
│   │       ├── risk_summary.py
│   │       ├── compliance_dashboard.py
│   │       ├── executive.py
│   │       └── health.py
│   ├── consumers/
│   │   ├── transaction_consumer.py   # Polls upstream /v1/transactions
│   │   ├── customer_consumer.py      # Pulls customer profiles
│   │   ├── risk_consumer.py          # Pulls risk scores & AML alerts
│   │   ├── compliance_consumer.py    # Pulls CTR/SAR data
│   │   └── stream_consumer.py        # Connects to upstream SSE streams
│   ├── processors/
│   │   ├── portfolio_processor.py    # Portfolio position calculations
│   │   ├── risk_aggregator.py        # Risk roll-ups
│   │   ├── compliance_processor.py   # Dashboard & routing
│   │   └── executive_processor.py   # KPI calculation
│   ├── models/
│   │   ├── upstream_models.py        # Mirrors upstream response contracts
│   │   ├── domain_models.py          # Downstream domain models
│   │   └── db_models.py              # SQLAlchemy ORM models
│   ├── repositories/
│   │   ├── portfolio_repo.py
│   │   ├── risk_repo.py
│   │   ├── compliance_repo.py
│   │   └── executive_repo.py
│   ├── config/
│   │   └── settings.py
│   └── utils/
│       ├── upstream_client.py        # HTTP client for the Upstream API
│       ├── db.py                     # SQLAlchemy async engine
│       ├── logging.py
│       └── scheduler.py              # APScheduler job definitions
├── alembic/                          # DB migrations
├── tests/
├── scripts/
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

---

## 🚀 Quick Start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set UPSTREAM_API_URL and UPSTREAM_API_KEY in .env

# Run DB migrations
alembic upgrade head

# Start API + background consumers
uvicorn src.api.main:app --reload --port 8001
```

---

## ⚙️ Background Jobs (APScheduler)

| Job | Schedule | Description |
|-----|----------|-------------|
| `ingest_transactions` | Every 5 min | Poll upstream for new settled transactions |
| `ingest_risk_scores` | Every 15 min | Fetch latest risk scores |
| `ingest_aml_alerts` | Every 5 min | Pull new open AML alerts |
| `build_portfolio` | Daily 06:00 UTC | Recompute portfolio positions |
| `build_executive_summary` | Daily 07:00 UTC | Roll up executive KPIs |
| `sse_listener` | Continuous | SSE stream listener for real-time alerts |

---

## 🗄️ Downstream Tables

| Table | Description |
|-------|-------------|
| `ds.portfolio_positions` | Per-customer, per-product position aggregates |
| `ds.customer_risk_summary` | Consolidated risk view per customer |
| `ds.transaction_enriched` | Downstream-enriched transaction records |
| `ds.compliance_dashboard` | Compliance KPI rollups |
| `ds.executive_summary` | Daily executive dashboard metrics |
| `ds.alert_routing` | AML alert routing assignments |
