# Discovery note — Dellivery NDR Rescue

## Users
- Customers whose COD shipment failed its first delivery attempt.
- Dellivery's NDR operations desk, which needs visibility and human takeover.
- Last-mile operations leadership, which tracks rescue rate, RTO and cost.
- TMS/courier operations, which need one authoritative delivery instruction.

## Current process
The client brief says a 40-person NDR desk in Gurugram works from a spreadsheet and calls customers manually. The brief says the team reaches about 35% of customers, often after a shipment has been marked for return.

## Pilot goals and measures
- Reach every NDR customer within 30 minutes of the failed attempt.
- Reduce pilot-brand RTO from 31% to below 24% within four weeks.
- Achieve re-attempt success above 70%.
- Keep median time to resolve below two hours.
- Track contacted, resolved, rescued shipments, time to resolve and estimated cost per rescued shipment.

## Scope
- Poll the TMS NDR feed; do not depend on webhooks alone.
- Support reattempt scheduling, address correction, prepaid conversion, refusal/RTO and safe closure.
- Support English, Hindi, Hinglish and Tamil.
- Provide a customer chat surface and an operations console with human takeover.
- Persist a shipment timeline and make TMS writes idempotent.
- Provide one reminder for a customer who does not reply; then hand the case to operations.

## Non-scope for the first pilot cut
- Production WhatsApp Business API onboarding.
- Outbound voice calls.
- Refunds, discounts or free-delivery offers.
- Autonomous changes outside the explicitly allowed TMS actions.

## Risks and mitigations
- **Duplicate reschedules:** use a stable Idempotency-Key for one logical action and reuse it across retries.
- **Lost webhook events:** poll the paginated NDR feed as the source of truth.
- **TMS 5xx/429 responses:** retry transient failures with jitter, honour Retry-After, and respect the per-key request limit.
- **PII exposure:** mask names and phone numbers in prompts/logs; avoid sending addresses to third-party AI services.
- **Opt-out violation:** process STOP deterministically before any LLM call and persist suppression state.
- **Unsafe promises:** generate customer replies from approved templates/actions; never promise refunds, discounts or free delivery.
- **Bad address/pincode:** validate serviceability before writing an address update.
- **Scheduling errors:** validate the allowed date window, IST timezone, Sunday exclusion and supported slots in application code.

## Open questions to resolve from the live TMS API docs
Exact endpoint paths, authentication header, NDR response schema, pagination fields, pincode serviceability schema, write payloads, timeline lookup, opt-out operation and prepaid-link response. Do not infer these from endpoint names.
