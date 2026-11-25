# FINDINGS — verified facts (Phase 0)


> Evidence tags like S1–S10 refer to throwaway spikes run during the build. Their conclusions and the commands that proved them are recorded here; the raw spike folders (with tenant-specific output) aren't published.

Running log of facts this project relies on, each with the evidence that proved it.
Newest phase on top. **Prefer `[OBS]` over everything else**; docs and skills disagree in places (see §10).

| Tag | Meaning |
|---|---|
| `[OBS]` | Observed: I ran the command against this subscription and saw the output |
| `[LIVE]` | Live docs, sandboxes.azure.com (pages dated 2026-11-16) or learn.microsoft.com, read 2026-11-22 |
| `[REPO]` | `Azure/Connectors` repo @ `e1ea364` (2026-08-24), `plugin/skills/aca-sandboxes/` |
| `[SKILL]` | Locally installed `Azure-Container-Apps/sandboxes` plugin skill v0.0.5-beta (says "verified against aca 1.0.0-beta.1") |
| `[SDK]` | Read from published package source (wheel downloaded and inspected, not executed) |
| `[SWAGGER]` | Connector Swagger from `GET /providers/Microsoft.Web/locations/germanywestcentral/managedApis/{api}?api-version=2022-09-01-preview&export=true` |
| `[CLAUDE]` | platform.claude.com / code.claude.com docs, read 2026-11-22 |

Phase 0 spent **no billable resources**. Every Azure call was a GET.

---

## Phase 1 (2026-11-22): foundation + spikes, observed

