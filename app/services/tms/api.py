"""Small domain adapter for the Dellivery TMS sandbox.

The route paths below are taken from the sandbox contract referenced during
project setup. The NDR collection field defaults to "items" but remains
configurable because that response key has not yet been confirmed from a
sanitized live response.
"""
from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

from app.core.config import settings
from app.services.tms.client import TMSClient


class DelliveryTMS:
    """Domain-level TMS methods; transport reliability lives in TMSClient."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str | None = None,
        auth_header_name: str | None = None,
        auth_scheme: str | None = None,
        ndr_items_key: str | None = None,
        transport: Any = None,
    ) -> None:
        self.api_key = api_key
        self.auth_header_name = auth_header_name or os.getenv(
            "TMS_AUTH_HEADER_NAME", "Authorization"
        )
        self.auth_scheme = auth_scheme if auth_scheme is not None else os.getenv(
            "TMS_AUTH_SCHEME", "Bearer"
        )
        self.ndr_items_key = ndr_items_key or os.getenv("TMS_NDR_ITEMS_KEY", "items")
        auth_value = f"{self.auth_scheme} {api_key}".strip()
        self.client = TMSClient(
            api_key,
            auth_header_name=self.auth_header_name,
            auth_header_value=auth_value,
            base_url=base_url or settings.tms_base_url,
            transport=transport,
        )

    async def close(self) -> None:
        await self.client.close()

    async def __aenter__(self) -> "DelliveryTMS":
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        await self.close()

    async def list_ndr(self, *, page_size: int = 50):
        """Yield NDR records. Field name is configurable pending live sample."""
        async for record in self.client.iter_paginated_records(
            "/v1/ndr",
            items_key=self.ndr_items_key,
            next_page_key="next_page",
            page_param="page",
            page_size_param="per_page",
            page_size=page_size,
        ):
            yield record

    async def get_shipment(self, awb: str) -> Any:
        if not awb.strip():
            raise ValueError("AWB is required")
        return await self.client.request(
            "GET", f"/v1/shipments/{quote(awb, safe='')}"
        )

    async def check_pincode(self, pincode: str) -> Any:
        if not pincode.strip():
            raise ValueError("Pincode is required")
        return await self.client.request(
            "GET", f"/v1/pincodes/{quote(pincode, safe='')}"
        )

    async def write(
        self,
        *,
        awb: str,
        action: str,
        payload: dict[str, Any],
        idempotency_key: str,
    ) -> Any:
        """Submit a documented shipment action with a stable idempotency key.

        The caller must validate action and payload against brand policy and
        persist the logical intent before calling this method.
        """
        if not awb.strip() or not action.strip():
            raise ValueError("AWB and action are required")
        return await self.client.request(
            "POST",
            f"/v1/shipments/{quote(awb, safe='')}/{quote(action, safe='')}",
            json_body=payload,
            idempotency_key=idempotency_key,
        )
