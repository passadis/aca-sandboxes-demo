# ADR-0002: Approval is a Teams adaptive-card click; the agent interprets only the free text

- **Status:** Accepted (2026-11-22). Spike S8 passed for option (a) with an anonymous callback port; see spike S8 (docs/FINDINGS.md)
- **Date:** 2026-11-22

## Context
Non-negotiable #4: nothing is built until a human approves in Teams, and the agent never approves its own work. The brief has an LLM decide whether a free-text reply means "approved", which puts the gate's truth in a probabilistic step and invites prompt injection. Teams `OnNewChannelMessage` is a polling trigger that likely misses thread replies (FINDINGS §5). If the Teams connection posts as "User", the bot's own posts look like the human's (self-approval risk).

## Options
a. `PostCardAndWaitForResponse` (poster: Flow bot) with Approve / Request changes / Reject buttons plus an "Instructions for the agent" text box. Its `notificationUrl` points at the orchestrator.
b. A card linking to an Entra-gated approval page hosted on the orchestrator port. Requires sign-off: the click happens outside Teams.
c. Thread reply caught by `WebhookKeywordTrigger` / `WebhookNewMessageTrigger`. The LLM extracts intent, plus a deterministic check (approve verb + `DEMO-####` + allow-listed human sender ≠ bot).

## Decision
(a) first, (c) as the fallback. Then a second one-click "confirm interpretation" card (`CONFIRMED` state) before building.

## Consequences
- Requires the Teams Workflows app (Flow bot) to be allowed in the tenant.
- Callback authentication for (a) is unknown. If it can't present an Entra token, the callback goes to an anonymous port path carrying a per-demo random token. Record it if so.
- Inbound actions are always checked against the approver allow-list by user object ID.

## Update after S8 (2026-11-22)
- Works: Flow-bot card posted from sandbox code; the click → callback carries `responder.objectId/email`, `submitActionId`, `data.*` (inputs).
- The Workflows callback **can't authenticate to an Entra-gated sandbox port** (silently dropped). The callback port is **anonymous + per-card single-use capability path**, plus checks: `messageId` match, expected state, approver allow-list by object ID, and a second confirm card before build.
- Fallback (c), thread replies, is not needed for the MVP.