| Fact | Evidence |
|---|---|
| Operator identity: `<operator UPN>`, oid `<operator object id>`, tenant `<tenant id>`, subscription `<subscription>`. `aca auth status` and `aca doctor` 9/9 green with it | `[OBS]` |
| Tooling installed: `aca 1.0.0-preview.5` (SHA-256 verified), `az connector-namespace 1.0.0b33`, `jq` | `[OBS]` |
| **ARM template preflight rejects `Microsoft.App/sandboxGroups`** ("ValidationForResourceFailed", no detail) for both `2026-02-01-preview` and `2026-07-01`, but a **direct `az rest PUT` succeeds**. So `up.sh` PUTs the group and Bicep references it as `existing` | `[OBS]` deployment `foundation-202611222111` |
| Sandbox-group ARM shape (preview): `properties.{allowedLocations, connections[], enableDetailedMetrics, managementEndpoint}`. **The field is `connections`, not `gatewayConnections`.** `2026-07-01` returns fewer properties | `[OBS]` |
| `Microsoft.Web/connectorGateways` (+ connections, accessPolicies) deploy fine from Bicep with BCP081 "no types" warnings. Connections land `overallStatus: Error / Unauthenticated` until consent | `[OBS]` |
| Foundry account deployed with **`disableLocalAuth: true`** (no API keys exist). Catalog swedencentral: `claude-opus-5-5` v1 (Hosted on Anthropic) **and v2 (Hosted on Azure)**, also `claude-haiku-5-5`/`claude-sonnet-5-5` v2, all GlobalStandard | `[OBS]` `az cognitiveservices model list -l swedencentral` |
| Claude deployment via Bicep needs `properties.modelProviderData{organizationName,countryCode,industry}` (Marketplace attestation). Bicep types lack it (BCP037 warning) but the official starter kit uses it | `[OBS]`; Azure-Samples/claude `infra-bicep/infra/foundry.bicep` |
| `listConsentLinks` body must be sent with `--headers Content-Type=application/json`, and IDs must be stripped of `\r` (Windows `az -o tsv`). Error text otherwise: `InvalidConsentLinkParameter … object id '…\n'` | `[OBS]` |
| **Git Bash rewrites `/subscriptions/...` args** passed to native exes (`aca.exe`) into `C:/Program Files/Git/subscriptions/...`. Use `MSYS_NO_PATHCONV=1` | `[OBS]` aca `--verbose` |
| `aca sandbox create`: 2 s. Ubuntu 26.04.1, kernel `6.12.115-adc.2`, default 1 vCPU / 2 GiB; has python3, curl, jq; **no node** | `[OBS]` |
| MI inside a sandbox: `IDENTITY_ENDPOINT=http://100.64.100.2/msi/token` + `IDENTITY_HEADER`; token for `https://ai.azure.com` has `oid` = group MI | `[OBS]` S7 partial |
| CLI surface (1.0.0-preview.5): `sandboxgroup connector add/list/remove`, `sandbox create --connection-id …(max 10) --credential --egress-default --egress-rule --traffic-inspection`, `lifecycle set --auto-delete enable --delete-after-days N`, `port add` only `--anonymous` or `--email` (**no OnDemand / objectIds**), `exec` has **no `--env`** | `[OBS]` `--help` |
| **S1 ✅** (email trigger → stopped sandbox in ~18 s, MI-authenticated, payload `{"body":…}`, proxy strips `Authorization`). S2 ✅ S4 ✅ S5 ✅. See spike S1 (docs/FINDINGS.md), spike S2 (docs/FINDINGS.md), `S4-inception`, `S5-ondemand-port` | `[OBS]` |
| **S7 ✅** Claude Code on the `claude` disk via Foundry MI (5 s, no key). **S7b ✅** zero-token builder: `identitySettings:[{identity:system,lifecycle:none}]` (data plane only) + egress `Deny` + Transform `managedIdentityRef` for the Foundry host → MI endpoint inside says "No managed identity available", other egress 403, Claude Code still works | `[OBS]` spike S7 (docs/FINDINGS.md) |
| **S8 ✅** `PostCardAndWaitForResponse` (Flow bot) from sandbox code; callback body has `responder.objectId/email`, `submitActionId`, `data`. **Callback can't pass an Entra-gated port (silently dropped)**, so it needs an anonymous port with a capability path | `[OBS]` spike S8 (docs/FINDINGS.md) |
| **Forms webhook payload** is a single object `{"body":{"webhookId","eventType":"ResponseAdded","resourceData":{"formId","responseId"},"eventTime"}}` (not `value[]`). Response details keyed by question ID; titles via `/questions` → `Schema.properties[*].x-ms-summary` | `[OBS]` spike S1 (docs/FINDINGS.md) |
| Data-plane sandbox create: `PUT {dp}/sandboxes?api-version=2026-02-01-preview`; lifecycle field **`autoDeletePolicy.deleteIntervalInSeconds`**; body keys `sourcesRef, resources, labels, environment, connections, egressPolicy, identitySettings, lifecycle, ports` | `[OBS]` |
| **Phase 3 (S9 ✅):** create-from-snapshot rejects `environment` (use a file); accepts `identitySettings`/`egressPolicy`/`labels`/`lifecycle`. Snapshot `POST {sbx}/snapshot {labels}` returns `{id}` synchronously. `claude` disk: Ubuntu 26.04, Python 3.14 + venv, **no pip**, git, Claude Code 2.1.308. Builder from snapshot Running in 2.2 s; first full build 63 s, agent $0.26 | `[OBS]` spike S9 (docs/FINDINGS.md) |
| Claude Code headless as root needs `IS_SANDBOX=1` with `--permission-mode bypassPermissions`; acceptable because the builder sandbox has no credentials and no egress | `[OBS]` |
| `az connector-namespace connection invoke --request method=GET path=/beta/me/joinedTeams` returns **404**, while ARM `POST …/connections/{c}/dynamicInvoke {"request":{method,path}}` returns 200 for the same path (used by `scripts/list-ids.sh`) | `[OBS]` 2026-11-22 |
| **Taking a demo offline:** stopping isn't enough with OnDemand ports (a visit wakes the sandbox). Removing the port (`POST {sbx}/ports/remove`, sandbox must be Running) makes the URL return **404** while the sandbox stays Stopped; re-adding it restores the **same URL** (`{id}--{port}.{region}.adcproxy.io`). Trigger pause: `az connector-namespace trigger update --state Disabled|Enabled` works; `POST …/triggerConfigs/{t}/disable` (repo skill) returns 404 | `[OBS]` `scripts/demo-access.sh` |

