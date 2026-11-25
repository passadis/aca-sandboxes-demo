# ADR-0001: Deliver connector events to an OnDemand InvokePort orchestrator

- **Status:** Accepted (2026-11-22). Spike S1 passed: see spike S1 (docs/FINDINGS.md). Port changes need the data plane (the CLI has no OnDemand or objectIds flags)
- **Date:** 2026-11-22

## Context
The brief defaults to ShellCommand callbacks. ShellCommand and ExecuteCommand **do not pass the event payload** to the handler (FINDINGS §4). The Forms trigger (`CreateFormWebhook`) sends only `responseId`, and the Forms connector has no "list responses" action (FINDINGS §5). A ShellCommand handler therefore can't tell which response arrived.

## Options
1. ShellCommand per trigger (brief).
2. InvokePort to an HTTP service in the orchestrator sandbox. The port uses `activationMode: OnDemand` (wakes a suspended sandbox) and Entra auth admitting only the namespace's managed identity.
3. Callback to an Azure Function or Logic App, which then calls the sandbox (extra non-sandbox compute).

## Decision
Option 2. One FastAPI service handles all inbound events (Forms webhook, Teams card responses), deduplicating on `responseId` and `DEMO-####`.

## Consequences
- Orchestrator suspends between events; cost stays near zero.
- Must prove: the envelope format, setting Entra object IDs plus OnDemand on the port (CLI flag or data-plane `POST /ports/add`), and wake latency against the namespace's callback timeout.
- If S1 fails: fall back per CHALLENGE "What would make me change course".
