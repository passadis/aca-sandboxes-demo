# ADR-0004: Keyless LLM through Claude on Microsoft Foundry and sandbox-group managed identity

- **Status:** Accepted (2026-11-22). S7a and S7b passed: see spike S7 (docs/FINDINGS.md). Builders use variant (c)
- **Date:** 2026-11-22

## Context
Non-negotiable #5 forbids raw credentials in sandboxes. The `claude` disk reads `ANTHROPIC_API_KEY`; the `copilot` disk needs a PAT (FINDINGS §2). Claude on Foundry accepts Entra tokens. Claude Code supports `CLAUDE_CODE_USE_FOUNDRY=1` with the Azure default credential chain. Sandbox egress can inject a managed-identity token through a Transform rule with `managedIdentityRef` (FINDINGS §2, §6). No Claude deployment exists in the subscription.

## Options
a. API key in the sandbox (violates #5).
b. Default credential chain inside the sandbox (`IDENTITY_ENDPOINT`).
c. `identitySettings.lifecycle: none`, plus an egress Transform rule injecting `Authorization: Bearer` (MI token, resource `https://ai.azure.com`) for the Foundry host only.
d. Use the existing `gpt-5` deployment (keyless, but not Claude Code).

## Decision
(b) for the orchestrator. Prove (c) for builders, which also run deny-default egress. Model `claude-opus-5-5` (Hosted on Azure, Global Standard), pinned with `ANTHROPIC_DEFAULT_OPUS_MODEL`.

## Consequences
- Needs a Foundry resource plus a Marketplace subscription. The group MI gets `Foundry User` on that resource only.
- If the default chain doesn't recognise the sandbox endpoint: the orchestrator mints a short-lived token per build and passes `ANTHROPIC_FOUNDRY_AUTH_TOKEN` (no stored key).
