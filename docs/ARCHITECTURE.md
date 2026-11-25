# Architecture: Demo Concierge

An AI agent runs a real sales workflow: a prospect's request becomes a live, customized demo web app. A human
makes every decision that matters, in Microsoft Teams. Everything runs in **Azure Container Apps Sandboxes**.
Every Microsoft 365 interaction goes through a **Connector Namespace**, and **no credential exists in any
code, image or environment variable**. Aurelia Hotel Services is a fictional company.

Decisions behind this design: [decisions/](decisions/). Verified platform facts: [FINDINGS.md](FINDINGS.md).

---

## 1. Components and trust boundaries

```mermaid
flowchart LR
    PROSPECT(["Prospect<br/>web browser"])
    APPROVER(["Approver<br/>Microsoft Teams user"])

    subgraph M365["Microsoft 365 tenant"]
        FORM["Microsoft Forms<br/>Demo request form"]
        TEAMS["Microsoft Teams<br/>Hotel channel<br/>Workflows bot adaptive cards"]
        OUTLOOK["Exchange Online<br/>Outlook mailbox"]
        SPO["SharePoint Online<br/>Restaurants list<br/>edited by the hotel team"]
    end

    subgraph AZ["Azure subscription - resource group rg-demo-concierge"]
        ENTRA["Microsoft Entra ID<br/>Managed identities"]

        subgraph CN["Connector Namespace - cn-demo-concierge - Germany West Central"]
            CONN["Connections<br/>dc-forms - dc-teams - dc-o365<br/>OAuth tokens held here only"]
            TRIG["Trigger<br/>dc-forms-new-response"]
            MCP["MCP server<br/>SharePoint configurable connector<br/>tool sharepointonline_GetItems"]
        end

        subgraph SG["Azure Container Apps Sandbox Group - sg-demo-concierge - Germany West Central"]
            ORCH["Orchestrator sandbox<br/>FastAPI state machine + SQLite<br/>port 8443 events - Entra gated<br/>port 8081 card callbacks"]
            SNAP[("Snapshot<br/>pack-demo-bookings-small-v5")]
            BUILD["Builder sandbox - one per demo<br/>Claude Code + demo website<br/>no identity - egress denied<br/>port 8080 public - wakes on demand<br/>features: perks, spa extras, dining tips"]
            PROXY{{"Sandbox egress proxy<br/>injects tokens at the network edge"}}
        end

        subgraph FDY["Microsoft Foundry - fdy-demo-concierge - Sweden Central"]
            CLAUDE["Claude Opus 5.5<br/>Hosted on Azure<br/>API keys disabled"]
        end
    end

    PROSPECT -->|"1 submits request"| FORM
    FORM -->|"new response webhook"| TRIG
    TRIG -->|"2 HTTPS POST with managed identity - wakes sandbox"| ORCH
    ORCH -->|"summarize and interpret"| CLAUDE
    ORCH <-->|"connector calls - auth injected by proxy"| CONN
    CONN -->|"summary, confirm and status cards"| TEAMS
    APPROVER -->|"3 approve, adjust, confirm"| TEAMS
    TEAMS -->|"card response - single-use capability URL"| ORCH
    ORCH -->|"4 create builder via data plane"| BUILD
    SNAP -.->|"restore in about 2 s"| BUILD
    BUILD -->|"model calls with placeholder token"| PROXY
    PROXY -->|"managed identity token - Foundry host only"| CLAUDE
    CONN -->|"5 email demo link"| OUTLOOK
    OUTLOOK -->|"6 email"| PROSPECT
    PROSPECT -->|"7 opens demo URL"| BUILD
    BUILD -->|"8 where to eat - MCP tools/call, site and list pinned by code"| MCP
    MCP -->|"reads list as the connection owner"| SPO
    ENTRA -.->|"tokens for managed identities"| ORCH
    ENTRA -.->|"identity of namespace and sandbox group"| CN

    classDef m365 fill:#e8f1fb,stroke:#0f6cbd,color:#0b3a66
    classDef azure fill:#eef6ff,stroke:#0078d4,color:#003a6c
    classDef sandbox fill:#f3f9f1,stroke:#107c10,color:#0b3d0b
    classDef ai fill:#f6f0fb,stroke:#8661c5,color:#3b1f6b
    classDef person fill:#fff8e6,stroke:#c19c00,color:#4d3b00
    class FORM,TEAMS,OUTLOOK,SPO m365
    class CONN,TRIG,MCP,ENTRA azure
    class ORCH,BUILD,SNAP,PROXY sandbox
    class CLAUDE ai
    class PROSPECT,APPROVER person
```

