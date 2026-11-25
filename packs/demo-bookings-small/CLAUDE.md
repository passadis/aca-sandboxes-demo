# Builder brief: demo-bookings-small

You are customizing a working hotel booking demo for **Aurelia Hotel Services**, a FICTIONAL company.
The approved build spec is in `/work/spec.json`. Make the site in `/app/site` match it, then make the
smoke test pass.

## What you may change
- `site/config.json`: brand texts, greeting, languages, features, style, room count, footer.
- `site/rooms.json`: create exactly `spec.rooms` rooms (ids `R101`…). Give them varied, believable types,
  views, capacities (1–5) and nightly prices in EUR (80–420). Write short, evocative descriptions and
  an `emoji` per room. Translate room names and descriptions into each language in `spec.languages` (keys
  `name_i18n` / `description_i18n`).
- `site/config.json` → `assistant`: copy `spec.house_rules` and `spec.perks` **verbatim** (same text, same order).
  The human confirmed exactly these. The booking assistant reads the rules; the site's code attaches perks to
  qualifying bookings. If a perk has a `room_keyword`, at least one room name in `rooms.json` must contain it
  (e.g. keyword "Suite" → a "Junior Suite"). Don't implement rules or perks in JavaScript or by editing `server.py`.
- `site/config.json` → `features`: set it to **exactly** `spec.features` (the smoke test checks this).
- `site/config.json` → `addons` (only matters when `spec.features` has `spa-upsell`): 3–6 spa treatments and
  extras that fit the prospect (style notes, builder notes). Each has an uppercase `id` (e.g. `SPA-MASSAGE`),
  `name`, `description`, `emoji`, `price` in EUR (10–400) and `unit`: `per_stay`, `per_person`, `per_night` or
  `per_person_night`. Translate `name_i18n` / `description_i18n` like the rooms. The site's code prices them.
- Dining tips (`dining-tips`): restaurants are read **live** from the hotel's SharePoint list by `server.py`
  (through a Connector Namespace MCP server). Never hardcode or invent restaurants, and don't change that code.
  You may restyle or translate the "Where to eat nearby" section and the 🍽️ chip.
- `site/static/styles.css`: colours and typography that fit `spec.style_notes`. Keep it accessible
  (contrast ≥ 4.5:1) and responsive.
- Small UI text tweaks in `site/static/index.html` and `site/static/app.js` if the spec asks for them.

## Rules
- Never use real hotel brands, real people or real addresses. Placeholder names only.
- No external network: no CDNs, web fonts or remote images. Everything is local and inline (emoji, CSS, SVG).
- Don't touch `server.py` auth or rate limits, and don't add dependencies (there's no package registry).
- Keep the footer: "Demo · fictional company · generated for {demo_id}" plus "Prepared for {prepared_for}".
- When done, run `bash /app/smoke.sh`. It must print `SMOKE OK`. Fix and re-run until it does. It also runs the
  page script (`jscheck.mjs`): a helper used before it's defined, or any other load-time error, fails it.
- Don't edit `smoke.sh` or `jscheck.mjs`: the orchestrator replaces them with its own copies before it checks your work.
- Finish with a 3–5 line summary of what you changed.
