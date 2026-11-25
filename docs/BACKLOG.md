# Backlog (noted, not scheduled)

| # | Item | Raised | Notes |
|---|---|---|---|
| B1 | **Speech input UX**: mic must be clicked for every phrase | Human, 2026-11-22 | Options: toggle/continuous listening (`rec.continuous = true` + stop button), push-to-talk, or Azure Speech via a keyless proxy route. Pack change; re-bake after |
| B2 | **Guest email in bookings** (optional field + confirmation) | Human, 2026-11-22 | Demo app holds no connector. Sending would need an orchestrator-mediated path (never from the builder) |
| B3 | **UI labels in the guest's language** (only room content is translated today) | Builder agent, DEMO-0001 | Add an `i18n` block to `config.json` that the builder fills per `spec.languages` |
| B4 | **Refusal fallback model** for Claude calls | Phase 2 | Foundry has no server-side fallbacks: add a 2nd deployment + client-side middleware, or keep the human-visible FAILED path |
| B5 | **Catalog decoupled from orchestrator deploy** (no redeploy to add packs) | Human Q&A | Group AzureBlob volume or SharePoint/Blob + trigger + Teams approval of new packs |
| B6 | **State store → Azure Tables** if a dashboard/HA is wanted | ADR-0006 | `Store` is the only persistence module |
| B7 | **Orchestrator process supervision** (restart after a non-memory restore) | Phase 2 | Currently `nohup`; consider an entrypoint or a watchdog |
| B8 | More packs | Brief | ✅ Folded into the booking pack as features: `spa-upsell` (ADR-0007, v4) and `dining-tips` via SharePoint MCP, which replaces `demo-concierge-chat` (ADR-0008, v5) |
| B9 | ✅ **Done 2026-11-23.** Assistant business rules are configurable | E2E run, 2026-11-22 | `BuildSpec.house_rules[]` + `perks[]` (shown on the confirm card, so the human confirms them) → `config.json` `assistant`. Rules go into the assistant prompt below the fixed safety rules; perks are attached to qualifying bookings **by code** (`perks_for`, `/api/quote`). Caps in `validate_spec` and in the site |
| B10 | ✅ **Done 2026-11-23.** Smoke test checks front-end JS | Builder agent, DEMO-0002 | Node 22 installed via apt at bake time (pack v3 snapshot); `smoke.sh` runs `node --check static/*.js` and verifies rules/perks match the confirmed spec |
| B11 | The SharePoint MCP connection reads **as the operator** | S10, 2026-11-25 | Re-create the connection with a dedicated account that can only read the Restaurants list (least privilege); site, list and view are now pinned in the MCP config too (S10c), so even direct MCP callers can only read that list |