**Trust boundaries:**
- **The orchestrator** holds the connector connections (Forms, Teams, Outlook) and its group's managed identity. It is the only component with side effects.
- **Builders** run AI-written code. They have **no identity inside and egress denied**, except one rule that lets the proxy add a token for the model host. Builders whose confirmed spec includes `dining-tips` also get **one** gateway connection: the SharePoint MCP server, called by the site's code with the site and list pinned (ADR-0008).
- **The prospect** only ever reaches a builder's public port.

## 2. End-to-end sequence (observed timings from the DEMO-0002 run)

```mermaid
sequenceDiagram
    autonumber
    actor P as Prospect
    participant F as Microsoft Forms
    participant CN as Connector Namespace
    participant O as Orchestrator sandbox
    participant C as Claude on Foundry
    participant T as Microsoft Teams
    actor A as Approver
    participant B as Builder sandbox
    participant X as Outlook

    P->>F: Submit demo request
    F->>CN: Webhook - new response
    CN->>O: POST /events/forms with managed identity - sandbox wakes
    O->>CN: Get response details
    O->>C: Summarize request and suggest pack
    O->>T: Approval card - 14 s after submit
    A->>T: Approve with free-text instructions
    T->>O: Card callback with responder identity
    O->>C: Interpret instructions into a BuildSpec
    O->>T: Here is what I understood - confirm card
    A->>T: Adjust, then Confirm and build
    T->>O: Card callback
    O->>B: Create from warm snapshot - running in about 2 s
    O->>B: Run Claude Code on the spec
    B->>C: Model calls - token injected by egress proxy
    O->>B: Run smoke test independently
    O->>B: Open public port - wakes on demand
    O->>T: LIVE link and timeline - 152 s build
    O->>CN: Send email
    CN->>X: Email from the sender mailbox
    X->>P: Demo link
    P->>B: Open demo and book with the AI assistant
    Note over B: Suspends after 10 idle minutes, wakes in under 1 s, expired after DEMO_KEEP_DAYS (1 day)
```

## 3. Demo state machine

```mermaid
stateDiagram-v2
    [*] --> RECEIVED: form webhook
    RECEIVED --> SUMMARIZED: agent summary
    SUMMARIZED --> AWAITING_APPROVAL: approval card posted
    AWAITING_APPROVAL --> APPROVED: human approves
    AWAITING_APPROVAL --> CHANGES_REQUESTED: human requests changes
    AWAITING_APPROVAL --> REJECTED: human rejects
    CHANGES_REQUESTED --> SUMMARIZED: agent revises
    APPROVED --> INTERPRETING
    INTERPRETING --> AWAITING_CONFIRMATION: valid BuildSpec
    INTERPRETING --> CLARIFYING: ambiguous or outside catalog
    CLARIFYING --> INTERPRETING: human answers
    AWAITING_CONFIRMATION --> INTERPRETING: human adjusts
    AWAITING_CONFIRMATION --> CONFIRMED: human confirms
    AWAITING_CONFIRMATION --> CANCELLED: human cancels
    CONFIRMED --> BUILDING
    BUILDING --> LIVE: smoke test passed and URL verified
    LIVE --> EXPIRED: after 1 day or operator expire - sandbox deleted
    BUILDING --> FAILED: smoke test or agent failed - failed card posted
    FAILED --> CONFIRMED: human retries - same spec, max 3 attempts
    FAILED --> DISCARDED: human discards - sandbox deleted
    REJECTED --> [*]
    CANCELLED --> [*]
    EXPIRED --> [*]
    DISCARDED --> [*]
```

