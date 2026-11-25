# Build Brief — "Demo Concierge"
*An autonomous, human-guided demo factory on Azure Container Apps Sandboxes and Connector Namespace*

> **Status of this document:** a starting hypothesis, not a spec. It was written from the docs as
> they stood in Nov 2026, before anything was run. Sections marked **[VERIFY]** are assumptions.
> Sections marked **[OPEN]** are deliberately undecided. You (Claude Code) are expected to
> research, test, push back and improve it. Record changes as ADRs in `docs/decisions/`.

---

## 1. Mission
Show what it looks like when **an AI agent runs a real business workflow on its own while a human
steers it at the moments that matter**. Build that on two new Azure capabilities:

- **Azure Container Apps Sandboxes** (`Microsoft.App/sandboxGroups`): isolated microVMs that
  start in under a second, suspend and resume with full state, scale to zero, and have an egress
  proxy that can inject credentials, plus ingress ports with public HTTPS URLs.
- **Connector Namespace** (`Microsoft.Web/connectorGateways`): managed connections to 1,400+
  services (Forms, Teams, Outlook, SharePoint, Blob…). It offers triggers, actions and MCP servers,
  and holds the credentials so sandboxes never see them.

### The story we're demoing
1. A prospect of **Aurelia Hotel Services** (fictional) fills in a **Microsoft Form** saying
   which demo app they'd like to see.
2. An **agent** reads the response, checks which build packs are available, and posts a summary
   to a **Teams** channel. The summary includes a suggested pack and a correlation ID.
3. A **human** replies in plain language, for example:
   *"DEMO-0042 Approved, use the demo-bookings-small pack with 5 sample rooms for the automated
   booking system with AI natural language."*
4. The agent **interprets** the reply into a structured build plan, posts back what it
   understood, then **builds the demo app in a sandbox** from helper assets stored in **Blob**.
5. The agent exposes the app on a **public URL** and sends it to Teams and, through **Outlook**,
   to the customer.
6. The sandbox **auto-suspends** when idle and is **auto-deleted** after N days.

**Success means a non-technical viewer watches the run and understands three things:** the
agent did the work, the human made the call, and the credentials never touched the code.

---

## 2. Known facts (from docs; still re-verify the ones you rely on)
| Fact | Source |
|---|---|
| A sandbox group is the regional top-level resource. It shares VNet, identity, disk images, volumes, secrets and connectors | sandboxes.azure.com/docs/sandboxes/sandbox-groups |
| You need **Container Apps SandboxGroup Data Owner** to manage sandboxes | learn.microsoft.com/azure/container-apps/sandboxes-overview |
| Connectors attach at **group** level (`aca sandboxgroup connector add --connection-id … --authorization system`). The group needs an identity | sandboxes.azure.com/docs/sandboxes/connectors |
| Each **sandbox opts in** at create time with `--connection-id` (max 10). The choice is **immutable** | same |
| `gatewayConnections` let sandbox code call a connection's runtime URL. The proxy injects Bearer auth | github.com/Azure/Connectors → plugin/skills/aca-sandboxes |
| Trigger callbacks: `ShellCommand` / `ExecuteCommand` (auto-resume, regional host, RBAC on group) or `InvokePort` (running sandbox, port auth) | same |
| Forms trigger: `OnNewResponse` / `OnFormResponse`. Teams trigger: `OnNewChannelMessage` | same |
| Direct actions go through `dynamicInvoke` with method and path taken from the connector's Swagger | same |
| Ports: `aca sandbox port add -l name=<label> --port 8080 --anonymous -o json` returns `url`. Bind to `0.0.0.0` | sandboxes.azure.com/docs/sandboxes/sandbox/ports |
| Volumes: Azure Blob, Azure Blob BYO, Data Disk. Mounts can be read-only | sandboxes.azure.com/docs/sandboxes/volumes |
| Lifecycle: auto-suspend on idle, suspend mode (memory or disk), auto-delete after N days stopped | sandboxes-overview |
| SDKs: Python, TypeScript, .NET (sandboxes). C#, Node, Python (connectors) | both overviews |

## 3. Open questions to prove first (spikes)
Each one becomes `spikes/Sx-name/README.md`: hypothesis → command → observed result → verdict.

