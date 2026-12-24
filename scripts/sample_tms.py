"""Read-only TMS sandbox smoke test with field-name-based redaction.

Set TMS_API_KEY. Optionally set TMS_SAMPLE_AWB and TMS_SAMPLE_PINCODE to
exercise the shipment and pincode lookups. This script never creates a tenant
and never performs a shipment write.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

from app.services.tms.api import DelliveryTMS

SENSITIVE_KEY = re.compile(
    r"(awb|tracking|order|customer|name|phone|mobile|email|address|"
    r"pincode|postal|token|secret|key|id|account)",
    re.IGNORECASE,
)


def redact(value: Any, *, parent_key: str = "") -> Any:
    """Redact values under sensitive field names recursively."""
    if SENSITIVE_KEY.search(parent_key):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(k): redact(v, parent_key=str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(item, parent_key=parent_key) for item in value]
    if isinstance(value, str):
        # Also mask phone-like digit sequences in free text.
        return re.sub(r"(?<!\d)\d{10,}(?!\d)", "[REDACTED_NUMBER]", value)
    return value


async def main() -> None:
    api_key = os.getenv("TMS_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("Set TMS_API_KEY in your shell; do not commit it.")

    async with DelliveryTMS(api_key) as tms:
        records = []
        async for record in tms.list_ndr(page_size=10):
            records.append(record)
            if len(records) >= 10:
                break
        print("NDR sample:")
        print(json.dumps(redact(records), indent=2, ensure_ascii=False))

        awb = os.getenv("TMS_SAMPLE_AWB", "").strip()
        if awb:
            shipment = await tms.get_shipment(awb)
            print("Shipment sample:")
            print(json.dumps(redact(shipment), indent=2, ensure_ascii=False))

        pincode = os.getenv("TMS_SAMPLE_PINCODE", "").strip()
        if pincode:
            result = await tms.check_pincode(pincode)
            print("Pincode sample:")
            print(json.dumps(redact(result), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
