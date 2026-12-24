"""Resilient HTTP primitives for the Dellivery TMS.

This module intentionally does not guess TMS resource paths or payload shapes.
Those belong in a small adapter once the sandbox's live docs are available.
"""

import asyncio
import hashlib
import json
import random
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.core.config import settings
from app.services.tms.rate_limit import PerKeyRateLimiter

IST = ZoneInfo("Asia/Kolkata")
_RETRYABLE_METHODS = {"GET", "HEAD", "OPTIONS", "PUT", "DELETE"}


class TMSRequestError(RuntimeError):
    """Base class for errors raised by the TMS client."""


class TMSRejected(TMSRequestError):
    """A non-transient 4xx response; retrying the same request will not help."""

    def __init__(self, status_code: int, method: str, path: str) -> None:
        self.status_code = status_code
        self.method = method
        self.path = path
        super().__init__(f"TMS rejected {method} {path} with HTTP {status_code}")


class TMSUnavailable(TMSRequestError):
    """Transient retries were exhausted; a write may have been applied."""

    def __init__(self, method: str, path: str, detail: str) -> None:
        self.method = method
        self.path = path
        self.detail = detail
        super().__init__(f"TMS unavailable for {method} {path}: {detail}")


class TMSProtocolError(TMSRequestError):
    """The TMS returned a response that did not match the expected format."""


def make_idempotency_key(
    *,
    awb: str,
    ndr_event_id: str,
    action: str,
    payload: dict[str, Any],
    intent_id: str,
) -> str:
    """Return a stable key for one confirmed logical customer decision.

    Persist intent_id before the write. Retries must reuse it. A new customer
    decision receives a new intent_id, even for the same AWB and payload.
    """
    canonical = json.dumps(
        {
            "awb": awb,
            "ndr_event_id": ndr_event_id,
            "action": action,
            "payload": payload,
            "intent_id": intent_id,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_valid_reattempt_date(day: date, *, today: date | None = None) -> bool:
    """Allow today through three days ahead in IST, excluding Sundays."""
    today = today or datetime.now(IST).date()
    return today <= day <= today + timedelta(days=3) and day.weekday() != 6


_shared_limiter = PerKeyRateLimiter(limit=28, window_seconds=60.0)


class TMSClient:
    """Async TMS client with per-key limiting and safe transient retries.

    Authentication is explicit because its header convention must come from
    the live sandbox docs. Non-idempotent HTTP methods require an
    Idempotency-Key before this client will send them.
    """

    def __init__(
        self,
        api_key: str,
        *,
        auth_header_name: str,
        auth_header_value: str,
        base_url: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        max_attempts: int = 5,
        base_delay: float = 0.4,
    ) -> None:
        if not api_key.strip():
            raise ValueError("A TMS API key is required")
        if not auth_header_name.strip() or not auth_header_value.strip():
            raise ValueError("Set the TMS authentication header from the live API docs")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

        self.max_attempts = max_attempts
        self.base_delay = max(0.0, base_delay)
        self._key_fingerprint = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
        self._limiter = _shared_limiter
        self._client = httpx.AsyncClient(
            base_url=(base_url or settings.tms_base_url).rstrip("/"),
            timeout=httpx.Timeout(15.0, connect=5.0),
            headers={auth_header_name: auth_header_value, "Accept": "application/json"},
            transport=transport,
        )

    async def __aenter__(self) -> "TMSClient":
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        await self.close()

    async def close(self) -> None:
        await self._client.aclose()

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | list[Any] | None = None,
        idempotency_key: str | None = None,
        max_attempts: int | None = None,
    ) -> Any:
        method = method.upper()
        attempts = self.max_attempts if max_attempts is None else max_attempts
        if attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if method not in _RETRYABLE_METHODS and not idempotency_key:
            raise ValueError(
                f"{method} requests require an Idempotency-Key to protect retries"
            )

        headers: dict[str, str] = {}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        last_detail = "retry budget exhausted"
        for attempt in range(attempts):
            await self._limiter.acquire(self._key_fingerprint)
            try:
                response = await self._client.request(
                    method, path, params=params, json=json_body, headers=headers
                )
            except httpx.TransportError as exc:
                last_detail = type(exc).__name__
                if attempt == attempts - 1:
                    raise TMSUnavailable(method, path, last_detail) from exc
                await asyncio.sleep(self._backoff(attempt))
                continue

            if response.status_code == 429 or response.status_code >= 500:
                last_detail = f"HTTP {response.status_code}"
                if attempt == attempts - 1:
                    raise TMSUnavailable(method, path, last_detail)
                retry_after = self._retry_after_seconds(response.headers.get("Retry-After"))
                delay = (
                    retry_after
                    if response.status_code == 429 and retry_after is not None
                    else self._backoff(attempt)
                )
                await asyncio.sleep(delay)
                continue

            if 400 <= response.status_code < 500:
                raise TMSRejected(response.status_code, method, path)

            if response.status_code == 204 or not response.content:
                return None
            try:
                return response.json()
            except ValueError as exc:
                raise TMSProtocolError(
                    f"TMS returned non-JSON content for {method} {path}"
                ) from exc

        raise TMSUnavailable(method, path, last_detail)

    async def iter_paginated_records(
        self,
        path: str,
        *,
        items_key: str,
        next_page_key: str,
        page_param: str = "page",
        page_size_param: str = "per_page",
        page_size: int = 50,
        params: dict[str, Any] | None = None,
    ):
        """Yield records using explicitly configured response field names.

        Required keys make the API contract explicit instead of guessing which
        arbitrary list in a JSON response represents shipments.
        """
        page: int | str | None = 1
        seen_pages: set[str] = set()
        while page is not None:
            page_marker = str(page)
            if page_marker in seen_pages:
                raise TMSProtocolError("TMS pagination repeated a page token")
            seen_pages.add(page_marker)

            query = dict(params or {})
            query[page_param] = page
            query[page_size_param] = page_size
            body = await self.request("GET", path, params=query)
            if not isinstance(body, dict) or not isinstance(body.get(items_key), list):
                raise TMSProtocolError(
                    f"Expected a list at response field '{items_key}' from {path}"
                )
            for record in body[items_key]:
                if not isinstance(record, dict):
                    raise TMSProtocolError("NDR page contains a non-object record")
                yield record
            page = body.get(next_page_key)

    def _backoff(self, attempt: int) -> float:
        return (
            min(8.0, self.base_delay * (2**attempt))
            + random.uniform(0.0, self.base_delay * 0.5)
        )

    @staticmethod
    def _retry_after_seconds(value: str | None) -> float | None:
        if not value:
            return None
        try:
            return max(0.0, float(value))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                return None
