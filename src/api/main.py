"""
main.py  –  FastAPI application factory for the Downstream API.
Starts background scheduler and SSE stream listeners on startup.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.routers import compliance_dashboard, executive, health, portfolio, risk_summary
from src.config.settings import get_settings
from src.utils.scheduler import register_jobs, scheduler

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    import logging, sys
    logging.basicConfig(stream=sys.stdout, level=logging.INFO)
    settings = get_settings()
    log.info("downstream_api_starting", version=settings.app_version)

    # Start APScheduler
    register_jobs()
    scheduler.start()
    log.info("scheduler_started")

    # Launch SSE stream listeners as background tasks
    from src.consumers.stream_consumer import start_all_stream_listeners
    stream_task = asyncio.create_task(start_all_stream_listeners())

    yield

    # Cleanup
    stream_task.cancel()
    scheduler.shutdown(wait=False)
    log.info("downstream_api_shutdown")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="FinTech Downstream API",
        description=(
            "Consumes the Upstream API, applies downstream enrichment and "
            "aggregation, stores results in PostgreSQL, and exposes reporting endpoints."
        ),
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_middleware(request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        start = time.perf_counter()
        response = await call_next(request)
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time-Ms"] = str(elapsed)
        return response

    @app.exception_handler(Exception)
    async def global_exc_handler(request: Request, exc: Exception):
        log.error("unhandled_exception", error=str(exc), path=request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error."})

    prefix = "/v1"
    app.include_router(health.router, tags=["Health"])
    app.include_router(portfolio.router, prefix=f"{prefix}/portfolio", tags=["Portfolio"])
    app.include_router(risk_summary.router, prefix=f"{prefix}/risk", tags=["Risk Summary"])
    app.include_router(compliance_dashboard.router, prefix=f"{prefix}/compliance", tags=["Compliance Dashboard"])
    app.include_router(executive.router, prefix=f"{prefix}/executive", tags=["Executive"])

    return app


app = create_app()