| # | Question | Why it matters | Fallback if it fails |
|---|---|---|---|
| S1 | How does a **trigger payload reach the handler** (args, env, file, stdin)? What is the exact `triggerConfigs` body? | The whole event chain depends on it | `InvokePort` to a small HTTP listener in the orchestrator |
| S2 | Can sandbox code **post to Teams and send Outlook mail** through `gatewayConnections`? | Core output path | Call from outside with `dynamicInvoke` |
| S3 | Does `OnNewChannelMessage` fire for **replies in a thread** or only for new top-level posts? What does it return? | Shapes the approval UX | Tell humans to post a new message with the ID, **or** see S8 |
| S4 | Can the **orchestrator sandbox create builder sandboxes** using the group's managed identity (SDK/CLI from inside)? | Per-demo isolation | Build inside the orchestrator, one process and port per demo |
| S5 | Does the **public port URL survive suspend and resume**? What happens on the first request to a suspended sandbox? | Customers will open links later | Keep demo sandboxes running for a while, or resume when the link is opened |
| S6 | Can a **Blob BYO volume** be mounted read-only and read quickly enough to copy a template? | Pack mechanism | Download through the Blob connector or the SDK at build time |
| S7 | How does the **agent inside the sandbox reach its LLM** without a raw key in the sandbox (egress credential injection, managed identity to Foundry, other)? | Non-negotiable #5 | Agent runs outside the sandbox and drives it through SDK exec |
| S8 | Is there a richer approval UX: **adaptive cards / approval actions** through Connector Namespace, a hosted Teams MCP server, or Forms-as-approval? | Polish for the demo | Channel-message approval with the correlation ID (default) |
| S9 | Which **disk image** suits the builder best (`claude`, `copilot`, Ubuntu, or a custom OCI image with Node and a cached `node_modules`)? | Build speed | Custom image via a private registry |

**Do S1, S2, S4 and S7 first.** They are the most likely to force an architecture change.

---

## 4. Starting architecture (hypothesis; change it if the spikes say so)

```
 Microsoft Form ──(Forms trigger)──►  ┌───────────────────────────────┐
                                      │  ORCHESTRATOR sandbox          │
 Teams channel  ──(Teams trigger)──►  │  long-lived, auto-suspend      │
        ▲                             │  • agent: summarize, interpret │
        │ post summary / interp / URL │  • state machine per DEMO-ID   │
        └──────(Teams action)─────────│  • creates builder sandboxes   │
                                      └──────────────┬────────────────┘
 Outlook ◄──(Office 365 action)── URL to customer    │ create + exec
                                                     ▼
                     ┌──────────────────────────────────────────────┐
  Blob "packs" ─────►│  BUILDER sandbox per DEMO-ID                 │
  (read-only mount)  │  • agent builds the app from pack + spec     │
                     │  • serves on :8080 → public URL              │
                     │  • auto-suspend; auto-delete after N days    │
                     └──────────────────────────────────────────────┘
        All connector auth: Connector Namespace connections → gatewayConnections / proxy
```

**State machine per demo** (stored in Blob JSON or Table Storage; **[OPEN]**):
`RECEIVED → SUMMARIZED → AWAITING_APPROVAL → (REJECTED | CHANGES_REQUESTED → AWAITING_APPROVAL | APPROVED) → BUILDING → LIVE → EXPIRED`, with `FAILED` reachable from any stage.
Each transition posts a short status update to the Teams thread, so the human can always see where things stand.

**Agent responsibilities** (the "agentic" part, and the thing to make impressive):
- Summarize the form into a scannable Teams message: who, what they want, which pack the agent
  suggests and why, and anything that looks unclear.
- Turn the human's free text into a `BuildSpec` (JSON-schema validated): pack, parameters,
  features, branding and notes. If something is ambiguous, **ask in the thread** instead of guessing.
