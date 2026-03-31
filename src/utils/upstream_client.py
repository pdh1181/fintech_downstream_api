"""
upstream_client.py
------------------
Async HTTP client used by the downstream service to call the Upstream API.
Handles auth headers, retries, pagination, and SSE streaming.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncGenerator, Optional

import httpx
import structlog
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.config.settings import get_settings

log = structlog.get_logger(__name__)


class UpstreamClient:
    """
    Thin async wrapper around the Upstream REST API.
    All methods return parsed JSON or raise on HTTP errors.
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self._client: Optional[httpx.AsyncClient] = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.settings.upstream_api_url,
                headers={
                    "X-API-Key": self.settings.upstream_api_key,
                    "Accept": "application/json",
                    "User-Agent": f"{self.settings.app_name}/{self.settings.app_version}",
                },
                timeout=httpx.Timeout(self.settings.upstream_timeout_seconds),
            )
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    # ── Core request helper ───────────────────────────────────────────

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type(httpx.TransportError),
        reraise=True,
    )
    async def _get(self, path: str, params: Optional[dict] = None) -> dict:
        client = self._get_client()
        log.debug("upstream_request", path=path, params=params)
        response = await client.get(path, params=params)
        response.raise_for_status()
        return response.json()

    # ── Paginated fetch helper ────────────────────────────────────────

    async def fetch_all_pages(
        self, path: str, params: Optional[dict] = None
    ) -> list[dict]:
        """
        Automatically page through all results for a given endpoint.
        Returns a flat list of all `data` items across all pages.
        """
        params = dict(params or {})
        params.setdefault("page_size", self.settings.upstream_page_size)
        params["page"] = 1
        all_records: list[dict] = []

        while True:
            payload = await self._get(path, params)
            records = payload.get("data", [])
            all_records.extend(records)

            meta = payload.get("meta", {})
            current_page = meta.get("page", 1)
            total_pages = meta.get("total_pages", 1)

            log.debug(
                "upstream_page_fetched",
                path=path,
                page=current_page,
                total_pages=total_pages,
                records_fetched=len(records),
            )

            if current_page >= total_pages:
                break
            params["page"] = current_page + 1

        log.info("upstream_fetch_complete", path=path, total_records=len(all_records))
        return all_records

    # ── Transactions ──────────────────────────────────────────────────

    async def get_transactions(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        status: str = "SETTLED",
        **kwargs,
    ) -> list[dict]:
        params: dict[str, Any] = {"status": status}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        params.update(kwargs)
        return await self.fetch_all_pages("/v1/transactions", params)

    async def get_transaction(self, transaction_id: str) -> Optional[dict]:
        try:
            payload = await self._get(f"/v1/transactions/{transaction_id}")
            return payload.get("data")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise

    async def get_daily_summary(self, process_date: Optional[str] = None) -> list[dict]:
        params = {"process_date": process_date} if process_date else {}
        return (await self._get("/v1/transactions/summary/daily", params))  # type: ignore

    # ── Customers ─────────────────────────────────────────────────────

    async def get_customer_profile(self, customer_token: str) -> Optional[dict]:
        try:
            payload = await self._get(f"/v1/customers/{customer_token}/profile")
            return payload.get("data")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise

    async def get_customer_behaviour(self, customer_token: str) -> Optional[dict]:
        try:
            payload = await self._get(f"/v1/customers/{customer_token}/behaviour")
            return payload.get("data")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise

    async def get_customers_by_segment(self, wealth_segment: str) -> list[dict]:
        return await self.fetch_all_pages(f"/v1/customers/segment/{wealth_segment}")

    # ── Risk ──────────────────────────────────────────────────────────

    async def get_risk_scores(
        self,
        score_type: Optional[str] = None,
        score_date: Optional[str] = None,
        min_score: Optional[float] = None,
    ) -> list[dict]:
        params: dict[str, Any] = {}
        if score_type:
            params["score_type"] = score_type
        if score_date:
            params["score_date"] = score_date
        if min_score is not None:
            params["min_score"] = min_score
        return await self.fetch_all_pages("/v1/risk/scores", params)

    async def get_aml_alerts(
        self,
        alert_status: str = "OPEN",
        min_aml_score: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> list[dict]:
        params: dict[str, Any] = {"alert_status": alert_status}
        if min_aml_score is not None:
            params["min_aml_score"] = min_aml_score
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        return await self.fetch_all_pages("/v1/risk/alerts/aml", params)

    # ── Compliance ────────────────────────────────────────────────────

    async def get_ctr_reports(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        filing_status: Optional[str] = None,
    ) -> list[dict]:
        params: dict[str, Any] = {}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        if filing_status:
            params["filing_status"] = filing_status
        return await self.fetch_all_pages("/v1/compliance/ctr", params)

    async def get_sar_candidates(
        self, filing_status: Optional[str] = None
    ) -> list[dict]:
        params = {"filing_status": filing_status} if filing_status else {}
        return await self.fetch_all_pages("/v1/compliance/sar", params)

    # ── SSE Stream ────────────────────────────────────────────────────

    async def stream_transactions(
        self, poll_interval: int = 10
    ) -> AsyncGenerator[dict, None]:
        """
        Connect to the upstream SSE transaction stream and yield parsed events.
        Automatically reconnects on disconnection.
        """
        url = f"{self.settings.upstream_api_url}/v1/stream/transactions"
        params = f"poll_interval={poll_interval}"
        headers = {
            "X-API-Key": self.settings.upstream_api_key,
            "Accept": "text/event-stream",
        }
        while True:
            try:
                async with httpx.AsyncClient(timeout=None) as client:
                    async with client.stream(
                        "GET", f"{url}?{params}", headers=headers
                    ) as response:
                        response.raise_for_status()
                        log.info("sse_stream_connected", url=url)
                        async for line in response.aiter_lines():
                            if line.startswith("data:"):
                                raw = line[5:].strip()
                                try:
                                    event = json.loads(raw)
                                    yield event
                                except json.JSONDecodeError:
                                    log.warning("sse_parse_error", line=line)
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                log.error("sse_stream_disconnected", error=str(exc))
                await asyncio.sleep(5)   # Back-off before reconnect

    async def stream_aml_alerts(self) -> AsyncGenerator[dict, None]:
        """Connect to upstream SSE AML alert stream."""
        url = f"{self.settings.upstream_api_url}/v1/stream/alerts/aml"
        headers = {
            "X-API-Key": self.settings.upstream_api_key,
            "Accept": "text/event-stream",
        }
        while True:
            try:
                async with httpx.AsyncClient(timeout=None) as client:
                    async with client.stream("GET", url, headers=headers) as response:
                        response.raise_for_status()
                        log.info("sse_alert_stream_connected")
                        async for line in response.aiter_lines():
                            if line.startswith("data:"):
                                raw = line[5:].strip()
                                try:
                                    yield json.loads(raw)
                                except json.JSONDecodeError:
                                    pass
            except Exception as exc:
                log.error("sse_alert_stream_error", error=str(exc))
                await asyncio.sleep(5)


# ── Singleton ────────────────────────────────────────────────────────────────

_client: Optional[UpstreamClient] = None


def get_upstream_client() -> UpstreamClient:
    global _client
    if _client is None:
        _client = UpstreamClient()
    return _client
