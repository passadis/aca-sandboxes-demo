# ADR-0006: Orchestrator state in SQLite on the orchestrator sandbox's disk

- **Status:** Accepted (2026-11-22, Phase 2)
- **Date:** 2026-11-22

## Context
The brief left the state store open (Blob JSON or Table Storage). The orchestrator is one long-lived sandbox. Memory-mode suspend preserves its disk and process (S5), and auto-delete is 30 days of being *stopped*, but every event wakes it.

## Options
1. SQLite file at `/data/concierge.db` in the orchestrator sandbox.
2. Azure Table Storage via the group MI (new storage account plus RBAC; durable outside the sandbox; dashboard-friendly).
3. Blob JSON per demo (no transactions; idempotency is harder).

## Decision
Option 1 for now. It's transactional: atomic single-use tokens and `UNIQUE(form_id, response_id)` for idempotency. It needs no extra resource or identity, and form PII stays inside the sandbox.

## Consequences
- Deleting the orchestrator sandbox loses history. Acceptable for a demo; `scripts/teardown.sh` deletes it anyway.
- Upgrade path, if a dashboard or HA is needed (Phase 5): move `Store` behind the same interface to Azure Tables. The `Store` class is the only module that touches persistence.
