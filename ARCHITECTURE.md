# Architecture

## Target system

```mermaid
flowchart TD
    TMS[TMS sandbox] --> POLL[Polling worker]
    POLL --> ADAPTER[Documented TMS adapter]
    ADAPTER --> DB[(PostgreSQL)]
    CHAT[Customer web chat] --> API[FastAPI]
    API --> SAFE[Deterministic safety + state machine]
    SAFE --> EXTRACT[LLM structured intent extraction]
    SAFE --> OUTBOX[Transactional write outbox]
    OUTBOX --> ADAPTER
    API --> DB
    OPS[Ops console] --> API
    DB --> TL[Append-only shipment timeline]
```

## Design principles
- The LLM extracts intent and fields. It never directly decides which TMS mutation to execute.
- Deterministic code handles STOP before any LLM call, validates dates/slots/pincodes, enforces brand-allowed actions and closes abusive conversations safely.
- Customer confirmations are sent only after a TMS write succeeds or reconciliation proves that the write already succeeded.
- Every shipment event is appended to a timeline. The timeline is the audit trail; current state is a projection.
- Webhooks are useful for low latency, but polling is required to recover missed events.

## Data model to implement
- `shipments`: AWB, NDR event ID, brand, reason code and current operational status.
- `conversations`: shipment, language, state, human-takeover flag, reminder state, opt-out state and encrypted TMS key reference.
- `messages`: conversation, sender, text or redacted text, timestamp and safe metadata.
- `timeline_events`: shipment, event type, safe metadata and timestamp (append-only).
- `outbox_actions`: unique logical intent ID, idempotency key, canonical payload hash, status, attempt count and TMS response reference.
- `brand_configs`: tone, supported languages and allowed actions.

## TMS client and reliability
`app/services/tms/client.py` provides HTTP-level retries, jittered backoff, `Retry-After` handling, a per-key limiter, an idempotency-key helper and IST reattempt-date validation. Endpoint paths, auth header names, response keys and write payloads must live in a thin adapter and must be copied from the real sandbox docs—not inferred from route naming.

The limiter is process-local and capped at 28 requests per minute per API-key fingerprint. Run a single Uvicorn worker. For multiple workers or instances, replace it with a shared Redis-backed limiter.

A logical write receives a persisted `intent_id` before it is attempted. The idempotency key incorporates AWB, NDR event ID, action, canonical payload and intent ID. Every retry of that decision uses the same key. If a response is lost and retries are exhausted, the outbox action remains pending and the adapter reconciles against the documented shipment/timeline read before deciding whether a retry is necessary. Do not send a success confirmation while the result is uncertain.

## LLM boundary and privacy
The LLM returns validated structured data such as intent, date, slot, language and candidate address components. Application code checks the data against conversation state and brand policy before any side effect. Names and phone numbers are masked in prompts/logs. Address data should stay in application code where possible; if address correction requires model assistance, minimize and redact fields and document the trade-off.

## Open API contract items
The sandbox docs could not be reached from the development environment during initial setup. Confirm before implementation:
- authentication header and tenant-key format;
- NDR list and AWB lookup endpoints;
- page and page-size parameter names, items key and next-page semantics;
- shipment/timeline read endpoint;
- reattempt, address update, payment-mode, RTO and opt-out operations;
- pincode serviceability endpoint and response schema.

Do not enable evaluation routes until both exact required contracts work against the sandbox and write-back is idempotent.
