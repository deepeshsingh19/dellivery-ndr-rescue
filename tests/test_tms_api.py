import json

import httpx
import pytest

from app.services.tms.api import DelliveryTMS
from scripts.sample_tms import redact


@pytest.mark.asyncio
async def test_list_ndr_uses_live_data_envelope_status_filter_and_pagination():
    seen = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, dict(request.url.params)))
        return httpx.Response(
            200,
            json={"data": [{"awb": "AWB-1"}], "next_page": None, "page": 1, "per_page": 10},
        )

    async with DelliveryTMS(
        "test-key",
        base_url="https://tms.test",
        transport=httpx.MockTransport(handler),
    ) as tms:
        records = [r async for r in tms.list_ndr(page_size=10)]

    assert records == [{"awb": "AWB-1"}]
    assert seen == [("/v1/ndr", {"status": "open", "page": "1", "per_page": "10"})]


@pytest.mark.asyncio
async def test_awb_and_pincode_are_url_encoded():
    seen = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.raw_path.decode("ascii"))
        return httpx.Response(200, json={"ok": True})

    async with DelliveryTMS(
        "test-key",
        base_url="https://tms.test",
        transport=httpx.MockTransport(handler),
    ) as tms:
        await tms.get_shipment("AWB/with space")
        await tms.check_pincode("56 0001")

    assert seen == [
        "/v1/shipments/AWB%2Fwith%20space",
        "/v1/pincodes/56%200001",
    ]


@pytest.mark.asyncio
async def test_write_sends_stable_idempotency_key_and_payload():
    seen = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"accepted": True})

    async with DelliveryTMS(
        "test-key",
        base_url="https://tms.test",
        transport=httpx.MockTransport(handler),
    ) as tms:
        result = await tms.write(
            awb="AWB-1",
            action="reattempt",
            payload={"date": "2026-12-26", "slot": "morning"},
            idempotency_key="intent-key",
        )

    assert result == {"accepted": True}
    assert seen[0].headers["Idempotency-Key"] == "intent-key"
    assert json.loads(seen[0].content) == {
        "date": "2026-12-26",
        "slot": "morning",
    }
    assert seen[0].url.path == "/v1/shipments/AWB-1/reattempt"


def test_redaction_masks_sensitive_keys_recursively():
    source = {
        "awb": "AWB-123",
        "status": "out_for_delivery",
        "customer": {"name": "A Person", "phone": "9876543210"},
        "count": 2,
    }
    result = redact(source)
    assert result == {
        "awb": "[REDACTED]",
        "status": "out_for_delivery",
        "customer": "[REDACTED]",
        "count": 2,
    }
