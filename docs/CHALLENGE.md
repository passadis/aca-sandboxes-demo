# CHALLENGE — critique of the Build Brief (Phase 0)

Evidence for every claim is in [FINDINGS.md](FINDINGS.md) (section numbers in brackets).
Proposed decisions are in [decisions/](decisions/) as **Proposed** ADRs awaiting the Phase 0 gate.

## Verdict: is it realistic?

**Yes. Every building block exists and is documented as of Nov 2026, but the brief's event and approval mechanics are wrong in ways that would have stalled Phase 3.** Sandboxes have a non-preview ARM API (`2026-07-01`) [§2], the Connector Namespace SDK went GA on 2026-11-16 [§1], and Claude on Foundry accepts Entra tokens, so a fully keyless agent is possible [§6].

The three biggest risks, in order:

| # | Risk | Why it matters | Mitigation |
|---|---|---|---|
| R1 | **Capturing the human's approval.** The brief relies on `OnNewChannelMessage`, which is a *polling* trigger on top-level messages and very likely misses thread replies [§5] | The approval gate *is* the demo | Adaptive-card approval (C2); webhook triggers as a fallback |
| R2 | **Getting events into the sandbox with their payload.** ShellCommand callbacks don't receive the payload. The Forms trigger sends only `responseId` and the connector has no list action [§4, §5] | With the brief's default, the orchestrator can't even learn which form response arrived | InvokePort to an OnDemand, Entra-gated orchestrator port (C1) |
| R3 | **Tenant prerequisites.** The current `az` identity is a guest; `aca` rejects personal accounts. Flow bot cards depend on Teams admin policy. There is no Claude deployment yet [§9] | Blocks every live spike | Human decisions D1–D4 in [PLAN.md](PLAN.md) |

Nothing here forces a change to a non-negotiable, except one *optional* fallback (C2-b) that would move the approval click from Teams into a browser. That needs your explicit approval before we use it.

## Factual errors in the brief

| Brief says | Actually | Evidence |
|---|---|---|
| Forms trigger is `OnNewResponse` / `OnFormResponse` | Only `CreateFormWebhook` exists; payload is `responseId` only | [§5] |
| `OnNewChannelMessage` is *the* Teams trigger for approval replies | It's a polling trigger on channel root messages. `WebhookNewMessageTrigger` and `WebhookKeywordTrigger` also exist | [§5] |
| ShellCommand is the default and InvokePort the fallback | Reversed for this use case: only InvokePort delivers the payload | [§4] |
| InvokePort needs a running sandbox | Ports support `activationMode: OnDemand`, which resumes the sandbox on request | [§2] |
| Agent runtime option (a) `--disk claude` | That disk reads `ANTHROPIC_API_KEY`, a raw key, which breaks non-negotiable #5 as written. Claude Code on Foundry with managed identity avoids it | [§2, §6] |
| Option (b) `--disk copilot` | Needs a `github_pat_` token, same problem | [§2] |
| Read-only Blob BYO mount for packs | Read-only is portal-only, and the BYO auth mechanism is undocumented | [§2] |
| Auto-delete "after N days" | Exists only as an SDK policy that deletes *stopped* sandboxes after an interval. A frequently visited demo never stops, so it never deletes | [§2] |
| Sandboxes are "in preview" | ARM offers `2026-07-01`; the docs no longer label it preview | [§2] |

## Challenges and alternatives

### C1. Event delivery: one OnDemand HTTP orchestrator, not ShellCommand handlers  → ADR-0001
- **Options:** (a) ShellCommand per trigger, as in the brief. (b) InvokePort to a FastAPI service in the orchestrator sandbox, port `activationMode: OnDemand`, Entra auth admitting only the gateway MI. (c) Trigger to an Azure Function, which then calls the sandbox. That adds non-sandbox compute and blurs non-negotiable #1.
- **Recommendation: (b).** It is the only option that receives the Forms `responseId`. It gives one place for idempotency (keyed on `responseId` and `DEMO-####`) and one Entra-protected ingress, and the sandbox still suspends to zero between events. Memory-mode suspend keeps the process alive across resume, so we don't need a cold-start framework.
- **Risk to spike (S1):** the exact envelope, whether CLI or REST can set Entra object IDs plus OnDemand on a port, and wake latency against the namespace's callback timeout.

