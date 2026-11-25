# CLAUDE.md — Demo Concierge (ACA Sandboxes + Connector Namespace)

Read `docs/BUILD_BRIEF.md` before doing anything else. It has the mission, the starting
architecture, the phases and the open questions. This file holds the standing rules for
every session in this repo.

## Your role
You are the lead engineer on this project, not someone typing up a fixed spec. The plan in the
brief is a **starting hypothesis** written before anyone ran a single command against these
services. Azure Container Apps Sandboxes and Connector Namespace are new (one in preview, one
just GA), so the docs are incomplete and parts of the plan will probably turn out wrong.
You are expected to:

- **Research before you build.** Read the live docs (links in the brief), the `Azure/Connectors`
  repo and its `aca-sandboxes` skill, SDK READMEs, and CLI `--help` output. Prefer what you
  observe over what any document says, this one included.
- **Challenge the plan.** If you find a better approach (simpler, more robust, more native to the
  platform, more impressive to demo), propose it. Breadth is welcome: look sideways at Foundry
  Agent Service, Teams adaptive cards, other connectors, and SDK features we haven't mentioned.
- **Record decisions.** Every meaningful deviation or choice gets a short ADR in
  `docs/decisions/NNNN-title.md` (context → options → decision → consequences). Keep a running
  `docs/FINDINGS.md` of verified facts, with the command or source that proved each one.
- **Check in at gates.** Stop and summarize for the human at the end of Phase 0 and before any
  step that is costly or hard to reverse. Otherwise keep moving.

## Non-negotiables (change only with explicit human approval)
1. Demos are **built and hosted in Azure Container Apps Sandboxes**.
2. At least one **Microsoft-ecosystem connector through a Connector Namespace** is in the main
   path (the plan uses Forms, Teams and Office 365 Outlook).
3. An **agent interprets free-text human input** and changes what gets built. No hard-coded
   keyword switch as the main mechanism.
4. A **human approval gate**: nothing is built for a customer until a human approves it in Teams.
   The agent must never approve its own work.
5. **No raw credentials in sandbox code or images.** Use connector connections, managed identity,
   and egress-proxy credential injection. Never commit secrets. `.env` files are gitignored, and
   placeholders go in `.env.example`.
6. The company in the demo is **fictional** ("Aurelia Hotel Services"). Use no real hotel brands,
   people or customer data.

Everything else is open to change: languages, frameworks, state store, the orchestrator's shape,
the approval mechanism, pack format, file layout.

## Working rules
- **Spike before you scale.** Each risky assumption gets a minimal, throwaway proof in `spikes/`
  with a README that records the command, the observed output and the conclusion. Write production
  code only once its spike has passed.
- **Tooling** (verify, since these may have changed): sandboxes go through the `aca` CLI or the
  `azure-containerapps-sandbox` Python SDK. Connector Namespace goes through `az rest`
  (api-version `2026-05-01-preview` at time of writing; check for a newer one), the
  `connector-namespace` az extension, and `azure-connectors` / `@azure/connectors` SDKs. If
  guidance conflicts, test both and record which works.
- **Idempotency everywhere.** Triggers may fire more than once and connector calls may retry.
  Every handler is keyed by a correlation ID (`DEMO-####`) and safe to re-run.
- **Least privilege.** Scope role assignments to the sandbox group or resource group, never the
  subscription, unless an ADR justifies it.
- **Cost hygiene.** Every resource you create is tagged `project=demo-concierge`. Auto-suspend and
  auto-delete are set on every sandbox. `scripts/teardown.sh` must always remove everything.
- **OAuth consent needs a human.** When a connection needs consent, print the consent link,
  explain what it grants, and wait. Never guess dynamic values such as team, channel, form or
  site IDs: list them and ask.
- **Small, verifiable commits.** Use conventional commit messages. Keep `README.md` runnable from
  a fresh clone.

## Definition of done (whole project)
A fresh run of `docs/DEMO_SCRIPT.md` by someone other than you works end to end:
1. A customer submits the Form.
2. A summary card appears in Teams.
3. A human replies with approval and context.
4. The agent posts its interpretation.
5. A working hotel demo goes live at a public URL.
6. The URL arrives in Teams and by email.
7. The sandbox suspends when idle and is cleaned up on schedule.
