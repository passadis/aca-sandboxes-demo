<p align="center">
  <a href="https://skillicons.dev">
    <img src="https://skillicons.dev/icons?i=azure,python,js,html,css,bash,nodejs,vscode,github" alt="Azure, Python, JavaScript, HTML, CSS, Bash, Node.js, VS Code, GitHub" />
  </a>
</p>

<h1 align="center">Demo Concierge on Azure Container Apps Sandboxes</h1>

<p align="center">
  <a href="https://codespaces.new/passadis/aca-sandboxes-demo"><img src="https://img.shields.io/badge/Open%20in-GitHub%20Codespaces-blue?logo=github" alt="Open in GitHub Codespaces"></a>
  <a href="https://learn.microsoft.com/azure/developer/azure-developer-cli/overview"><img src="https://img.shields.io/badge/Azure%20Developer%20CLI-Ready-orange?logo=microsoft-azure" alt="Azure Developer CLI Ready"></a>
  <img src="https://img.shields.io/badge/License-MIT-green" alt="MIT License">
</p>

<!-- images/architecture.png goes here once generated from the Mermaid diagram -->

**An AI agent that builds a customized demo web app for every sales prospect, with a human approving each step in
Microsoft Teams, and no credential anywhere in code.**

A prospect fills in a Microsoft Form. The agent (Claude on Microsoft Foundry) summarizes it in Teams and waits for a
human to approve. It then turns the human's free-text instructions ("8 rooms, Greek and English, suites first, a
welcome dinner for 2+ nights") into a build spec, and waits for a second click. Claude Code customizes a hotel booking
site inside a locked-down **Azure Container Apps Sandbox**; the orchestrator smoke-tests it, publishes it at a public
URL and emails the link. Each demo sleeps when idle, wakes in under a second, and expires after 24 hours.

> The company in the demo, **Aurelia Hotel Services**, is fictional.

## 🚀 Quick deploy