### C2. Approval UX: an adaptive card with buttons plus free text, not parsing "Approved" out of prose  → ADR-0002
The brief has the LLM read *"DEMO-0042 Approved, use …"* and decide it was approved. That puts the gate's truth inside a probabilistic interpreter, which sits uncomfortably next to non-negotiable #4.
- **Options:**
  - **(a) `PostCardAndWaitForResponse`** (Flow bot). The card shows the summary, suggested pack and correlation ID, plus **Approve / Request changes / Reject** buttons and an **"Instructions for the agent"** text box. The callback (`notificationUrl`) goes to our orchestrator port and carries the responder's identity and inputs. The **approval is a deterministic, attributable button click**. The **agent interprets only the free text** into a `BuildSpec` (non-negotiable #3), then posts its interpretation with a second confirm card.
  - **(b)** The card's Action.OpenUrl opens an **Entra-gated approval page** served by the orchestrator (`port add --auth entra --allow-principal <approver oids>`). This doesn't depend on the Flow bot and shows off sandbox ingress auth, but the click happens in a browser, not in Teams, so **non-negotiable #4 would need your sign-off**.
  - **(c)** Thread reply as in the brief, caught by `WebhookKeywordTrigger` / `WebhookNewMessageTrigger` (S3). The LLM extracts intent, **and** a deterministic check requires an approve verb, the `DEMO-####` ID, and a sender who is not the bot and is on an approver allow-list.
- **Recommendation: (a), with (c) as the fallback that keeps the gate in Teams.** Spike S8 decides: we need to know whether the Flow bot works in this tenant and whether the callback can reach an Entra-gated port. If it can't, the card callback may need an anonymous port with an unguessable per-demo path, which is acceptable for a demo but must be recorded in the ADR.

### C3. Orchestrator = deterministic state machine; the agent is where judgement is  → ADR-0003
The brief puts "the agent" inside the long-lived orchestrator. If that agent has Teams or Outlook tools (for example the namespace MCP servers), **it can email the customer or claim approval before a human acts**. That turns a guardrail into a prompt-injection target, and Forms text is untrusted input.
- **Options:** (a) A fully agentic orchestrator with connector tools. (b) Deterministic code owns the state machine and **every side effect**; the LLM is called as narrow functions with strict JSON-schema outputs (`summarize(form)`, `interpret(instructions, catalog) → BuildSpec | Clarification`); the *builder* is a real coding agent (Claude Code headless) with no connector access at all. (c) A Foundry Agent Service agent outside the sandboxes driving them through the SDK. That's another runtime and identity surface, and the build no longer visibly happens in the sandbox.
- **Recommendation: (b).** It's still clearly agentic where viewers can see it: the summary, the interpretation echo, clarifying questions, and Claude Code building and smoke-testing the app live. It's also safe, because the agent physically can't send mail or approve. Rejected: Claude **Managed Agents** (Anthropic-hosted sandbox, which violates #1, and isn't on Foundry anyway) and (c) for now.

