# Revised plan (Phase 0 output, awaiting approval)

Supersedes §4 and §7 of [BUILD_BRIEF.md](BUILD_BRIEF.md) where they differ. The rationale is in [CHALLENGE.md](CHALLENGE.md).

## Target architecture (v2 hypothesis)

```
Microsoft Form ──CreateFormWebhook──┐                      Foundry: claude-opus-5-5
                                    │ InvokePort (Entra:          ▲  Entra token from sandbox MI
Teams card click ─notificationUrl───┤  gateway MI only,           │  (no key anywhere)
                                    ▼  OnDemand wake)             │
                 ┌──────────────────────────────────────────┐     │
                 │ ORCHESTRATOR sandbox  (long-lived)        │─────┘
                 │ FastAPI :8443  · deterministic state      │
                 │ machine per DEMO-#### · idempotent on     │──► Teams (Flow bot): summary card,
                 │ responseId · LLM as typed functions       │    interpretation echo, status, URL
                 │ connections: forms, teams, office365      │──► Outlook: URL to customer
                 │ role: SandboxGroup Data Owner (own group) │
                 └───────────────┬──────────────────────────┘
                                 │ create --snapshot pack-…@vN, exec, port add
                                 ▼
                 ┌──────────────────────────────────────────┐
                 │ BUILDER sandbox per DEMO-####             │  no connections · egress Deny except
                 │ Claude Code headless (Foundry, keyless)   │  registry.npmjs.org + Foundry ·
                 │ customises pack → smoke test → :8080      │  token injected by egress MI rule ·
                 │ anonymous port, OnDemand · expires-at     │  auto-suspend 5 min · auto-delete
                 └──────────────────────────────────────────┘
State: Azure Table (via orchestrator MI) or SQLite on the orchestrator. Decided in Phase 2 (ADR).
Region: germanywestcentral for the sandbox group (same as the namespace). Foundry region per D4.
```

State machine (unchanged in spirit): `RECEIVED → SUMMARIZED → AWAITING_APPROVAL → (REJECTED | CHANGES_REQUESTED → AWAITING_APPROVAL | APPROVED) → INTERPRETED → (CLARIFYING → INTERPRETED) → CONFIRMED → BUILDING → LIVE → EXPIRED`, `FAILED` from any state. The new **CONFIRMED** state is a human confirming the agent's echoed `BuildSpec` (one click). That keeps "the human made the call" true *after* interpretation, not only before.

## Status (2026-11-25)

| Phase | Status |
|---|---|
| 0 Recon | ✅ done |
| 1 Foundation + spikes | ✅ done (S1, S2, S4, S5, S7, S8, S9 pass; S3 not needed; S6 dropped) |
| 2 Orchestrator | ✅ done |
| 3 Pack + builder | ✅ done (DEMO-0001 LIVE) |
| 4 Notify + lifecycle | ✅ done; full E2E validated with DEMO-0002 |
| 5 Harden + showcase | 🟡 docs done; B9 (house rules + perks), B10 (JS check), build-failure card with retry/discard + fault injection, spa upsell (ADR-0007), dining tips from SharePoint via MCP (S10, ADR-0008, pack v5) done. Open: live E2E of all of it, run by someone else |

## Gate outcome (2026-11-22)

Approved by the human: tool installs; run as `<operator UPN>`; **all spikes and costs**; a **new Foundry resource**, with Bicep as the unified IaC; freedom to swap services.
Lead-engineer calls made under that latitude:

