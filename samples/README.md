# Samples

## `restaurants.csv`: data for the dining-tips feature

20 restaurants for the "Where to eat nearby" section and the assistant's recommendations. **All names are
invented** for this demo; any resemblance to a real business is coincidental.

| Column | Example | Used for |
|---|---|---|
| Name | Santorini Breeze | the restaurant name |
| Rating | 4.8 | 1–5 |
| Cuisine | Greek | Greek, Fish, Indian, Vegan, Steakhouse, Fusion |
| Price | High | Normal, High, Very High |
| Distance | 1km | from the hotel |

### Turn it into the SharePoint list and MCP server (optional feature)

1. In a SharePoint site you own: **New → List → From CSV**, upload `restaurants.csv`, name the list `Restaurants`.
2. After `azd up`, in the Connector Namespaces portal (connectors.azure.com), open the namespace it created (`cn-<env>`):
   **MCP connectors → Create → Configurable → SharePoint**, sign in, enable only **Get items**.
3. **Configure inputs**: set **Site Address**, **List Name**, **Top Count** (50) and **Limit Columns by View**
   ("All Items") to **User** with your values. The agent can then only filter or sort this one list, and the view
   keeps the list editors' names and emails out of the results (spike S10, docs/FINDINGS.md).
4. **Settings → API key: Disabled.** The demo sites call the MCP server keyless.
5. Column mapping: SharePoint keeps `Title` for the first column and usually names the others `field_1…field_4`.
   The default `DINING_COLUMNS=name=Title,rating=field_1,cuisine=field_2,price=field_3,distance=field_4` matches
   that. If your list uses other internal names, change it in the azd environment.
6. Run `azd hooks run postprovision`. It finds the MCP server in the namespace, reads the site from step 3 and wires
   the feature in (`DINING_MCP`, `DINING_SITE`); new demos show the restaurant tips.