- **Echo its interpretation** before building ("Building: pack=demo-bookings-small, rooms=5,
  features=[nl-booking]…") so the human can correct it.
- Build, run its own smoke test (HTTP 200 plus one natural-language booking round trip), and
  only then publish the URL.
- **[OPEN] stretch:** let the human iterate after go-live with a reply like
  *"DEMO-0042 make it dark mode and add a spa package"* → the agent snapshots the sandbox,
  applies the change, and keeps the same URL if S5 allows.

**[OPEN] agent runtime.** Options to weigh in an ADR:
- (a) Claude Code headless inside the sandbox (`--disk claude`).
- (b) Copilot inside (`--disk copilot`, which gets an MCP config written for it).
- (c) A Foundry Agent Service agent outside that drives the sandbox through the SDK.
- (d) A small custom agent loop using an LLM SDK.

Weigh speed, robustness, how clearly the demo shows the agent at work, and how credentials are handled.

---

## 5. Helper packs in Blob (starting proposal)
```
packs/
  index.json                      # catalog the agent reads to suggest a pack
  demo-bookings-small/
    manifest.json                 # name, description, params schema, build + run commands
    template/                     # React + API starter (or a prebuilt OCI image reference)
    seed/rooms.sample.json        # parameterized sample data
    assets/                       # logos, hero images, palette (original or generated, no brands)
  demo-concierge-chat/ …
  demo-spa-upsell/ …
brand/aurelia/                    # fictional brand kit shared by all packs
```
`manifest.json` should say which parameters exist (e.g. `rooms: 1–20`), so the agent can
validate what the human asked for. **[OPEN]** Should packs be source templates, prebuilt
container images, or **sandbox snapshots**? Snapshots could give the fastest builds and make a
good showcase, so test them.

## 6. The demo app (Aurelia Hotel Services)
Minimum for `demo-bookings-small`:
- A landing page with the fictional brand, a room gallery (N rooms from the seed) and availability.
- **Natural-language booking**: e.g. *"a sea-view double for two, next Friday to Sunday, under
  €200 a night"* → parsed into a structured booking → confirmed in the UI. The LLM call follows
  the same no-raw-credentials rule (S7).
- An in-memory or SQLite store is fine. No real payments.
- A visible footer: "Demo — fictional company — generated for DEMO-0042".

---

## 7. Phases and exit criteria
| Phase | Goal | Exit criteria (proven, not assumed) |
|---|---|---|
| **0. Recon & challenge** | Read docs, check tooling versions, run the cheapest spikes. Write `docs/FINDINGS.md` and `docs/CHALLENGE.md` | CHALLENGE.md lists at least 3 real alternatives or improvements to this brief, with a recommendation. **Human gate: present a revised plan and wait for approval** |
| **1. Foundation** | IaC (Bicep preferred **[OPEN]**) for the resource group, sandbox group plus identity, connector namespace, storage plus packs container, roles. Connections for Forms, Teams and Office 365 (human does the OAuth consent) | `scripts/up.sh` and `scripts/teardown.sh` are idempotent. All connections show `Connected` |
| **2. Spikes** | Finish S1–S9 | Each spike has a verdict. ADRs written for the changes they force |
| **3. Orchestrator** | Triggers wired, state machine, Teams summary, approval parsing, interpretation echo | A form submission reaches `AWAITING_APPROVAL` in Teams. A reply reaches `APPROVED` with a valid `BuildSpec`. Duplicate events are harmless |
| **4. Builder + app** | Pack loading, agent build, smoke test, public port | `APPROVED → LIVE` with a working URL, and NL booking works in the browser |
| **5. Notify + lifecycle** | URL to Teams and Outlook, auto-suspend, auto-delete, reminder if approval waits too long | Email received, and the sandbox suspends and resumes as designed |
| **6. Harden + showcase** | Failure paths (rejection, ambiguous reply, build failure), `docs/DEMO_SCRIPT.md`, `docs/ARCHITECTURE.md` with a diagram, cost notes | A different person runs the demo end to end from the script |

You may reorder, merge or split phases. Say why in an ADR.

## 8. Where to look (start here, don't stop here)
- Sandboxes docs: https://sandboxes.azure.com/docs/sandboxes (connectors, triggers, ports, volumes, egress, snapshots, SDK pages)
- Sandboxes on Learn: https://learn.microsoft.com/azure/container-apps/sandboxes-overview and `sandboxes-get-started`
- Connector Namespace: https://learn.microsoft.com/azure/connector-namespace/connector-namespace-overview, plus the portal at https://connectors.azure.com
- `Azure/Connectors` repo, especially `plugin/skills/aca-sandboxes/` (`trigger-setup.md`, `handler-guide.md`, `trigger-flow.md`, `swagger-discovery.md`). Consider installing its plugin and skills.
- Connector Swagger for each operation's name and parameters (`?export=true` metadata, as described in `swagger-discovery.md`)
- Microsoft Tech Community posts on Connector Namespace GA and Sandboxes in VS Code (Nov 2026) for newer features

## 9. Things that would make this exceptional (optional; pick what earns its place)
- Snapshot-based "warm packs" so builds take seconds.
- A live **status timeline** in the Teams thread with timings for each stage.
- Rejected or edited interpretations are logged and fed back to improve the next summary.
- An egress allow-list on builder sandboxes (only the package registry, the LLM endpoint and the
  connector runtime), shown in the demo as a safety story.
- Ingress auth through Entra ID for internal previews, with an anonymous URL only for the customer copy.
- A dashboard of demos by state, built from the state store.