**First, in Microsoft 365** (signed in with the work account you'll deploy with; `azd up` needs these to exist):

1. 📝 **Duplicate the [demo request form](https://forms.cloud.microsoft/Pages/ShareFormPage.aspx?id=UEzeNc19cUiGhWF4nAF9otUBsRHdliVNrWg4tU3pN79UM0tURlZZRlJUSzJIVlRGTzdFSE5KUVRMSS4u&sharetoken=dkRNbAHMYFav6koueA4y)** (one click). `azd up` wires its trigger to this form.
2. 💬 **Create a Teams channel for the approval cards**, for example `Demo builds`, in a team you belong to.
3. 🍽️ *Optional:* create the SharePoint `Restaurants` list from [samples/restaurants.csv](samples/restaurants.csv)
   for the restaurant tips (see "Optional: restaurant tips" below).

**Then deploy:**

```bash
azd init --template passadis/aca-sandboxes-demo
az login                                  # the same Microsoft 365 work account
azd config set auth.useAzCliAuth true     # azd reuses the az login
azd up
```

Or click **Open in GitHub Codespaces** above: every tool is preinstalled, so you only run the last three commands.

`azd up` asks for a region and your legal organization name and country (Claude Marketplace attestation), shows three
sign-in links (Forms, Teams, Outlook), then lists your teams, channels and forms to pick from: a channel with "demo"
in its name and the form titled "Aurelia Hotel Services" are preselected. Everything else is automatic.

**You need:** an Azure subscription with pay-as-you-go billing, and a Microsoft 365 work account with Teams, Forms and
Exchange Online.

### 🍽️ Optional: restaurant tips from SharePoint (MCP)

The demo sites can recommend restaurants near the hotel, read live from a SharePoint list through a **SharePoint MCP
server** in the Connector Namespace. Skip it and everything else works; add it any time:

| When | Step |
|---|---|
| Before or after `azd up` | Create the `Restaurants` list from [samples/restaurants.csv](samples/restaurants.csv) (SharePoint: **New → List → From CSV**) |
| After `azd up` | In [connectors.azure.com](https://connectors.azure.com), open the namespace `azd up` created (`cn-<env>`) and create a **SharePoint MCP server** pinned to that list ([samples/README.md](samples/README.md), steps 2–5) |
| Then | `azd hooks run postprovision`: it finds the MCP server, reads the site from it and wires it in. Nothing else to set |

Turn it off again with `azd env set DINING_MCP none` and `azd hooks run postprovision`.

📘 **Full setup, operations and troubleshooting: [SETUP.md](SETUP.md)**

## ✨ What makes this template special

- **🧪 Azure Container Apps Sandboxes**: one hardware-isolated builder per demo, ready in ~2 s from a warm snapshot,
  wakes on demand, deleted automatically
- **🔌 Connector Namespace, keyless**: a Forms **trigger**, Teams and Outlook **actions** and a SharePoint **MCP
  server**; the sandbox proxy adds the auth, so code never holds a token
- **🤖 Claude on Microsoft Foundry**: managed identity only (API keys disabled), typed outputs, and Claude Code
  building each site
- **🙋 Human in the loop**: approve and confirm with Teams cards; the AI never approves its own work
- **🛡️ Locked-down builders**: AI-written code runs with no identity inside and all outbound traffic denied, except
  the model endpoint
- **✅ Independent verification**: the orchestrator smoke-tests every site with its own trusted copy of the tests
  before anything is published
- **🏨 A real demo site**: natural-language booking in any language, perks and house rules, spa upsell, restaurant
  tips from SharePoint, voice input
- **💰 Cost-aware**: sandboxes suspend when idle; about $0.40–0.70 per demo
- **🚀 azd and Codespaces ready**: one `azd up`, one `azd down --purge`

## 🏗️ Architecture

| Capability | How |
|---|---|
| **Azure Container Apps Sandboxes** | Orchestrator and one builder per demo; warm snapshots; on-demand wake; egress policy; per-sandbox identity control |
| **Connector Namespace** | Forms trigger, Teams and Outlook actions, SharePoint MCP server, all keyless |
| **Claude on Microsoft Foundry** | Managed identity only; structured outputs; Claude Code builds the site |
| **Human in the loop** | Teams cards with single-use buttons, allow-listed approvers |

Diagrams, identity matrix and threat model: **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**

## 🎬 Try it

1. Submit your Form (ready-made answers: **[docs/DEMO_FORM_EXAMPLES.md](docs/DEMO_FORM_EXAMPLES.md)**).
2. A card arrives in your Teams channel in ~15 s. Type instructions, press **Approve**.
3. Check the agent's interpretation, press **Confirm & build**.
4. ~2–3 minutes later: 🌐 **LIVE** in Teams, and the link arrives by email.

The full run-sheet, including failure paths (reject, ambiguous request, prompt injection, build failure → retry):
**[docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)**.

## 🧰 Bonus: see and manage the sandboxes from VS Code

<p align="center">
  <a href="https://marketplace.visualstudio.com/items?itemName=KonstantinosPassadis.aca-sandbox-runner"><img src="https://img.shields.io/badge/VS%20Code-ACA%20Sandbox%20Runner-0078d4?style=for-the-badge&logo=visualstudiocode&logoColor=white" alt="ACA Sandbox Runner for VS Code"></a>
  <br>
  <img src="https://vsmarketplacebadges.dev/version-short/KonstantinosPassadis.aca-sandbox-runner.svg" alt="Marketplace version">
  <img src="https://img.shields.io/badge/price-free-2ea44f" alt="Free">
  <img src="https://img.shields.io/badge/status-preview-orange" alt="Preview">
</p>

Every demo in this template is a sandbox. **[ACA Sandbox Runner](https://marketplace.visualstudio.com/items?itemName=KonstantinosPassadis.aca-sandbox-runner)**,
a free VS Code extension by the same author (preview), puts that sandbox group in your editor:

| | With the extension | Handy here for |
|---|---|---|
| 🖥️ | **Open Terminal in Sandbox** | a shell in the orchestrator or a demo builder, no `aca sandbox exec` needed |
| 📂 | **Open Sandbox Files in Explorer** | browse a built demo site, or the orchestrator's `/data` and its log |
| 🌐 | **Open Sandbox Port in Browser** | look at a site before you approve it in Teams |
| 🧹 | **Clean Up Sandboxes in Group** | state, labels, ports and size of every sandbox, and delete the ones you pick |
| ▶️ | **Run Selection or File in Sandbox** · Copilot tool `#acaSandbox` | try code (or AI-generated code) in an isolated sandbox instead of on your machine |

Sign in with the same `az login`, then **ACA Sandbox: Select Sandbox Group…** and pick the `sg-…` group that
`azd up` created. `azd up` already gives you the *Container Apps SandboxGroup Data Owner* role it needs. In
Codespaces the extension is preinstalled.

## 🔒 How it stays credential-free

- **Microsoft 365** calls use Connector Namespace connections; the sandbox proxy adds the auth, so code holds no tokens.
- **Claude** is called with the sandbox group's managed identity; the Foundry account has API keys disabled.
- **Builders** (where AI-written code runs) have no identity inside and outbound traffic denied, except one rule that
  adds a managed-identity token for the model endpoint.
- **SharePoint** is read through an MCP server whose site, list and view are pinned in the server configuration.
- **Approvals** are Teams button clicks from allow-listed users; the model never changes state.

## 💰 Costs

About **$0.40–0.70 per demo** (Claude tokens for summary, interpretation and Claude Code), plus cents of sandbox
compute while a demo is in use. Sandboxes suspend when idle, so an idle deployment costs close to nothing. Details:
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#6-cost-notes-observed-november-2026).

## 🧠 How it was built

This project was built by Konstantinos [@passadis] and Claude, against a brief that was
expected to be wrong in places. The paper trail is part of the demo:
[the brief](docs/BUILD_BRIEF.md) · [the rules the AI worked under](docs/CLAUDE.md) ·
[where it challenged the brief](docs/CHALLENGE.md) · [decisions (ADRs)](docs/decisions/) ·
[verified platform facts](docs/FINDINGS.md) · [backlog](docs/BACKLOG.md) · an upstream report it produced:
[Azure/Connectors#180](https://github.com/Azure/Connectors/issues/180).

## 📁 Repository layout

`infra/` Bicep (azd) · `hooks/` azd hooks · `scripts/` operations · `orchestrator/` state machine + agent ·
`packs/` demo template + builder brief · `tools/` MCP probe · `samples/` SharePoint data · `docs/` everything else.

## 🧹 Cleanup

To remove all resources:

```bash
azd down --purge
```

## 📄 License

[MIT](LICENSE). Preview Azure services change; check [docs/FINDINGS.md](docs/FINDINGS.md) if something behaves
differently.

---

**Made with ❤️ by [Konstantinos Passadis](https://github.com/passadis)**
