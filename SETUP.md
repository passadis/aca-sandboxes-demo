# Setup and operations

Everything you need beyond the quick start in the [README](README.md): prerequisites, what `azd up` asks,
optional SharePoint restaurant tips, day-to-day commands and troubleshooting.

## 📋 Prerequisites

- **Azure subscription** with pay-as-you-go billing (Claude comes through the Azure Marketplace) and rights to create
  resource groups and role assignments.
- **Microsoft 365 work account** with Teams, Forms and Exchange Online (a
  [Microsoft 365 developer tenant](https://developer.microsoft.com/microsoft-365/dev-program) works; personal accounts
  aren't supported). The Teams **Workflows** app must be allowed in the tenant.
- A **Teams channel** for the approval cards.
- **The demo request form**: duplicate it in one click from the
  [form template](https://forms.cloud.microsoft/Pages/ShareFormPage.aspx?id=UEzeNc19cUiGhWF4nAF9otUBsRHdliVNrWg4tU3pN79UM0tURlZZRlJUSzJIVlRGTzdFSE5KUVRMSS4u&sharetoken=dkRNbAHMYFav6koueA4y)
  ("Aurelia Hotel Services – Demo request").
- **Tools**, already installed in Codespaces / the dev container: Azure CLI + Bicep, Azure Developer CLI, the `aca` CLI,
  the `connector-namespace` az extension, Python 3.10+, bash. On Windows: Git for Windows (for Git Bash) and
  PowerShell 7.

## 🚀 Deploy

### Option 1: GitHub Codespaces (nothing to install)

1. Click **Open in GitHub Codespaces** in the README and wait for the container to finish setting up.
2. Sign in, then deploy:
   ```bash
   az login                                  # your Microsoft 365 work account
   azd config set auth.useAzCliAuth true     # azd reuses the az login (same identity everywhere)
   azd up
   ```

### Option 2: Your machine

```bash
azd init --template passadis/aca-sandboxes-demo
# aca CLI (macOS/Linux): curl -fsSL https://aka.ms/aca-cli-install | sh
# connector-namespace az extension (any OS, also PowerShell):
az extension add --upgrade --yes --source https://github.com/Azure/Connectors/releases/download/v1.0.0b33/connector_namespace-1.0.0b33-py3-none-any.whl
az login
azd config set auth.useAzCliAuth true
azd up
```

> **Windows:** you can run `azd up` from PowerShell, cmd or Git Bash. The hooks are bash scripts; on Windows azd
> starts them through `hooks/run-hook.ps1`, which runs them with **Git Bash**. That needs
> [Git for Windows](https://git-scm.com/download/win) and [PowerShell 7](https://aka.ms/powershell)
> (`winget install --id Git.Git -e` and `winget install --id Microsoft.PowerShell -e`). If Git is installed
> somewhere unusual, set `GIT_BASH` to the full path of its `bash.exe`. Install the aca CLI from PowerShell with
> `irm https://aka.ms/aca-cli-install-ps | iex`, and the connector-namespace extension with the `az extension add`
> command above. (Don't use `irm https://aka.ms/connector-namespace-cli-install-ps | iex`: that script currently
> starts with a byte-order mark, so PowerShell fails with "Unexpected attribute 'CmdletBinding'".)

### What `azd up` asks and does

| Step | You | Automatic |
|---|---|---|
| Environment name, subscription, region | choose (region must support Sandboxes and Connector Namespace; e.g. `swedencentral`) | |
| Claude Marketplace attestation | your **legal organization name** and **country code** | |
| Resource group, sandbox group | | ✅ |
| Connector Namespace, Forms/Teams/Outlook connections, access policies, roles, Foundry + Claude | | ✅ Bicep |
| **OAuth consent** for Forms, Teams, Outlook | open the 3 printed links and sign in (Forms: read responses · Teams: post cards as the Workflows bot · Outlook: send the demo email) | waits until all 3 are connected |
| Teams team and channel, your Form | pick from a list (your duplicated form is preselected) | |
| Approvers | | you (the deploying user); add more with `azd env set APPROVERS <oid1,oid2>` |
| Pack snapshot (warm builder image + live smoke test) | | ✅ ~2 min |
| Orchestrator sandbox, ports, Forms trigger | | ✅ |

Re-run only the post-provision part any time with `azd hooks run postprovision`. Without a terminal (CI), set
`TEAM_ID`, `CHANNEL_ID`, `FORM_ID`, `CLAUDE_ORG_NAME` and `CLAUDE_COUNTRY` with `azd env set` first.

`config/demo.env` (gitignored) holds the IDs of the environment that last ran post-provision; the scripts below
act on that environment.

## 🍽️ Optional: restaurant tips from SharePoint (MCP)

Create a SharePoint list from [samples/restaurants.csv](samples/restaurants.csv) and a SharePoint MCP server in the
Connector Namespace portal (steps in **[samples/README.md](samples/README.md)**), then:

```bash
azd env set DINING_MCP <mcp-config-name>
azd env set DINING_SITE https://<tenant>.sharepoint.com/sites/<site>
azd hooks run postprovision
```

## 🛠️ Operate

| Task | Command |
|---|---|
| Demo states and URLs (no customer PII) | `./scripts/admin.sh demos` |
| Take one live demo down now | `./scripts/admin.sh expire <DEMO-id>` |
| Expire demos older than `DEMO_KEEP_DAYS` (default 1), send reminders | `./scripts/admin.sh sweep` |
| Failure-path demo: break the next build on purpose | `./scripts/admin.sh fault` · `unfault` |
| Take every demo URL offline (and pause the Form trigger) / back online, same URLs | `./scripts/demo-access.sh lock` · `unlock` · `status` |
| Orchestrator logs | `aca sandbox exec -l role=orchestrator -c 'tail -50 /data/orchestrator.log'` |
| Unit tests | `uv run --no-project --with-requirements orchestrator/requirements.txt --with pytest pytest orchestrator/tests -q` |
| **Remove everything** | `azd down --purge` |

## 🩺 Troubleshooting

| Symptom | Fix |
|---|---|
| `azd and az are signed in as different users` | `azd config set auth.useAzCliAuth true`, or sign both in with the same work account |
| Windows: `/bin/bash: C:/…/hooks/preprovision.sh: No such file or directory` | an older copy of the template ran the hooks with WSL's `bash`; get the current `azure.yaml` and `hooks/run-hook.ps1`, or run `azd up` from Git Bash |
| `aca CLI not found` / `connector-namespace missing` | install them (Prerequisites), or use Codespaces |
| Consent link opens but nothing happens | sign in with the same work account; the browser lands on microsoft.com when done, then `azd hooks run postprovision` |
| No card in Teams | Teams Workflows allowed? Right channel picked? `./scripts/demo-access.sh status` shows whether the Form trigger is enabled |
| Teams shows "Card - access it on go.skype.com/cards.unsupported" | that's the text-only fallback in notifications and previews; open the channel to see the card and its buttons |
| **Build failed** card | the card shows the smoke-test error; **Retry build** rebuilds in a fresh sandbox (up to 3 attempts), and the failed builder is kept 24 h for inspection |
| Region not offered | the region must support both Container Apps Sandboxes and Connector Namespace (the list is in `infra/main.bicep`) |

Preview Azure services change; check [docs/FINDINGS.md](docs/FINDINGS.md) if something behaves differently.
