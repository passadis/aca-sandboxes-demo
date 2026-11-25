# Upstream issue: Azure/Connectors #180 (filed 2026-11-25)

> Status: **filed** as https://github.com/Azure/Connectors/issues/180 (public, feature request).

| Field | Value |
| --- | --- |
| Target repo | [Azure/Connectors](https://github.com/Azure/Connectors) |
| Template | `feature_request.yml` ("Feature request"), which applies the `enhancement` label |
| Extra labels to suggest | `documentation` (maintainers set labels; the template only auto-applies `enhancement`) |
| Proposed title | `[SharePoint][MCP] Configurable MCP tool results include list authors'/editors' personal data; request output field filtering` |
| Why not MSRC | The data is returned to the connection's own authorized identity, so this is a data-minimization / privacy-by-default request, not a vulnerability. See the report for the judgement call. |
| Source | spike S10 (docs/FINDINGS.md), `docs/FINDINGS.md` (Phase 5, S10), observed 2026-11-25 |

All names, hosts and IDs below are placeholders (`contoso`, `<site>`, `<gateway-id>`, ...).

---

## What problem are you trying to solve?

### Summary

When a configurable MCP connector is built on the SharePoint Online connector with the **Get items** action, every
row returned by the `sharepointonline_GetItems` MCP tool includes the list item's `Author` and `Editor` as expanded
user objects: display name, email, claims/UPN, a profile-photo URL, department and job title. This happens even when
the list has only business columns and the caller only needs those.

This is probably by design for the underlying connector action (Power Automate flows get the same fields). The MCP
surface changes the consequences, though: MCP tool output goes straight into an LLM's context. So an agent that uses
this tool to read, say, a product or FAQ list will by default put the personal data of whoever created or last edited
each row into the model prompt. From there it can show up in model replies to end users, in logs and in traces,
although the agent never needed it.

There is currently no way to stop this in the MCP server configuration:

- The SharePoint **Get items** action has no `$select`-style output parameter. The Excel Online (Business) connector's
  `GetItems` does have `$select`, for comparison.
- **Configure inputs** (User / Agent roles) controls inputs only. Pinning inputs with the **User** role works well
  (for example `dataset` / `table` fixed at configuration time), but nothing restricts outputs.
- The tool does expose `view` ("Limit Columns by View"). Per the
  [Power Automate guidance](https://learn.microsoft.com/sharepoint/dev/business-apps/power-automate/guidance/working-with-get-items-and-get-files#limit-columns-returned-by-view)
  it limits returned columns to those in a list view. **We verified that pinning `view` to the list's default
  "All Items" view (User role in Configure inputs) removes `Author`, `Editor` and the `#Claims` fields.** So a
  mitigation exists, but it is opt-in and undocumented for MCP: by default (`view` left to the agent or unset) the
  person fields are returned, and it relies on someone maintaining a view in the site that never shows
  *Created By* / *Modified By*. Item metadata such as `{Link}`, `{Path}` and `{FullPath}` is still returned.

### Environment

- Azure Connector Namespace (`Microsoft.Web/connectorGateways`), api-version `2026-05-01-preview`, region Germany West Central.
- MCP server: configurable MCP connector (`mcpserverconfigs/<mcp-config-name>`) created in the Connector Namespaces
  portal, connector `sharepointonline`, one tool enabled: **Get items** (`GetItems`), exposed as
  `sharepointonline_GetItems`.
- MCP config setting `settings.textOnlyContent: true`.
- `initialize` reports server "AI Gateway MCP Server" 1.0, protocol `2025-06-18`, no `Mcp-Session-Id`.
- Tool inputs (from `tools/list`): `dataset, table, filter, orderby, top, folderPath, viewScopeOption, view`.
- Connection auth: OAuth, signed in as the connection owner (a named user).
- Client: a minimal JSON-RPC-over-streamable-HTTP MCP client. We called it from an Azure Container Apps sandbox through
  `gatewayConnections` (keyless). The calling path should not matter, because the fields are in the tool result itself.

### Steps to reproduce

1. In a SharePoint site, create a simple custom list with `Title` plus four data columns and add a few rows (as a
   normal named user).
2. In the Connector Namespaces portal, create a **Configurable** MCP connector on **SharePoint**, sign in the connection
   as that user, and enable only **Get items**.
3. From any MCP client, call `initialize`, `tools/list`, then:

   ```json
   {
     "jsonrpc": "2.0",
     "id": 3,
     "method": "tools/call",
     "params": {
       "name": "sharepointonline_GetItems",
       "arguments": {
         "dataset": "https://contoso.sharepoint.com/sites/<site>",
         "table": "<list name or id>",
         "top": 20
       }
     }
   }
   ```

   against `<mcp-endpoint>` (`.../connectorGateways/<gateway-id>/mcpServerConfigs/<mcp-config-name>/mcp`).
4. Inspect `result.content[].text`.

### Actual

`isError: false`, and each row in the text content carries the person fields. One row, sanitized and abridged (other
system fields are omitted here, and values are placeholders):

```json
{
  "Title": "Example row",
  "field_1": 4.5,
  "field_2": "Example value",
  "field_3": "Example value",
  "field_4": 1.2,
  "Author": {
    "@odata.type": "#Microsoft.Azure.Connectors.SharePoint.SPListExpandedUser",
    "Claims": "i:0#.f|membership|user@contoso.com",
    "DisplayName": "<user display name>",
    "Email": "user@contoso.com",
    "Picture": "https://contoso.sharepoint.com/sites/<site>/_layouts/15/UserPhoto.aspx?Size=L&AccountName=user@contoso.com",
    "Department": "<department>",
    "JobTitle": "<job title>"
  },
  "Author#Claims": "i:0#.f|membership|user@contoso.com",
  "Editor": {
    "@odata.type": "#Microsoft.Azure.Connectors.SharePoint.SPListExpandedUser",
    "Claims": "i:0#.f|membership|user@contoso.com",
    "DisplayName": "<user display name>",
    "Email": "user@contoso.com",
    "Picture": "https://contoso.sharepoint.com/sites/<site>/_layouts/15/UserPhoto.aspx?Size=L&AccountName=user@contoso.com",
    "Department": "<department>",
    "JobTitle": "<job title>"
  },
  "Editor#Claims": "i:0#.f|membership|user@contoso.com",
  "{Identifier}": "<identifier>",
  "{IsFolder}": false
}
```

### Expected

A way, at MCP server configuration time, to return only the fields the agent needs, so that personal data of list
authors and editors is not sent to the model unless the configuration explicitly allows it. At a minimum, the docs
should state that these fields are included.

### Impact

- **Data minimization / privacy by default:** agents built on these MCP servers send authors'/editors' email, UPN,
  job title, department and photo URL to the model on every call, by default, without the agent builder choosing to.
- **Leakage to end users:** in public-facing agents (for example a website chat assistant reading a curated list), the
  model can repeat this data in replies. Prompt instructions are not a reliable control for this.
- **Token cost and noise:** for small lists the person and system fields can be larger than the business data.
- **Hard to see:** the portal shows input configuration but nothing about output shape. Builders find this only by
  reading raw tool output.

## Proposed solution

Any of these would help. They are listed roughly from most to least useful to us:

1. **Output field allow-list per MCP tool** in configurable MCP connectors: next to **Configure inputs**, a
   **Configure outputs** step (and the matching property in `mcpserverConfigProperties`) that lists the fields the
   tool may return. It would be applied server-side before the result reaches the client.
2. **A `$select` (or equivalent) parameter on SharePoint Get items**, which can then be pinned with the **User** role
   in **Configure inputs**, the same way `dataset` and `table` can be pinned today.
3. **An option to strip person and system fields** from MCP responses (`Author`, `Editor`, `*#Claims`, `{...}`
   system fields), for example as an MCP config setting. It could be on by default for new configurable MCP
   connectors, or at least when `textOnlyContent` is `true`, since that mode is aimed at model consumption.
4. **Documentation:** a note on the "Create MCP server connectors" page and the SharePoint connector reference that
   Get items results include expanded person fields, plus guidance on minimizing tool output, for example pinning
   `view` to a view without *Created By* / *Modified By* (which we verified works).

## Alternatives considered

- **Filter in our own code after the call (our current workaround).** Our application, not the model, calls the tool
  with pinned arguments, keeps an allow-list of columns, renames them and drops everything else before any text goes
  to the model. This works for us, but it is application code. It does not help agents that connect to the MCP server
  directly (Foundry, Copilot, other MCP clients), where the tool result goes straight to the model.
- **`view` ("Limit Columns by View") pinned with the User role.** Verified to remove the person fields (see above),
  and it's what we use now together with our own allow-list. It isn't a default, isn't documented for MCP, and breaks
  silently if someone adds *Created By* / *Modified By* to that view in SharePoint.
- **Using a different connector or action.** Not a fix: SharePoint lists are a common grounding source, and agents
  should be able to use them safely.

## Additional context

- **Name-based column filtering is brittle** for lists created with **Create list from Excel**: only `Title` keeps a
  meaningful internal name and the other columns come back as `field_1..field_n`. An output allow-list in the MCP
  config (proposal 1) would ideally show display names and map them to internal names, or let the builder rename
  output fields.
- **Configure inputs is helpful here.** Pinning `dataset` / `table` with the **User** role stops the agent from choosing
  which site and list to read with the connection owner's rights. We verified that once pinned, these inputs
  disappear from the tool schema and caller-supplied values for them are **silently ignored** (a call with another
  site still returns the pinned list). That is safe, though an explicit error might help client developers. An
  equivalent control for outputs would complete the picture.
- We may be wrong that this is purely inherited connector behaviour. If there is already a supported way to restrict
  MCP tool output fields, a pointer to it would be appreciated.
