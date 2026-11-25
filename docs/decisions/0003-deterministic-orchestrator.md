# ADR-0003: Deterministic orchestrator; LLM as typed functions; Claude Code as the builder agent

- **Status:** Proposed
- **Date:** 2026-11-22

## Context
Form input is untrusted. An orchestrator agent holding Teams or Outlook tools could be steered into emailing a customer or claiming approval. The brief's agent-runtime options (a)–(d) are open.

## Options
a. Agentic orchestrator with connector or MCP tools.
b. Code-owned state machine and every side effect. LLM calls are narrow, schema-validated functions (`summarize`, `interpret → BuildSpec | Clarification`). The builder is Claude Code headless in its own sandbox, with no connector access.
c. Foundry Agent Service outside the sandboxes driving them through the SDK.
d. Claude Managed Agents: rejected, because the agent's sandbox is Anthropic-hosted (non-negotiable #1) and it isn't available on Foundry.

## Decision
(b).

## Consequences
- The agentic parts the audience sees (summary, interpretation echo, clarifying questions, live build and smoke test) stay visible. The gate and side effects can't be bypassed by the model.
- `BuildSpec` JSON schema and the pack catalog (`packs/index.json`) become contracts with tests.
