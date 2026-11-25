# Demo script: Demo Concierge (Aurelia Hotel Services)

A ~10-minute live run. Shows three things: **the agent did the work, the human made the call, and the
credentials never touched the code.** Aurelia Hotel Services is fictional.

Ready-to-paste form answers and Teams instructions for every scenario and failure path: [DEMO_FORM_EXAMPLES.md](DEMO_FORM_EXAMPLES.md).

## Before the audience arrives (5 min)

1. `az login` as the operator (an approver), then `./scripts/up.sh`. It's idempotent; check `aca doctor` is green.
   On a new environment, run `azd up` first ([SETUP.md](../SETUP.md)).
2. `./scripts/deploy-orchestrator.sh`. The health check must print `{"ok":true,...}`.
3. Open three windows: Teams › **your team › your channel**; the Form "Aurelia Hotel Services – Demo request"
   (the customer's view); the mailbox you'll put in the form.
4. Optional backstage view: `aca sandbox list` (orchestrator + builders) and the Connector Namespace portal (triggers).

## The run

| # | Who | Do | What the audience sees |
|---|---|---|---|
| 1 | Customer | Submit the Form: name, company, **your email**, "Booking system", what you'd like to see, number of rooms | — |
| 2 | Agent | (automatic, ~10 s) | A **Flow-bot card "DEMO-000N · New demo request"**: summary, suggested pack, rationale, open questions, concerns. *Say: the suspended orchestrator woke on the webhook; no credential exists in it.* |
| 3 | Human | Type instructions (e.g. *"small hotel, 8 rooms, English + Greek, warm Mediterranean style; recommend suites first; suites of 2+ nights get a welcome dinner with wine; offer spa extras and dining tips"*) → **Approve** | Thread: "✅ Approved by … Interpreting…". *Say: the click is the gate; the agent only interprets the words.* |
| 4 | Agent | (~15 s) | Card **"Here's what I understood"**: pack, rooms, features, languages, **assistant rules and perks**, assumptions. *Try **Adjust** once to show re-interpretation, then* **Confirm & build** |
| 5 | Agent | (1–3 min, depends on how much the spec changes) | Thread: builder ready in ~2 s from a warm snapshot → Claude Code customizing → smoke test passed → **🌐 LIVE** link, with what the builder changed |
| 6 | Agent | (automatic) | Thread: "📧 Demo link emailed to the prospect (masked)" + **⏱️ timeline**. Show the email arriving |
| 7 | Anyone | Open the link: rooms, availability, **Book now** / chat bubble; try *"Γεια σας! Δωμάτιο με θέα θάλασσα για δύο, την επόμενη Παρασκευή"*; complete a booking | A working booking site; the assistant answers in the guest's language and confirms an `AUR-…` booking. Suite cards show 🎁 perks; a qualifying booking lists them under **Included** (the code adds them, not the model). Press **🍽️ Where should we eat?**: the assistant recommends from the hotel's live SharePoint list. *Then edit a rating in SharePoint, wait ~5 min, ask again.* With spa extras: a **Spa & extras** section, the assistant offers an add-on once a room is chosen, and the confirmation shows priced add-on lines |
| 8 | — | Leave it idle 10 min, then reopen the link | `aca sandbox get` shows **Stopped**; the page still opens in under a second (OnDemand wake) |

## Talking points (credentials never touched the code)

- Orchestrator → Teams/Forms/Outlook: Connector Namespace connections; the sandbox proxy injects auth. No tokens in code or env.
- Orchestrator → Claude: sandbox managed identity → Foundry, where API keys are **disabled** on the account.
- Builder: **no identity inside, outbound traffic denied**. One egress rule injects a managed-identity token for the model host only.
- Demo site's own assistant: holds a placeholder token; the proxy swaps it at egress.
- Dining tips: the site reads SharePoint through a Connector Namespace **MCP server**, keyless. The code pins
  which list is read, so a guest can't talk the assistant into reading anything else.

## Validated run (2026-11-22, DEMO-0002)

Form → card **14 s** · approve → interpretation **12 s** · Adjust round **46 s** · confirm → LIVE **152 s**
(Claude Code 135 s, $0.48) · email to the form address · builder suspended after 10 idle minutes and woke on the
first visit in **0.97 s** with state intact. All seven Definition-of-Done steps observed.

## Known gaps to mention honestly

- The microphone listens one phrase per click (B1). Page labels are English-only (B3).

## Failure paths (optional, ~6 min)

Use a second Form submission for each. These show that the guardrails are code, not the model's good will.

| Path | Do | What the audience sees |
|---|---|---|
| **Reject** | Press **Reject** on the first card | "🛑 Rejected by …. Nothing will be built." No sandbox is created |
| **Ambiguous / out of catalog** | Approve with *"make it a 40-room resort with a spa booking engine"* | A **"One question before I build"** card. The pack allows 1–20 rooms: the agent usually asks by itself, and if it doesn't, the catalog guard in code turns its spec into this question |
| **Not an approver** | Have a colleague who isn't on the allow-list press **Approve** | "⚠ … is not an approver. Their click was ignored; a fresh card follows." |
| **Build failure → retry** | Before pressing **Confirm & build**, run `./scripts/admin.sh fault`. Then confirm | Claude Code finishes, the page's JS is corrupted on purpose (🧨 message), and the **orchestrator's own smoke test** catches it: a **"Build failed (attempt 1 of 3)"** card, nothing published, no email. Press **Retry build**: a fresh sandbox, same confirmed spec → 🌐 LIVE |

*Say for the last one: the agent said it was done; the platform didn't take its word for it.*

## Afterwards

`./scripts/admin.sh sweep` expires demos older than 24 hours (`DEMO_KEEP_DAYS`); `./scripts/admin.sh expire DEMO-####` takes one down now. `./scripts/demo-access.sh lock` takes all demo
URLs offline overnight without rebuilding (`unlock` brings back the same URLs). `./scripts/teardown.sh` removes everything (`rg-demo-concierge` only).
