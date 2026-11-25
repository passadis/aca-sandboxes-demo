# ADR-0008: Dining tips from SharePoint through a Connector Namespace MCP server

**Status:** Accepted (2026-11-25)

## Context

We wanted to show Connector Namespace **MCP servers** in the demo. The human proposed restaurant
recommendations: the hotel team keeps a SharePoint list of nearby restaurants, and the booking assistant
suggests places to eat before or after booking. The catalog also had a planned `demo-concierge-chat` pack
("answers guest questions about the hotel and local tips").

Constraints found in spike S10:

- A zero-token sandbox (identity hidden, egress `Deny`) can call the MCP server with **no key**: the MCP config
  is a gateway connection of the sandbox and the proxy adds the auth.
- The `GetItems` tool's `dataset` (site) and `table` (list) are **agent parameters**, and the connection reads
  SharePoint **as the operator**. The demo site is public.
- Rows include the editor's name and email; "List from Excel" renames columns to `field_1..n`.

## Options

1. **Model calls the MCP tool** (tool use, model writes the arguments). Most "agentic", but a guest could ask
   the model to read any site or list the operator can see.
2. **Code calls the MCP tool with pinned arguments, model gets the rows as data.** The model still decides
   *what to recommend*; code decides *what is read*.
3. **Read at build time only** (orchestrator or builder fetches once, bakes into config). Safe, but the list
   wouldn't be live, which loses the best demo moment ("edit SharePoint, ask again").

## Decision

Option 2, as feature `dining-tips` of `demo-bookings-small` (pack v5):

- The site's code calls `sharepointonline_GetItems` with site and list pinned from `config/demo.env`
  (`DINING_*`), caches 5 minutes, keeps the last good list on failure.
- A column whitelist (`DINING_COLUMNS` maps name/rating/cuisine/price/distance to the list's internal names)
  drops everything else, including the editor's PII. The list text is marked as data in the prompt.
- **Least privilege:** only builders whose confirmed spec includes `dining-tips` get the MCP gateway connection.
- "Where to eat nearby" section, a 🍽️ chip in the chat, and a smoke test: rows present, whitelisted fields only,
  no `@`, and one live answer that names a listed restaurant.
- `demo-concierge-chat` is folded into the booking pack (same reasoning as ADR-0007) and removed from the catalog.

## Consequences

- The demo shows three integration styles side by side: connector actions (Teams, Forms, Outlook), a connector
  trigger (Forms webhook) and an MCP server (SharePoint), all keyless.
- The connection still reads as the operator. A dedicated read-only account for the SharePoint connection would
  be better least privilege (backlog).
- Anyone who can edit the list can put text in front of the model. The prompt treats it as data, and the model
  can't take actions with side effects beyond proposing bookings that code validates.
- **Update 2026-11-25 (S10c):** site, list, top and view are now pinned in the MCP config itself (Configure
  inputs → User), so the server enforces the list and the "All Items" view drops the person fields. With the code
  pinning and the column allow-list, that's three layers. It also makes option 1 safe to try later: a model calling
  the tool directly could only filter or sort this one list.
- Upstream: a sanitized feature request (output field filtering for MCP tools) is filed as Azure/Connectors#180, source in
  `docs/upstream/mcp-sharepoint-getitems-pii.md`.