### C4. Keyless LLM: Claude on Foundry with the sandbox group's managed identity  → ADR-0004
- **Options:** (a) `claude` disk plus an API key (violates #5). (b) **Claude Code with `CLAUDE_CODE_USE_FOUNDRY=1`** and Azure default credential, which picks up the sandbox's `IDENTITY_ENDPOINT` managed identity. (c) The strongest story: the builder runs with `identitySettings.lifecycle: none` (no token obtainable inside), and an egress **Transform rule with `managedIdentityRef`** injects `Authorization: Bearer` for `*.services.ai.azure.com` only, so *nothing* in the builder can mint a token. (d) The existing `gpt-5` deployment (keyless today, no new resource), at the cost of switching the agent runtime away from Claude Code.
- **Recommendation: (b) for the orchestrator's LLM calls, aiming for (c) for builders**, which then also get deny-default egress (package registry plus Foundry only). Default model **`claude-opus-5-5`** (Hosted on Azure). Whether summarisation uses a cheaper model (`claude-haiku-5-5`) is your call. **Needs a Claude deployment, which is billable: decision D4.**

### C5. Packs as warm snapshots; Blob off the critical path  → ADR-0005
- **Options:** (a) Read-only Blob BYO mount plus copy, as in the brief: two undocumented behaviours [§2], and `npm ci` still runs on every build. (b) Packs live in this repo (`packs/`), and `scripts/bake-pack.sh` boots a sandbox, writes the template, runs `npm ci` and a smoke build, then **snapshots** it as `pack-demo-bookings-small@vN`. A builder is `aca sandbox create --snapshot …`: seconds, everything warm. (c) A custom OCI disk image, which needs a registry (ACR is billable) and a Docker build pipeline.
- **Recommendation: (b).** It drops S6, speeds builds, showcases snapshots (the brief's own "exceptional" item), and the catalog `index.json` still lives in the repo for the agent. If you want "assets in Blob" for the narrative, mount a platform-managed `AzureBlob` group volume for brand images only. That's optional.

### C6. Who speaks in Teams: self-approval and attribution risk
If the Teams connection posts as **User**, every agent message appears as the human who consented. Worse, a message trigger could read the bot's own post as a human reply. **That's a self-approval path.**
- **Recommendation:** post as **Flow bot** wherever the operation allows it. Otherwise use a dedicated fictional service account ("Aurelia Concierge") for the Teams and Outlook connections. Every inbound reply is filtered on `from.user.id ≠ connection owner` and checked against an approver allow-list. This goes in the threat model in ARCHITECTURE.md.

### C7. There is no scheduler, so approval reminders and "auto-delete after N days" need a design
The orchestrator suspends when idle, so in-process timers don't fire. Connector Namespace has no schedule trigger, and polling triggers only call back when items exist.
- **Options:** (a) Sweep on every inbound event, plus SDK `autoDeletePolicy` for stopped builders, plus `scripts/sweep.sh`. (b) A polling trigger used as a heartbeat (fires only when data exists, so it's unreliable). (c) A tiny external timer (Logic App or Function), which is non-sandbox compute. (d) Keep the orchestrator running: about the cost of a small always-on core.
- **Recommendation: (a)** for the MVP, with label `expires-at=<epoch>` on every builder. Reminders become "on next event" or are dropped. Revisit (c) only if you want reminders in the demo.

### C8. Reorder phases: spikes before IaC
The brief writes Bicep for the whole foundation (Phase 1) *before* the spikes (Phase 2) that may change it. Connections can't be fully IaC'd anyway (OAuth consent), and sandbox-group features (identity at create, connector attach) move fast.
- **Recommendation:** Phase 1 = idempotent `scripts/up.sh` / `teardown.sh` using `aca` + `az rest`, then the critical spikes straight away. Bicep comes in hardening, for the stable parts (RG, storage, sandbox group), once the shapes are proven. See [PLAN.md](PLAN.md).

### C9. Namespace reuse and the teardown boundary
CLAUDE.md says `teardown.sh` removes *everything*, but the only namespace is pre-existing and shared (it holds a Work IQ Teams MCP connection).
- **Recommendation:** reuse `<existing namespace>` (same region as the sandbox group, germanywestcentral). Prefix every child we create with `dc-` and tag where tags are supported. Teardown deletes only `dc-*` triggers, access policies and connections, then the dedicated RG `rg-demo-concierge` (sandbox group, storage). The alternative is a fresh namespace in our RG, giving a clean teardown at the cost of a second namespace. **Decision D3.**

### C10. Builder least privilege
The brief doesn't say what builders can reach.
- **Recommendation:** builders get **no connector connections** (immutable at create, so they can never gain them), deny-default egress (npm registry, Foundry), an anonymous port only for the customer URL, and an `expires-at` label. The orchestrator alone holds connections (Forms, Teams, Office 365) and Data Owner on its own group, the scope it needs to create builders (S4).

## Ideas considered and parked
- **Namespace MCP servers for the agent:** keyless when attached to a group, but they give the LLM direct side-effecting tools (see C3). Parked; a read-only Teams MCP tool for "read the thread" could come back later.
- **Work IQ Teams MCP** (already connected): same reasoning. It's a useful tool for read-only context gathering.
- **Office 365 `SendApprovalMail`:** an email-based approval fallback. Off-brief (approval must be in Teams).
- **Live status timeline in the Teams thread:** cheap with `UpdateCardInConversation`. Planned for Phase 4.
- **Egress allow-list as a safety story:** adopted (C10). It doubles as a demo talking point with `aca sandbox egress decisions`.

## What would make me change course
- S8 fails (Flow bot blocked, or callback can't be authenticated) → C2 fallback (c).
- S1 fails (InvokePort can't be auth'd or woken) → trigger to ShellCommand that runs a *poller* reading responses via `GetFormResponseById` with increasing IDs. Ugly; Forms response IDs are sequential, which is unverified.
- S7 fails (the MI chain doesn't see the sandbox identity) → pass `ANTHROPIC_FOUNDRY_AUTH_TOKEN` minted by the orchestrator per build (a short-lived token, not a stored key), or the egress-injection variant.
- S4 fails (MI can't create sibling sandboxes) → builders become processes and ports inside the orchestrator (the brief's fallback). That weakens the isolation story.
