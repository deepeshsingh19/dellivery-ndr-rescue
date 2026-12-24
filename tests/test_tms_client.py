from datetime import date

import httpx
import pytest

from app.services.tms.client import (
    TMSClient,
    TMSRejected,
    is_valid_reattempt_date,
    make_idempotency_key,
)


def make_client(transport, **kwargs):
    return TMSClient(
        "test-api-key",
        auth_header_name="Authorization",
        auth_header_value="Bearer test-api-key",
        transport=transport,
        base_url="https://tms.test",
        base_delay=0,
        **kwargs,
    )


@pytest.mark.asyncio
async def test_write_reuses_same_key_after_lost_response_and_500():
    attempts = []

    async def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(request.headers["Idempotency-Key"])
        if len(attempts) == 1:
            raise httpx.ReadTimeout("response lost after server applied write", request=request)
        if len(attempts) == 2:
            return httpx.Response(500, json={"error": "temporary"})
        return httpx.Response(200, json={"status": "scheduled"})

    client = make_client(httpx.MockTransport(handler), max_attempts=3)
    try:
        result = await client.request(
            "POST",
            "/v1/test-write",
            json_body={"slot": "morning"},
            idempotency_key="one-logical-intent",
        )
    finally:
        await client.close()

    assert result == {"status": "scheduled"}
    assert attempts == ["one-logical-intent"] * 3


@pytest.mark.asyncio
async def test_non_idempotent_write_without_key_is_rejected_before_network():
    called = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    client = make_client(httpx.MockTransport(handler))
    try:
        with pytest.raises(ValueError, match="Idempotency-Key"):
            await client.request("POST", "/v1/write", json_body={"x": 1})
    finally:
        await client.close()
    assert called is False


@pytest.mark.asyncio
async def test_non_transient_4xx_is_not_retried():
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(422, json={"error": "invalid payload"})

    client = make_client(httpx.MockTransport(handler), max_attempts=4)
    try:
        with pytest.raises(TMSRejected) as exc:
            await client.request("GET", "/v1/test")
    finally:
        await client.close()

    assert exc.value.status_code == 422
    assert calls == 1


def test_idempotency_key_stable_for_retry_and_distinct_for_new_intent():
    common = {
        "awb": "AWB-1",
        "ndr_event_id": "NDR-1",
        "action": "reattempt",
        "payload": {"date": "2026-12-25", "slot": "morning"},
    }
    first = make_idempotency_key(**common, intent_id="intent-a")
    retry = make_idempotency_key(**common, intent_id="intent-a")
    new_intent = make_idempotency_key(**common, intent_id="intent-b")
    assert first == retry
    assert first != new_intent


def test_reattempt_date_uses_three_day_window_and_excludes_sunday():
    today = date(2026, 12, 24)  # Thursday
    assert is_valid_reattempt_date(today, today=today)
    assert is_valid_reattempt_date(date(2026, 12, 26), today=today)
    assert not is_valid_reattempt_date(date(2026, 12, 27), today=today)
    assert not is_valid_reattempt_date(date(2026, 12, 28), today=today)
    assert not is_valid_reattempt_date(date(2026, 12, 29), today=today)
    assert not is_valid_reattempt_date(date(2026, 12, 30), today=today)