- **D3 → new dedicated namespace `cn-demo-concierge`** in `rg-demo-concierge` (unified IaC, teardown can't touch `<existing namespace>`).
- **Foundry in swedencentral** (Claude Hosted on Azure isn't offered in germanywestcentral). Keyless account (`disableLocalAuth: true`).
- D6 and D7 as recommended.
Still open: the Claude Marketplace attestation (org name, country), the Teams channel, the Form, approvers.

## Decisions needed from you (gate) — original list

| # | Decision | My recommendation |
|---|---|---|
| D1 | Let me install `aca` CLI (`aca-cli-v1.0.0-preview.5`) and the `connector-namespace` az extension. I reviewed both installers. Or run them yourself (commands below) | Install |
| D2 | Which identity runs the project? The current `az` login is a guest (`#EXT#`); `aca` says personal accounts are unsupported. The existing connection was consented by an `@<tenant domain>` work account | Use the work account for `az login`, both for `aca` and as connection owner (or a dedicated "Aurelia Concierge" service account, per C6) |
| D3 | Reuse `<existing namespace>` (children prefixed `dc-`, teardown removes only those) or create a dedicated namespace in `rg-demo-concierge` | Reuse |
| D4 | LLM: deploy **Claude Opus 5.5 (Hosted on Azure, Global Standard)** on a Foundry resource. This is a Marketplace subscription, billed per token. Options: existing `ai-service-kp` (swedencentral), or a new resource in `rg-demo-concierge` (cleaner teardown) | New resource in our RG, so teardown is clean |
| D5 | Approve the Phase 1 spike budget below | Approve |
| D6 | Approval UX order: card (C2-a) → thread reply (C2-c). Use the Entra approval page (C2-b) only with your sign-off, because the click leaves Teams | As stated |
| D7 | Packs as warm snapshots, Blob off the critical path (C5) | Yes |

Install commands, if you'd rather run them yourself (PowerShell):
```powershell
irm https://aka.ms/aca-cli-install-ps | iex                 # → ~\.aca\bin\aca.exe, adds to user PATH
irm https://aka.ms/connector-namespace-cli-install-ps | iex  # → az extension 'connector-namespace'
winget install jqlang.jq                                     # docs' snippets use jq
aca --version; aca auth status; aca doctor
```

## Phases

| Phase | Goal | Exit criteria (observed, not assumed) | Cost |
|---|---|---|---|
| **0. Recon** ✅ | Docs, versions, free spikes, FINDINGS / CHALLENGE / ADRs | This gate | Free |
| **1. Foundation-lite + critical spikes** | `scripts/up.sh` / `teardown.sh` (idempotent, `aca` + `az rest`, tags, `dc-` prefix). RG + sandbox group + MI; connections `dc-forms`, `dc-teams`, `dc-o365` (you consent); access policies; Foundry deployment (D4). Then spikes **S1, S8, S7, S2, S4** in that order, each with a README verdict | All five verdicts recorded; ADR-0001…0004 Accepted or revised; **gate if any fail** | Low (see below) |
| **2. Orchestrator** | FastAPI service, state store ADR, idempotency, Forms → summary card → approval → interpretation → confirm | A form submission reaches `AWAITING_APPROVAL` with a card; a click with free text reaches `CONFIRMED` with a schema-valid `BuildSpec`; replaying the same webhook 3× changes nothing | Low |
| **3. Pack + builder + app** | `packs/demo-bookings-small`, `bake-pack.sh` → snapshot (S9), builder from snapshot, Claude Code customise, smoke test (HTTP 200 + one NL booking), public OnDemand port (S5) | `CONFIRMED → LIVE` with a working URL; NL booking works in a browser; build time recorded | Low–medium (LLM tokens) |
| **4. Notify + lifecycle** | URL to Teams and Outlook; status timeline via `UpdateCardInConversation`; auto-suspend; `expires-at` sweep + `autoDeletePolicy` (C7) | Email received; builder suspends and resumes on first hit; expired builder deleted by sweep | Low |
| **5. Harden + showcase** | Failure paths (reject, ambiguous → clarify, build failure → FAILED card), egress-decisions talking point, Bicep for the stable parts, `DEMO_SCRIPT.md`, `ARCHITECTURE.md` (diagram plus threat model: self-approval, prompt injection from Forms), cost notes | Someone else runs DEMO_SCRIPT end to end | Low |
| *Stretch* | Post-go-live iteration ("make it dark mode") via snapshot + same URL | | |

## Phase 1 spike plan: what each step creates (approval asked at D5)

| Step | Creates | Billable? | Est. cost | Removed by |
|---|---|---|---|---|
| RG `rg-demo-concierge` (germanywestcentral), tags | RG | No | 0 | teardown |
| Sandbox group `sg-demo-concierge` + system MI | sandbox group | No compute; storage billing "coming soon" | ~0 | teardown |
| Spike sandboxes (2–4 at a time, 1 vCPU / 2 GiB, auto-suspend 60 s, deleted after each spike) | sandboxes | Yes, per core-second while running | cents–low € total | each spike + teardown |
| Connections `dc-forms`, `dc-teams`, `dc-o365` in the existing namespace | connections + ACLs | Per action executed | fractions of a cent per call | teardown (`dc-*` only) |
| Trigger configs `dc-forms-new-response` (webhook), possibly `dc-teams-keyword` (webhook) | triggerConfigs | Per trigger action | negligible | teardown (triggers first) |
| Role assignments: gateway MI and orchestrator group MI → Data Owner on **our group only** | RBAC | No | 0 | teardown |
| Foundry resource + `claude-opus-5-5` deployment (D4) | Cognitive Services account + Marketplace subscription | Per token | ~€1–5 for spikes | teardown (if new RG) |

Things I'll need from you during Phase 1 (never guessed): OAuth consent clicks for the three connections; which **team/channel**, **Form**, and **sender mailbox** to use (I'll list them via `dynamicInvoke` and ask); the **approver allow-list** (user object IDs).

## Spike order rationale
1. **S1** (InvokePort + OnDemand + payload): everything inbound depends on it.
2. **S8** (card wait-for-response callback): decides the approval architecture.
3. **S7** (keyless Claude in a sandbox): non-negotiable #5.
4. **S2** (outbound Teams/Outlook via gatewayConnections; also settles the CLI-vs-REST conflict in FINDINGS §10).
5. **S4** (orchestrator creates builders with its MI).
6. Later, in their phases: S5, S9 (Phase 3), S3 (only if S8 fails). S6 is dropped (C5).
