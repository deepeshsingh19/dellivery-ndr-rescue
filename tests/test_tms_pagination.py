import httpx
import pytest

from app.services.tms.client import TMSClient


@pytest.mark.asyncio
async def test_pagination_uses_configured_fields_and_yields_every_record():
    requested_pages = []

    async def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        requested_pages.append(page)
        if page == 1:
            return httpx.Response(
                200,
                json={"events": [{"id": "ndr-1"}], "next_page": 2},
            )
        return httpx.Response(
            200,
            json={"events": [{"id": "ndr-2"}], "next_page": None},
        )

    client = TMSClient(
        "pagination-test-key",
        auth_header_name="Authorization",
        auth_header_value="Bearer pagination-test-key",
        transport=httpx.MockTransport(handler),
        base_url="https://tms.test",
        base_delay=0,
    )
    try:
        records = [
            item
            async for item in client.iter_paginated_records(
                "/ndr",
                items_key="events",
                next_page_key="next_page",
                page_size=50,
            )
        ]
    finally:
        await client.close()

    assert records == [{"id": "ndr-1"}, {"id": "ndr-2"}]
    assert requested_pages == [1, 2]