Every arrow labelled "human …" is a **button click** checked against the approver allow-list. The model never
moves the state machine. It only produces summaries, interpretations and code, which code then validates.

## 4. Identity and credentials: who calls what, and how

| Caller → callee | Authentication | Secret in code/env? |
|---|---|---|
| Forms → Connector Namespace | OAuth connection `dc-forms` (consented once by a human) | No: stored in the namespace |
| Namespace trigger → orchestrator `:8443` | Namespace **managed identity**, Entra-gated sandbox port (object-ID allow-list); the proxy validates and strips the token | No |
| Orchestrator → Teams / Forms / Outlook | `gatewayConnections`: the sandbox proxy injects a Bearer from the **sandbox group MI** | No |
| Orchestrator → Claude (Foundry) | Sandbox group MI → `IDENTITY_ENDPOINT` → Entra token (`Cognitive Services User`); account has `disableLocalAuth` | No |
| Orchestrator → sandbox data plane (create builders) | Sandbox group MI with **SandboxGroup Data Owner on its own group only** | No |
| Teams card click → orchestrator `:8081` | **Single-use 192-bit capability URL** (Teams can't present Entra tokens), plus messageId, state and approver checks | Token hash only, in SQLite |
| Builder (Claude Code + demo site) → Claude | Placeholder token; **egress Transform rule** replaces `Authorization` with an MI token for the Foundry host only. `identitySettings: none`, so code inside can't mint tokens | No |
| Demo site → SharePoint (dining tips) | Connector Namespace **MCP server** as a `gatewayConnection` of that builder only; the proxy adds the auth (spike S10). Site and list are pinned in code; only whitelisted columns are kept | No |
| Prospect → demo site | Anonymous OnDemand port (rate-limited: 40 messages per IP per hour, 500 per day) | No |

## 5. Threat model (main risks and mitigations)

| Threat | Mitigation |
|---|---|
| **The agent approves its own work** | Approval and confirmation are Teams **button clicks**; the state machine accepts them only from allow-listed Entra object IDs. The LLM has no tools and can't post, email or transition state |
| **Prompt injection via form text or instructions** | Form/Teams text is wrapped as data and the system prompt forbids following it; the agent flags suspicious text in `concerns`. Outputs are schema-validated plus a deterministic **catalog guard** (pack, room range, features) |
| **Forged card callback** (anonymous port) | Per-card single-use random path; must match messageId, demo, card kind and expected state; responder must be an approver; a **second confirmation card** with a fresh token is needed before any build |
| **Malicious or buggy AI-generated code in the builder** | Builder has **no identity, no connections, egress denied** (only the model host), and runs in its own microVM. The orchestrator runs the smoke test itself before publishing |
| **Credential theft from a sandbox** | Nothing to steal: no keys exist (Foundry local auth disabled), connector tokens live in the namespace, and MI tokens are injected outside the sandbox |
| **Self-approval through bot messages** | Agent messages are posted as the **Workflows (Flow) bot**, not as the human; approvals are card clicks, not message parsing |
| **PII spread** | Form answers stay in the orchestrator's SQLite; Teams shows the email masked (`p***@…`); nothing is committed to git |
| **Cost abuse of public demos** | Per-IP and daily rate limits on the assistant; builders suspend when idle and expire after 1 day (`DEMO_KEEP_DAYS`) |
| **Public guest steers the SharePoint read** ("read the HR site") | The model never writes MCP arguments: code pins site and list and calls the tool; the model only sees whitelisted restaurant columns (the editor's name and email are dropped). List text is marked as data in the prompt |
| **Duplicate or replayed events** | Idempotency on (formId, responseId); tokens consumed atomically; transitions require the expected current state |

## 6. Cost notes (observed, November 2026)

| Item | Observed | Notes |
|---|---|---|
| Summary (Claude Opus 5.5) | ~2.3k input / 0.5k output tokens | about $0.02 per request |
| Interpretation | ~3.2k / 0.9k tokens | about $0.03 per round (each Adjust is another round) |
| Builder agent (Claude Code) | **$0.26–0.48**, 53–135 s | Depends on how much the spec changes |
| Demo-site assistant | a few cents per conversation | Effort `low`, rate-limited |
| Orchestrator sandbox | 1 vCPU / 2 GiB, billed only while running | Suspends after 5 min idle; every event wakes it |
| Builder sandbox | 2 vCPU / 4 GiB while running | Suspends after 10 min idle (verified); expired by the sweep after `DEMO_KEEP_DAYS` (1); platform auto-delete the same interval after stopping |
| Connector Namespace | per connector or trigger action | A few dozen actions per demo |
| Idle cost | about zero compute | Snapshots and images: storage billing "coming soon" per docs |

**Typical end-to-end cost per demo:** about **$0.40–0.70** in model tokens plus a few minutes of sandbox compute.
Prices: Claude on Foundry bills at Anthropic list rates via Azure Marketplace; sandbox and connector rates are on
the Container Apps and Logic Apps pricing pages.

## 7. Repository map

| Path | What |
|---|---|
| `azure.yaml`, `hooks/` | azd entry point; hooks create the sandbox group, handle consent and ID picking, bake, deploy, and clean up |
| `infra/` | Bicep: `main.bicep` (subscription scope, azd) → `resources.bicep` (namespace, connections, ACLs, roles, Foundry + Claude) |
| `scripts/deploy-orchestrator.sh` | Upload code and config, (re)start, set ports, repoint the Forms trigger |
| `scripts/bake-pack.sh` | Pack → warm snapshot (`pack-<id>-v<version>`) |
| `scripts/connect.sh`, `list-ids.sh` | OAuth consent links and attach; discover team, channel and form IDs |
| `scripts/admin.sh`, `demo-access.sh` | Operator calls; take demo URLs offline and back |
| `scripts/up.sh`, `teardown.sh` | The same without azd |
| `orchestrator/` | State machine, LLM functions, connectors, builder, data-plane client, tests |
| `packs/` | Catalog + `demo-bookings-small` template, builder brief and smoke test |
| `tools/mcp_probe.py` | Minimal MCP client to test a Connector Namespace MCP server from a sandbox |
| `samples/` | Fictional restaurant data for the SharePoint MCP feature |

## 8. Prompt for an image-generation model

> Create a clean, professional **Azure architecture diagram** in the official Microsoft Azure icon style, on a white
> background with light grouping boxes, from the Mermaid diagram in section 1. Use the official icons for
> Microsoft Forms, Microsoft Teams, Exchange Online/Outlook, Microsoft Entra ID, **Azure Container Apps** (for the
> sandbox group and each sandbox), **Logic Apps / connectors** (for the Connector Namespace) and **Microsoft
> Foundry** (for Claude). Draw three nested boundaries: "Microsoft 365 tenant", "Azure subscription:
> rg-demo-concierge", and inside it "ACA Sandbox Group". Number the main flow 1–7 along the arrows. Highlight the
> builder sandbox with a lock badge labelled "no identity · egress denied" and the egress proxy with a key badge
> labelled "tokens injected at the edge". Title: "Demo Concierge: human-approved AI demo factory on Azure Container
> Apps Sandboxes". Fictional brand: Aurelia Hotel Services. No real company logos other than Microsoft service icons.
