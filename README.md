# Dellivery NDR Rescue

A FastAPI application for rescuing failed cash-on-delivery shipments through a multilingual customer chat and an operations console.

> **Current status:** foundation only. The app, health endpoint, TMS HTTP primitives and fake-TMS tests are in place. The real TMS adapter, persistence, conversation workflows, customer UI, ops console and deployment are still to be completed.

## Stack

- Python 3.12+
- FastAPI + Uvicorn
- HTTPX for asynchronous TMS requests
- PostgreSQL (planned for conversations, shipment events and the write outbox)
- React UI (planned; customer chat and operations console)

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Health check: `GET http://localhost:8000/healthz`  
Interactive API docs: `http://localhost:8000/docs`

Run tests:

```bash
pytest -q
```

## Environment

See `.env.example`. Never commit `.env`, TMS keys, customer data, or the pilot ZIP. The evaluation routes are hidden unless `EVAL_ENABLED=true`.

## Evaluation endpoints

The required paths are reserved exactly:

- `POST /api/eval/conversations`
- `POST /api/eval/conversations/{conversation_id}/messages`

They currently return `503` because the real TMS response schema and persistent conversation service have not yet been wired in. Do not enable them in a public deployment until the full flow works end-to-end.

## Feature status

- [x] FastAPI application and health endpoint
- [x] Required evaluation route paths reserved
- [x] HTTPX client with transient retries, jitter and `Retry-After` handling
- [x] Process-wide, per-API-key sliding-window limiter (28 requests / 60 seconds)
- [x] Idempotency-key helper tied to AWB, NDR event, action, payload and persisted intent ID
- [x] Reattempt date validation (IST, today through three days ahead, excluding Sunday)
- [x] Fake-TMS tests for lost response + 500 retry, stable idempotency key and non-retryable 4xx
- [ ] Confirm exact sandbox auth header, endpoint paths, response fields and write payloads
- [ ] TMS adapter, NDR pagination and shipment/timeline reconciliation
- [ ] PostgreSQL persistence and encrypted TMS-key storage
- [ ] Durable idempotent write outbox
- [ ] Conversation state machine and English/Hindi/Hinglish/Tamil replies
- [ ] STOP, abuse handling, PII masking and policy enforcement
- [ ] Durable one-time reminder worker
- [ ] Customer chat and ops dashboard with human takeover
- [ ] 300-conversation evaluation harness and cost metric
- [ ] Always-on deployment and live-link verification

## TMS integration notes

`app/services/tms/client.py` contains transport-level behaviour only. It deliberately does not invent resource paths or payload fields while the live sandbox docs are unavailable. Once the contract is confirmed, add a small adapter that maps the documented API to domain methods.

The in-memory limiter is shared by API-key fingerprint inside one process and is capped at 28 requests per minute to leave headroom below the 30 rpm sandbox ceiling. Run one Uvicorn worker with this implementation. For multiple workers or instances, move the limiter to Redis or another shared atomic store.

For writes, persist a logical `intent_id` before making the TMS call. Reuse the same idempotency key on every retry. If attempts are exhausted, mark the outbox action `pending_reconciliation`; do not tell the customer the action succeeded until the TMS state/timeline confirms it.

## Documentation

- `docs/discovery.md` — users, existing workflow, measurable pilot goals, scope and risks.
- `ARCHITECTURE.md` — system shape, responsibilities, data model and trade-offs.

## AI usage log

ChatGPT was used to help draft the initial project scaffold, documentation and fake-TMS test cases. The TMS client design was reviewed and adjusted to require idempotency keys for writes, keep endpoint paths configurable/unassumed, and distinguish definitive 4xx rejection from uncertain transient write failures. Record any further AI tools and generated code here, and personally review every line before shipping.

## Known limitations

- No live TMS request has been made from this environment; DNS access to the sandbox host was unavailable.
- Authentication header, API paths, pagination field names and action payloads remain unverified and must be taken from the sandbox docs or a sanitized real response.
- The evaluation routes are placeholders, not working evaluation endpoints yet.
