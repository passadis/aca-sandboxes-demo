# ADR-0007: Spa upsell is a feature of the booking pack, not a separate pack

**Status:** Accepted (2026-11-24)

## Context

The brief and the catalog listed `demo-spa-upsell` as its own pack: "an offers page with spa packages and an
assistant that recommends add-ons". Before building it, two things stood out:

- A spa offers page with no booking behind it is a weak demo. In a real hotel the upsell happens **during
  booking** ("would you like to add a couples massage to that suite?"), and that's what a prospect wants to see.
- Every pack is a separate template, warm snapshot, builder brief and smoke test to maintain (ADR-0005).

## Options

1. **Separate pack** as planned: its own site, snapshot and brief.
2. **Feature of `demo-bookings-small`**: `spa-upsell` in `features`, add-ons in `config.json`, offered by the
   booking assistant and priced by code.
3. **Shared base pack** with booking and spa as plug-ins: the most flexible, but too much structure for two
   demos.

## Decision

Option 2. The `spa-upsell` feature adds:

- `config.json` `addons[]`: id, name, description, emoji, price, unit (`per_stay`, `per_person`, `per_night`,
  `per_person_night`), with translations. The builder tailors them to the prospect.
- The assistant may suggest at most two fitting add-ons once a room is chosen. It books an add-on only if the
  guest explicitly accepted it. **Code** validates the ids and computes every amount and total, as it already
  does for rooms and perks (B9).
- A "Spa & extras" section, and add-on lines in the booking confirmation.
- `smoke.sh` checks 3–8 valid add-ons, the pricing arithmetic, and a live booking that includes one. It also
  checks that `config.json` features equal the confirmed spec, so nothing unrequested stays switched on.

`demo-spa-upsell` is removed from the catalog. Pack version 4.

## Consequences

- A "spa upsell" request from the Form is answered with the booking pack plus `spa-upsell`. One snapshot covers
  both scenarios.
- The concierge-chat pack stays separate: it answers questions about the hotel and local tips rather than
  booking, and it's the candidate for the Connector Namespace MCP showcase (decision pending).
- If a prospect ever wants a spa-only site, option 3 is the path; nothing here blocks it.