---

## 0. Environment and tooling (2026-11-22)

| Item | Value | Evidence |
|---|---|---|
| Subscription | `<subscription>`, tenant `<tenant id>` | `[OBS]` `az account show` |
| Signed-in Azure identity | **Guest/external user** (`#EXT#` UPN) | `[OBS]` `az ad signed-in-user show` |
| Existing connector namespace | `<existing namespace>`, RG `<existing RG>`, **germanywestcentral**, SystemAssigned MI `<namespace MI>`, no SKU | `[OBS]` `az rest GET …/connectorGateways/<existing namespace>?api-version=2026-05-01-preview` |
| Existing connections | One: `Work-IQ-Teams-MCP-lux-map` (`a365teamsmcp`, **Connected**). Created by a *different* principal (`<operator object id>`) and OAuth-consented by an `@<tenant domain>` work account | `[OBS]` GET connections |
| Existing triggers / MCP configs | none / none | `[OBS]` |
| Sandbox groups in subscription | none | `[OBS]` Resource Graph |
| Providers | `Microsoft.App`, `Microsoft.Web`, `Microsoft.CognitiveServices`, `Microsoft.Storage` all **Registered** | `[OBS]` `az provider show` |
| Foundry / OpenAI accounts | Many. **No Claude deployment anywhere.** `ai-service-kp` (swedencentral) has `gpt-5`, `gpt-5-mini`, `gpt-4o`; `aiservices-kp` (eastus) has `gpt-4.1-mini` | `[OBS]` `az cognitiveservices account deployment list` |
| az CLI | 2.90.0 (2 updates available). Extensions: `containerapp 1.3.0b5`, `logic`, `resource-graph`, `quota`, `application-insights`. **No `connector-namespace` extension** | `[OBS]` |
| `aca` CLI | **Not installed.** Latest pinned release `aca-cli-v1.0.0-preview.5` | `[OBS]` `microsoft/azure-container-apps/main/aca-cli/preview/latest-version.txt` |
| Local runtimes | Python 3.14.4, uv 0.11.7, Node 24.15.0, npm 11.13.0, Docker 29.8.0, Bicep 0.47.16, gh 2.97.0, git 2.53, Claude Code 2.1.330. **`jq` missing** (the docs' snippets use it) | `[OBS]` |

Install attempts for `aca` and the `connector-namespace` extension were **blocked by the session's
permission policy** (they change the user PATH and global az extensions). Both installers were
downloaded and reviewed: official repos, aca installer verifies SHA-256. They need human approval to run.

## 1. Published package versions (2026-11-22)

| Package | Latest | Released | Note |
|---|---|---|---|
| `azure-containerapps-sandbox` (PyPI) | 0.1.0b4 | 2026-07-17 | **4 months older than the live docs.** Create takes `connections=[…]`, `egress_policy`, `ports` (corrected in Phase 1; Phase 0 grep missed it). No `identitySettings`; `update_ports()` broken (needs `url`) |
| `@azure/containerapps-sandbox` (npm) | 1.0.0-beta.1 | 2026-07-11 | |
| `azure-connectors` (PyPI) | **1.0.0 GA** | 2026-11-16 | 103 typed connector clients |
| `@azure/connectors` (npm) | 1.0.0 | 2026-11-16 | |
| `anthropic` (PyPI) | 2.12.0 | 2026-11-20 | has `AnthropicFoundry` with `azure_ad_token_provider` `[CLAUDE]` |
| `@anthropic-ai/claude-agent-sdk` | 0.3.330 | 2026-11-20 | |
| `connector-namespace` az ext | ≥1.0.0b33 (beta) | n/a | `[REPO] public-preview/connector-namespace-cli/README.md` |

## 2. ACA Sandboxes

| Fact | Evidence |
|---|---|
| ARM type `Microsoft.App/sandboxGroups`. API versions offered: **`2026-07-01` (non-preview)** and `2026-02-01-preview`. Child type: `sandboxGroups/vnetConnections` | `[OBS]` `az provider show -n Microsoft.App` |
| Sandbox groups are available in **Germany West Central** (and ~40 regions) | `[OBS]` provider locations; `[LIVE] /regions` |
| Data plane is **regional**: `https://management.{region}.azuredevcompute.io/...`, token audience `https://dynamicsessions.io`. The non-regional host returns 404 `GlobalSandboxNotFound` | `[REPO] gotchas.md`; `[SKILL] reference.md` |
| Role "Container Apps SandboxGroup Data Owner" = `c24cf47c-5077-412d-a19c-45202126392c` (the repo skill calls it "Dev Compute SandboxGroup Data Owner", same GUID). `sandboxgroup create` grants it to the caller | `[LIVE] /sandbox-groups`; `[SKILL]` |
| New groups can take **5–20+ min** to reach the data plane | `[REPO] gotchas.md` |
| Group identity: `aca sandboxgroup identity assign --system-assigned`. Inside a sandbox: App Service-style `IDENTITY_ENDPOINT` + `IDENTITY_HEADER` (**not** IMDS). Per-sandbox `identitySettings[].lifecycle: "none"` hides the token from code while the platform still uses it for volumes and ACR | `[LIVE] /identity` |
| **Live docs don't say whether a sandbox can use the group MI to create sibling sandboxes** ("inception"). It's only described as a scenario in `[SKILL] scenarios.md` | `[LIVE]` (absence) |
| Defaults: cpu 1000m, memory 2048Mi, auto-suspend 300 s. Lifecycle: `aca sandbox lifecycle set --id … --auto-suspend enable --mode Memory --idle-timeout-seconds 60`. Resume < 1 s | `[LIVE] /sandbox/lifecycle` |
| Auto-delete exists in the SDK (`AutoDeletePolicy(enabled, delete_interval_seconds)`, wire `autoDeletePolicy`). It deletes **stopped** sandboxes after an interval. **No CLI flag is documented** | `[LIVE]`; `[SDK] _model_types/_lifecycle.py` |
| Ports: `aca sandbox port add --port 8080 --anonymous -o json` → `url`; or `--auth entra --allow-principal <oid>`. Bind `0.0.0.0`. Entra token resource `https://auth.adcproxy.io`; group object IDs don't grant access (list user OIDs) | `[LIVE] /sandbox/ports`, `/sandbox/ingress-auth`; `[SKILL]` |
| Ports have **`activationMode: Manual \| OnDemand`**. OnDemand lets the proxy **resume a suspended sandbox** on an incoming request. Not on the live ports page | `[SDK] _model_types/_ports.py:299`; `[REPO] trigger-setup.md` |
| Snapshots are group-scoped and capture memory, disk, size, spec and blob volumes. They do **not** capture egress, ports or VNet (re-apply per sandbox). `aca sandbox create --snapshot <name>`. Restore needs a short warm-up. Commit (disk only): `aca sandbox commit` | `[LIVE] /snapshots`, `/disk-images` |
| Public disks include `ubuntu`, `azure-dev`, `node-22/24`, `python-3.11..3.14`, `claude`, `copilot`, `playwright`, `python-3.12-code-interpreter` and others. **`claude` disk reads `ANTHROPIC_API_KEY` at runtime**; **`copilot` disk needs a `github_pat_` token**, so both put a raw credential in the sandbox | `[LIVE] /disk-images`, `/credentials` |
| Custom disk from OCI image: `aca sandboxgroup disk create --image <ref> --name <n>` (registry auth: none, user/token, or MI) | `[LIVE] /disk-images` |
| Volumes: `AzureBlob` (shared, partial POSIX), `Azure Blob BYO` (auth mechanism **undocumented**), `DataDisk` (single attach). **Read-only mount is a portal option only**; no CLI/SDK flag documented | `[LIVE] /volumes` |
| Egress: deny-default plus ordered rules. **Header Transform** can inject a value from a group secret (`valueRef.secretRef`) **or a managed-identity token (`managedIdentityRef`, type `SystemAssigned`/`UserAssigned`, `resource`)** without the secret entering the sandbox. Needs `trafficInspection: Full` | `[LIVE] /sandbox/egress`; `[SDK] _model_types/_egress.py` |
| Group secrets are **not** env vars; they're only referenced by egress transforms and OTLP | `[LIVE] /secrets` |
| Handler rules: stdin is empty; **any stderr output marks a ShellCommand trigger run as failed**; use `REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt` (TLS-inspecting proxy) | `[REPO] handler-guide.md` |
| Limits: 300 active cores per region per subscription (stopped sandboxes don't count), 3,000 API req/min, 100k sandboxes per group | `[LIVE] /limits` |
| Billing: vCPU core-seconds + GiB-seconds while running. Storage (snapshots, images, volumes) "coming soon" at Premium Blob ZRS rates. No prices on the page | `[LIVE] /cost` |

## 3. Connector Namespace

| Fact | Evidence |
|---|---|
| `Microsoft.Web/connectorGateways`, **`2026-05-01-preview` works** (GET 200). Couldn't enumerate newer versions: the provider's resourceTypes query returned none for this type | `[OBS]` |
| Python SDK `azure-connectors` **1.0.0 is GA** (2026-11-16). Typed clients `TeamsClient(connection_runtime_url, credential)` and similar, including `microsoft_forms`, `office365`, `azure_blob`, `azure_tables` | `[SDK]` |
| Connections are usable **only by their creator** until an access policy grants other principals (gateway MI for triggers; sandbox-group MI for runtime calls; user for Swagger discovery) | `[REPO] public-preview/…/README.md`, `gateway-connections.md` |
| Consent: `POST …/connections/{c}/listConsentLinks` with body `{"parameters":[{objectId,tenantId,redirectUrl:"https://microsoft.com",parameterName:"token"}]}` from `properties.createdBy`. The extension also has `list-consent-links` / `confirm-consent-code` | `[REPO] consent.md`, CLI README |
| Sandbox ↔ connection: the group lists the connection (`gatewayConnections[]` or `aca sandboxgroup connector add`), the sandbox opts in at create time (**immutable**, max 10), plus a `sandbox-acl` access policy. The platform proxy then **injects Bearer auth** on calls to `connectionRuntimeUrl`, **even with egress `Deny`** | `[REPO] gateway-connections.md`; `[LIVE] /connectors` |
| Namespace MCP servers (`mcpserverconfigs`, kinds Managed/Hosted). They can attach to a sandbox group with `--authorization system`; the `copilot` disk auto-writes `/root/.copilot/mcp-config.json`. Standalone clients use an **API key** (`list-api-key`) | `[LIVE] /connectors`; `[REPO]` CLI README |
| Pricing: per connector action, per trigger action, per MCP tool call (Logic Apps connector rates). **Polling triggers bill per poll** | `[LIVE] learn connector-namespace-overview#pricing` |
| Trigger observability: `az connector-namespace trigger run list/show`, `trigger status show` (request, response, captured stdout/stderr/exit code) | `[LIVE] /triggers` |

## 4. Trigger → sandbox delivery

| Fact | Evidence |
|---|---|
| Trigger body: `properties{connectionDetails{connectorName,connectionName}, operationName, parameters[], metadata{sandboxGroupName,sandboxId[,recurrence*]}, notificationDetails{callbackUrl,httpMethod,body,authentication}}`. **`callbackTarget` does not exist** | `[REPO] trigger-setup.md`; `[LIVE] /triggers` |
| ShellCommand/ExecuteCommand callback: `{dataplane}/…/sandboxes/{id}/executeShellCommand?api-version=2026-02-01-preview`, body `{command, shell, workingDirectory, activationMode:"OnDemand"}`, auth `ManagedServiceIdentity`, audience `https://management.azuredevcompute.io/`. The gateway MI needs SandboxGroup Data Owner on the group. **Auto-resumes** | `[REPO]`; `[LIVE]` |
| **ShellCommand/ExecuteCommand do NOT deliver the event payload** to the handler; the handler must fetch data itself | `[REPO] handler-guide.md` ("❌ NOT passed"). Live docs are silent |
| **InvokePort delivers the payload in the POST body.** The port needs Entra auth allowing the gateway MI (audience `https://auth.adcproxy.io/`); with `activationMode: OnDemand` it can wake a suspended sandbox | `[REPO] handler-guide.md`, `trigger-setup.md`, `trigger-flow.md` |
| The `aca sandbox port add` CLI may lack the flag to set Entra object IDs plus OnDemand; the repo skill uses data-plane `POST …/ports/add` | `[REPO]` (Aug); conflicts with `[SKILL]` `--allow-principal` |

## 5. Connector operations (real names, from Swagger)

| Connector | Operation | Kind | Notes | Evidence |
|---|---|---|---|---|
| `microsoftforms` | **`CreateFormWebhook`** "When a new response is submitted" | trigger (webhook, `notificationUrl`) | Payload `value[].resourceData.responseId` **only** | `[SWAGGER]` |
| `microsoftforms` | `GetFormResponseById` (`form_id`, `response_id`) | action | Response schema is dynamic (from `GetQuestions`). **No "list responses" action exists** | `[SWAGGER]` |
| `teams` | `OnNewChannelMessage` | **polling** trigger (GET `/trigger/beta/teams/{g}/channels/{c}/messages`) | Top-level channel messages; replies probably excluded (unverified) | `[SWAGGER]` |
| `teams` | `WebhookNewMessageTrigger` (threadType `channel`/`groupchat`) | webhook trigger | "Does not trigger if a message is edited". Reply coverage unverified | `[SWAGGER]` |
| `teams` | `WebhookKeywordTrigger` (`$search`, threadType) | webhook trigger | Candidate for matching `DEMO-####` | `[SWAGGER]` |
| `teams` | `PostMessageToConversation`, `ReplyWithMessageToConversation`, `PostCardToConversation`, `ReplyWithCardToConversation`, `UpdateCardInConversation`, `ListRepliesToMessage`, `GetMessageDetails` | actions | poster enum: `User`, `Flow bot`, … | `[SWAGGER]` |
| `teams` | **`PostCardAndWaitForResponse`** | webhook *action* (`$subscriptions`, body `{body, notificationUrl}`) | Poster **only** `Flow bot` or Copilot Studio agent. The caller supplies the callback URL | `[SWAGGER]`; `[SDK] teams.py` |
| `office365` | `SendEmailV2` (`POST /v2/Mail`, flat `{To,Subject,Body}`) | action | `[REPO] runtime-url-examples.md` | `[SWAGGER]` |
| `office365` | `SendApprovalMail` (`/approvalmail/$subscriptions`) | webhook action | Alternative approval channel | `[SWAGGER]` |
| `a365teamsmcp` | `mcp_TeamsServer` ("Work IQ Teams", Preview, `mcp-streamable-1.0`) | MCP | Already Connected in this namespace | `[SWAGGER]` |

## 6. LLM access without a raw key

| Fact | Evidence |
|---|---|
| Claude on Microsoft Foundry: endpoint `https://{resource}.services.ai.azure.com/anthropic/v1/messages`; **Entra ID bearer tokens supported** (scope `https://ai.azure.com/.default`), role `Foundry User` or `Cognitive Services User` | `[CLAUDE] claude-in-microsoft-foundry` |
| Hosted on Azure: Opus 5.5, Opus 5, Opus 4.8, Sonnet 5.5, Sonnet 5, Haiku 5.5, Haiku 4.5. No Managed Agents, Batches or Models API on Foundry. No code execution or Files API when hosted on Azure | `[CLAUDE]` |
| **Claude Code on Foundry:** `CLAUDE_CODE_USE_FOUNDRY=1`, `ANTHROPIC_FOUNDRY_RESOURCE=<name>`; with no key set it uses the **Azure default credential chain** (includes managed identity), or `ANTHROPIC_FOUNDRY_AUTH_TOKEN`. Pin `ANTHROPIC_DEFAULT_{OPUS,SONNET,HAIKU}_MODEL` | `[CLAUDE] code.claude.com/docs/en/microsoft-foundry` |
| Billing: Azure Marketplace in Claude Consumption Units at Anthropic list rates. Creating the first deployment subscribes to the Marketplace offer | `[CLAUDE]` |

## 7. Spike status after Phase 0 (paper only, none executed against sandboxes)

| # | Question | Paper answer | Still needs a live spike? |
|---|---|---|---|
| S1 | How does the payload reach the handler? | **InvokePort: HTTP body. ShellCommand: not at all.** Forms sends only `responseId` and has no list action, so **ShellCommand cannot work for Forms** | Yes: envelope shape, Entra port auth for the gateway MI, OnDemand wake |
| S2 | Teams and Outlook from sandbox code? | Yes by design (gatewayConnections plus proxy Bearer injection) | Yes: CLI `--connection-id` vs data-plane PUT; latency |
| S3 | Does `OnNewChannelMessage` see replies? | Polling, top-level, likely **no**. Two webhook triggers exist as alternatives | Yes, if thread-reply approval stays in the design |
| S4 | Orchestrator creates builders with the group MI? | Plausible (SDK/CLI support `--managed-identity system`), undocumented | Yes |
| S5 | Port URL across suspend? | OnDemand ports suggest yes | Yes: URL stability, first-hit latency |
| S6 | Blob BYO read-only mount? | Read-only is portal-only; BYO auth undocumented | **Proposed to drop** (see CHALLENGE C5) |
| S7 | LLM without a raw key? | **Yes on paper:** Claude on Foundry with Entra; Claude Code supports the default chain; egress `managedIdentityRef` can inject the token outside the sandbox | Yes: MI chain inside sandbox; egress-injection variant |
| S8 | Richer approval UX? | **Yes on paper:** `PostCardAndWaitForResponse` with our own `notificationUrl` | Yes: Flow bot allowed in tenant? Callback auth? |
| S9 | Best builder image? | `node-24` or `azure-dev` disk plus a **warm snapshot**; `claude` disk only if its key requirement can be avoided | Yes: timings |

## 8. Spikes actually run in Phase 0 (all free)
- spike S0a (docs/FINDINGS.md): real operation names and payload shapes for Forms, Teams, Office 365 (results in §5).
- spike S0b (docs/FINDINGS.md): what the sandbox and connectors SDK packages actually expose (results in §1, §2, §5).

## 9. Prerequisites discovered
1. **Identity.** `aca` docs: "personal Microsoft accounts are **not** supported". The current `az` login is a guest (`#EXT#`). The existing connection was made by another principal and consented by an `@<tenant domain>` work account. **Run this project as that work account** (or prove the guest works with `aca doctor`).
2. **M365 licences.** Teams, Forms and Exchange Online mailbox for the consenting account; a team/channel, a Form and a sender mailbox chosen by the human (never guessed).
3. **Teams Workflows app (Flow bot)** must be allowed by Teams admin policy for the card approval path.
4. **Claude deployment** on a Foundry resource (none exists). This is a billable Marketplace subscription.

## 10. Conflicts between sources (resolve by observation)

| Topic | Source A | Source B | Status |
|---|---|---|---|
| Wiring a connection to a group or sandbox | `[LIVE]` (Nov 16): `aca sandboxgroup connector add --connection-id … --authorization system`; `aca sandbox create --connection-id <id…>` | `[REPO]` (Aug 24): "aca CLI does NOT yet expose `--gateway-connection`"; use GET-merge-PATCH plus data-plane PUT | Probably fixed in newer CLI; **verify with `aca … --help`** once installed |
| Entra port auth via CLI | `[SKILL]` `--auth entra --allow-principal <oid>` | `[REPO]` CLI lacks object IDs; use `POST /ports/add` | Verify; OnDemand flag status unknown in either |
| Sandbox group identity at create | `[LIVE]` portal and SDK only, CLI "coming soon" | `[REPO]` `identity assign` after create | Both workable: create, then assign |
| Forms trigger name | Brief / `[REPO]`: `OnNewResponse` / `OnFormResponse` | `[SWAGGER]`: `CreateFormWebhook` | **Swagger wins** |
| Python SDK capabilities | `[REPO]`: "SandboxClient not shipped" | `[SDK]` 0.1.0b4 exists and `begin_create_sandbox(connections=[…])` **does** wire connections (Phase 0 grep was wrong) | CLI, SDK or REST all work; `identitySettings` is data-plane REST only |
| Sandbox ARM API version | Brief: preview only | `[OBS]` `2026-07-01` offered | Use `2026-07-01` for ARM if it accepts our fields; data plane stays `2026-02-01-preview` |

## Phase 5 (2026-11-23)

- **`apt-get install nodejs` works on the `claude` disk image during a bake** (egress Allow, runs as root): Node v22.22.1, and it survives into the snapshot. [observed: `bake-pack.sh demo-bookings-small` v3]
- `demo-access.sh unlock` restored both builder URLs with HTTP 200 after an overnight lock (ports re-added on the same `{id}--8080` hostname). [observed]
- **S10 ✅ Connector Namespace MCP from a zero-token sandbox.** `aca sandboxgroup connector add --connection-id <mcpserverconfigs/...> --authorization system` links an MCP config (and creates the access policy on its connection); a sandbox with `gatewayConnections:[{resourceId:<mcp config>}]`, identity `lifecycle:none` and egress `Deny` calls `mcpRuntimeUrl` with **no Authorization header** → `tools/call` works. Also from a snapshot restore. No extra egress rule needed; other egress still 403. [observed: spike S10 (docs/FINDINGS.md)]
- MCP server: `AI Gateway MCP Server 1.0`, protocol `2025-06-18`, stateless (no `Mcp-Session-Id`); tool names are `<connector>_<operation>` (e.g. `sharepointonline_GetItems`). Configurable-connector inputs are split into `agentParameters` / `userParameters` in `mcpserverconfigs`. [observed]
- SharePoint `GetItems` rows include `Author`/`Editor` (name, email, photo URL) and "List from Excel" keeps only `Title`; other columns become `field_1..n`. [observed]
- The portal can leave a deleted MCP config linked to the sandbox group (`SharePoint-sol-tow`); `connector remove` cleans it up with a harmless ACL-lookup warning. [observed]
- **S10c ✅ Configurable MCP "Configure inputs → User" pins values server-side.** Pinned inputs disappear from
  `tools/list` and move to `userParameters`; caller-supplied values for them are **silently ignored** (asking for
  another site still returns the pinned list). Pinning `view` to the default "All Items" view **removes `Author`/
  `Editor`/`#Claims`** from `GetItems` results. [observed: spike S10 (docs/FINDINGS.md)]
- **`aca sandboxgroup connector remove` on a connection deletes the group's access policy on it, even when an MCP config built on that connection still needs it.** Re-link the MCP config (remove + add) to recreate the policy. So link only the MCP config for connections behind an MCP server, never the raw connection (`scripts/connect.sh` attaches `dc-*` only). [observed 2026-11-26]
- `infra/main.bicep` is subscription-scoped for azd; the sandbox group is still created by a hook (`hooks/preprovision.sh`) because ARM preflight rejects the type. [design]

