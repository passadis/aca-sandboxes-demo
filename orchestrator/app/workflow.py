"""Per-demo state machine. Code owns every transition and every side effect (ADR-0003).

RECEIVED → SUMMARIZED → AWAITING_APPROVAL ─┬─ approve ─→ INTERPRETING ─┬→ AWAITING_CONFIRMATION ─┬─ confirm → CONFIRMED
                     ↑                      │                           └→ CLARIFYING ─ answer ──┐ ├─ adjust → INTERPRETING
                     └─ CHANGES_REQUESTED ←─┤ changes                       ↑ ←──────────────────┘ └─ cancel → CANCELLED
                                            └─ reject → REJECTED
FAILED is reachable from any state. Phase 3 continues CONFIRMED → BUILDING → LIVE.
A failed BUILD posts a card: retry → CONFIRMED → BUILDING (same human-confirmed spec, max MAX_BUILD_ATTEMPTS),
discard → DISCARDED. Other failures stay FAILED for an operator.

Approval security (ADR-0002, spike S8): card callbacks arrive on an anonymous port, so each card carries a
single-use random capability token; the callback must match the token's demo, kind and Teams messageId, the
demo must be in the state that expects it, and the responder's Entra object ID must be on the approver list.
"""
from __future__ import annotations

import datetime as dt
import html
import logging
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Optional

from . import cards, notify
from .store import InvalidTransition, Store

log = logging.getLogger("concierge.workflow")

EXPECTS = {  # card kind -> state that must be current when its callback arrives
    "approval": ("AWAITING_APPROVAL",),
    "confirm": ("AWAITING_CONFIRMATION",),
    "clarify": ("CLARIFYING",),
    "failed": ("FAILED",),
}
MAX_BUILD_ATTEMPTS = 3
FAILED_BUILDER_KEEP_S = 24 * 3600
DECISIONS = {"approval": {"approve", "changes", "reject"},
             "confirm": {"confirm", "adjust", "cancel"},
             "clarify": {"answer", "cancel"},
             "failed": {"retry", "discard"}}


def validate_spec(spec: dict, catalog: dict) -> list[str]:
    """Deterministic guard on the LLM's BuildSpec. Returns human-readable problems."""
    packs = {p["id"]: p for p in catalog["packs"]}
    p = packs.get(spec.get("pack"))
    if p is None:
        return [f"Unknown pack '{spec.get('pack')}'. Available: {', '.join(k for k, v in packs.items() if v['status'] == 'available')}."]
    problems = []
    if p["status"] != "available":
        problems.append(f"Pack '{p['id']}' is {p['status']}, not buildable yet.")
    r = p["params"]["rooms"]
    if not (r["min"] <= int(spec.get("rooms", -1)) <= r["max"]):
        problems.append(f"'{p['id']}' supports {r['min']}–{r['max']} rooms, not {spec.get('rooms')}.")
    extra = sorted(set(spec.get("features", [])) - set(p["features"]))
    if extra:
        problems.append(f"'{p['id']}' doesn't offer: {', '.join(extra)}.")
    rules, perks = spec.get("house_rules", []), spec.get("perks", [])
    if len(rules) > 6 or any(len(r) > 200 for r in rules):
        problems.append("The assistant takes at most 6 house rules of up to 200 characters each.")
    if len(perks) > 4 or any(len(x.get("title", "")) > 80 or len(x.get("details", "")) > 200 for x in perks):
        problems.append("The assistant takes at most 4 perks (title up to 80, details up to 200 characters).")
    if any(x.get("min_nights", 0) < 0 or x.get("min_nights", 0) > 30 for x in perks):
        problems.append("A perk's minimum stay must be 0–30 nights.")
    return problems


class Workflow:
    def __init__(self, store: Store, connectors: Any, agent: Any, catalog: dict, approvers: tuple[str, ...],
                 cards_base: str, run_async: Optional[Callable[[Callable[[], None]], None]] = None,
                 builder: Any = None, keep_days: int = 7, remind_after_h: float = 4,
                 clock: Callable[[], float] = time.time):
        self.store, self.cx, self.agent, self.catalog = store, connectors, agent, catalog
        self.builder = builder
        self.keep_days, self.remind_after_h, self.clock = keep_days, remind_after_h, clock
        self._last_sweep = 0.0
        self.approvers = {a.lower() for a in approvers}
        self.cards_base = cards_base.rstrip("/")
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="wf")
        self._run_async = run_async or (lambda fn: self._pool.submit(self._guard, fn))
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    # ---- infrastructure ------------------------------------------------------
    def _lock(self, demo_id: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(demo_id, threading.Lock())

    def _guard(self, fn: Callable[[], None]) -> None:
        try:
            fn()
        except Exception:  # never let a background job die silently
            log.exception("background job failed")

    def _say(self, demo_id: str, text: str) -> None:
        """Status line in the demo's Teams thread (falls back to a top-level post)."""
        demo = self.store.get(demo_id)
        msg = f"<b>{demo_id}</b> · {text}"
        try:
            if demo and demo.thread_message_id:
                self.cx.reply(demo.thread_message_id, msg)
            else:
                self.cx.post_message(msg)
        except Exception:
            log.exception("could not post status for %s", demo_id)

    def _fail(self, demo_id: str, step: str, err: Exception) -> None:
        log.error("%s failed at %s: %s", demo_id, step, err)
        try:
            self.store.revoke_open_tokens(demo_id)
            self.store.transition(demo_id, "FAILED", f"{step}: {type(err).__name__}")
        finally:
            self._say(demo_id, f"❌ Failed while {step}: {html.escape(str(err)[:200])}. "
                               "A human needs to look at this; nothing was built.")

    def _post_card(self, demo_id: str, kind: str, card: dict, update_message: str) -> str:
        token = secrets.token_urlsafe(24)  # 192-bit capability, only its hash is stored
        self.store.add_token(token, demo_id, kind)
        msg_id = self.cx.post_card_and_wait(card, f"{self.cards_base}/cards/{token}", update_message)
        self.store.bind_token_message(token, msg_id)
        self.store.set_thread(demo_id, msg_id)
        return msg_id

    # ---- inbound: Forms webhook ----------------------------------------------
    def on_form_response(self, form_id: str, response_id: int) -> tuple[str, bool]:
        self.maybe_sweep()
        demo, created = self.store.create_demo_if_absent(form_id, int(response_id))
        if created:
            log.info("%s created for form response %s", demo.demo_id, response_id)
            self._run_async(lambda: self._summarize_and_ask(demo.demo_id))
        else:
            log.info("duplicate form event for response %s -> %s (%s), ignored", response_id, demo.demo_id, demo.state)
        return demo.demo_id, created

    def _summarize_and_ask(self, demo_id: str, feedback: str = "") -> None:
        with self._lock(demo_id):
            demo = self.store.get(demo_id)
            step = "reading the form"
            try:
                if "form" not in demo.data:
                    form = self.cx.form_response(demo.form_id, demo.response_id)
                    demo = self.store.update_data(demo_id, form=form)
                step = "summarizing"
                prev = demo.data.get("summary")
                summary = self.agent.summarize(demo.data["form"], self.catalog, feedback, prev).model_dump()
                revision = int(demo.data.get("revision", -1)) + 1
                self.store.update_data(demo_id, summary=summary, revision=revision)
                self.store.transition(demo_id, "SUMMARIZED", f"revision {revision}")
                step = "posting the approval card"
                self._post_card(demo_id, "approval", cards.approval_card(demo_id, summary, revision),
                                "Thanks — the concierge received your decision.")
                self.store.transition(demo_id, "AWAITING_APPROVAL")
                if revision:
                    self._say(demo_id, f"🔁 Revised suggestion posted (revision {revision}). Waiting for approval.")
            except Exception as e:
                self._fail(demo_id, step, e)

    # ---- inbound: card clicks (anonymous port) --------------------------------
    def on_card_response(self, token: str, payload: dict) -> tuple[int, str]:
        self.maybe_sweep()
        tok = self.store.get_token(token)
        if tok is None:
            return 404, "unknown card"
        if tok.used_at is not None:
            return 200, "already handled"           # Teams/connector re-delivery is harmless
        data = payload.get("data") or {}
        responder = payload.get("responder") or {}
        oid = str(responder.get("objectId", "")).lower()
        if tok.card_message_id and str(payload.get("messageId")) != tok.card_message_id:
            log.warning("%s: messageId mismatch on %s card", tok.demo_id, tok.kind)
            return 409, "card mismatch"
        if data.get("demo") != tok.demo_id or data.get("kind") != tok.kind \
                or data.get("decision") not in DECISIONS[tok.kind]:
            return 400, "unexpected card data"
        if not self.store.consume_token(token):
            return 200, "already handled"
        demo = self.store.get(tok.demo_id)
        if demo.state not in EXPECTS[tok.kind]:
            log.warning("%s: %s card answered in state %s, ignored", tok.demo_id, tok.kind, demo.state)
            return 200, "stale card"
        who = html.escape(responder.get("displayName") or responder.get("email") or oid or "someone")
        if oid not in self.approvers:
            # The Teams card is now spent, so re-post a fresh one for a real approver.
            self._say(tok.demo_id, f"⚠ {who} is not an approver. Their click was ignored; a fresh card follows.")
            self._run_async(lambda: self._repost(tok.demo_id, tok.kind))
            return 200, "not an approver"
        decision = data["decision"]
        text = (data.get("instructions") or "").strip()
        self.store.update_data(tok.demo_id, last_decision={"kind": tok.kind, "decision": decision,
                                                          "by": oid, "at": payload.get("responseTime")})
        self._run_async(lambda: self._dispatch(tok.demo_id, tok.kind, decision, text, who))
        return 200, "accepted"

    def _repost(self, demo_id: str, kind: str) -> None:
        demo = self.store.get(demo_id)
        if kind == "approval":
            self._post_card(demo_id, kind, cards.approval_card(demo_id, demo.data["summary"], demo.data.get("revision", 0)),
                            "Thanks — the concierge received your decision.")
        elif kind == "confirm":
            self._post_card(demo_id, kind, cards.confirm_card(demo_id, demo.data["interpretation"]), "Thanks!")
        elif kind == "failed":
            self._post_failed_card(demo_id)
        else:
            self._post_card(demo_id, kind, cards.clarify_card(demo_id, demo.data["interpretation"]), "Thanks!")

    def _dispatch(self, demo_id: str, kind: str, decision: str, text: str, who: str) -> None:
        quoted = f" — <i>“{html.escape(text[:300])}”</i>" if text else ""
        build = False
        with self._lock(demo_id):
            try:
                if kind == "approval" and decision == "reject":
                    self.store.transition(demo_id, "REJECTED", who, expect=EXPECTS[kind])
                    self._say(demo_id, f"🛑 Rejected by {who}{quoted}. Nothing will be built.")
                    return
                if kind == "approval" and decision == "changes":
                    self.store.transition(demo_id, "CHANGES_REQUESTED", who, expect=EXPECTS[kind])
                    self._say(demo_id, f"✏️ {who} requested changes{quoted}. Revising my suggestion…")
                elif kind in ("confirm", "clarify") and decision == "cancel":
                    self.store.transition(demo_id, "CANCELLED", who, expect=EXPECTS[kind])
                    self._say(demo_id, f"🛑 Cancelled by {who}{quoted}. Nothing will be built.")
                    return
                elif kind == "failed" and decision == "discard":
                    self.store.transition(demo_id, "DISCARDED", who, expect=EXPECTS[kind])
                    self._delete_failed_builder(demo_id)
                    self._say(demo_id, f"🗑️ Discarded by {who}{quoted}. The failed builder sandbox was deleted.")
                    return
                elif kind == "failed" and decision == "retry":
                    if int(self.store.get(demo_id).data.get("build_attempts", 0)) >= MAX_BUILD_ATTEMPTS:
                        self._say(demo_id, f"⚠ {who}: the retry limit ({MAX_BUILD_ATTEMPTS} attempts) is reached. "
                                           "Discard this demo or ask an operator to look at the failed sandbox.")
                        self._run_async(lambda: self._post_failed_card(demo_id))
                        return
                    self.store.transition(demo_id, "CONFIRMED", f"retry by {who}", expect=EXPECTS[kind])
                    self._delete_failed_builder(demo_id)
                    self._say(demo_id, f"🔁 {who} asked for a retry. Rebuilding from the same confirmed spec…")
                    build = True
                elif kind == "confirm" and decision == "confirm":
                    self.store.transition(demo_id, "CONFIRMED", who, expect=EXPECTS[kind])
                    self._say(demo_id, f"✅ {who} confirmed the build spec. Starting the build…")
                    build = True
                else:  # approve / adjust / answer → (re)interpret with the human's text
                    label = {"approve": f"✅ Approved by {who}{quoted}. Interpreting your instructions…",
                             "adjust": f"✏️ {who} asked for adjustments{quoted}. Re-interpreting…",
                             "answer": f"💬 {who} answered{quoted}. Re-interpreting…"}[decision]
                    if decision == "approve":
                        self.store.transition(demo_id, "APPROVED", who, expect=EXPECTS[kind])
                        self.store.transition(demo_id, "INTERPRETING", who)
                    else:
                        self.store.transition(demo_id, "INTERPRETING", who, expect=EXPECTS[kind])
                    self._say(demo_id, label)
            except InvalidTransition as e:
                log.warning("ignored: %s", e)
                return
        if build:
            self._build(demo_id)
            return
        if kind == "approval" and decision == "changes":
            self._summarize_and_ask(demo_id, feedback=text or "Please reconsider the suggestion.")
        else:
            self._interpret(demo_id, text)

    def _build(self, demo_id: str) -> None:
        """CONFIRMED → BUILDING → LIVE (or FAILED). Only ever reached through a human-confirmed spec."""
        with self._lock(demo_id):
            try:
                self.store.transition(demo_id, "BUILDING", expect=("CONFIRMED",))
            except InvalidTransition as e:
                log.warning("build ignored: %s", e)
                return
        if self.builder is None:
            self._fail(demo_id, "building", RuntimeError("no builder configured"))
            return
        demo = self.store.get(demo_id)
        spec = demo.data["interpretation"]["spec"]
        pack = next((p for p in self.catalog["packs"] if p["id"] == spec["pack"]), None)
        attempt = int(demo.data.get("build_attempts", 0)) + 1
        self.store.update_data(demo_id, build_attempts=attempt)
        try:
            res = self.builder.build(demo_id, spec, pack, lambda msg: self._say(demo_id, msg))
        except Exception as e:
            sid = getattr(e, "sandbox_id", "")
            self.store.update_data(demo_id, build={"sandbox_id": sid, "error": str(e)[:500]})
            log.error("%s build attempt %d failed: %s", demo_id, attempt, e)
            self.store.revoke_open_tokens(demo_id)
            self.store.transition(demo_id, "FAILED", f"building: {type(e).__name__}")
            try:
                self._post_failed_card(demo_id)
            except Exception:
                log.exception("could not post failed card for %s", demo_id)
                self._say(demo_id, f"❌ Build failed: {html.escape(str(e)[:200])}. Nothing was published.")
            return
        self.store.update_data(demo_id, build={"sandbox_id": res.sandbox_id, "url": res.url, "summary": res.summary,
                                               "seconds_agent": res.seconds_agent, "seconds_total": res.seconds_total,
                                               "cost_usd": res.cost_usd, "pack_snapshot": pack["snapshot"]["name"]})
        self.store.transition(demo_id, "LIVE", res.url)
        summary = html.escape(res.summary).replace("\n", "<br>")
        self._say(demo_id, f"🌐 <b>LIVE</b>: <a href=\"{res.url}\">{res.url}</a><br>"
                           f"Built in {res.seconds_total}s (agent {res.seconds_agent}s, ${res.cost_usd:.2f}). "
                           f"The sandbox suspends when idle and wakes on the first visit.<br><br><i>What the builder agent changed:</i><br>{summary}")
        self._notify_prospect(demo_id)
        self._say(demo_id, self._timeline(demo_id))

    def _post_failed_card(self, demo_id: str) -> None:
        demo = self.store.get(demo_id)
        b = demo.data.get("build") or {}
        self._post_card(demo_id, "failed", cards.failed_card(demo_id, b.get("error", "unknown error"),
                                                             int(demo.data.get("build_attempts", 1)),
                                                             MAX_BUILD_ATTEMPTS, b.get("sandbox_id", "")),
                        "Thanks — the concierge received your decision.")

    def _delete_failed_builder(self, demo_id: str) -> None:
        b = (self.store.get(demo_id).data.get("build") or {})
        sid = b.get("sandbox_id")
        if not sid or b.get("deleted") or self.builder is None:
            return
        try:
            self.builder.delete_sandbox(sid)
        except Exception as e:  # already gone is fine
            log.info("%s failed builder delete: %s", demo_id, e)
        self.store.update_data(demo_id, build=dict(b, deleted=True))

    # ---- Phase 4: notify + lifecycle -------------------------------------------------------------
    def _notify_prospect(self, demo_id: str) -> None:
        """Email the demo link to the address given in the Form. Exactly once, only after LIVE."""
        demo = self.store.get(demo_id)
        if demo.state != "LIVE" or demo.data.get("notified"):
            return
        form, spec, build = demo.data.get("form", {}), demo.data["interpretation"]["spec"], demo.data["build"]
        to = str(form.get("Email", "")).strip()
        if not notify.valid_email(to):
            self._say(demo_id, "⚠ The form has no valid email address, so the link was <b>not</b> emailed. Share it manually.")
            return
        expires = dt.date.fromtimestamp(self.clock()) + dt.timedelta(days=self.keep_days)
        subject, body = notify.prospect_email(demo_id, form.get("Name", ""), spec.get("prepared_for", ""),
                                              build["url"], spec, expires)
        try:
            self.cx.send_mail(to, subject, body)
        except Exception as e:
            log.error("%s email failed: %s", demo_id, e)
            self._say(demo_id, f"⚠ The demo is live, but emailing the link failed: {html.escape(str(e)[:150])}")
            return
        self.store.update_data(demo_id, notified={"at": self.clock(), "to": notify.mask(to), "expires": expires.isoformat()})
        self._say(demo_id, f"📧 Demo link emailed to the prospect ({notify.mask(to)}). It's available until {expires:%d %b %Y}.")

    def _timeline(self, demo_id: str) -> str:
        """Per-stage timings, so humans can see where time went (agent vs. human wait)."""
        hist = self.store.history(demo_id)
        label = {"SUMMARIZED": "🤖 summarized", "AWAITING_APPROVAL": "📨 approval card posted",
                 "APPROVED": "👤 approved", "AWAITING_CONFIRMATION": "🤖 interpretation posted",
                 "CONFIRMED": "👤 confirmed", "LIVE": "🏗️ built & smoke-tested", "CHANGES_REQUESTED": "👤 changes requested"}
        parts, prev = [], hist[0]["at"] if hist else 0
        for h in hist[1:]:
            if h["to_state"] in label:
                parts.append(f"{label[h['to_state']]} +{int(h['at'] - prev)}s")
                prev = h["at"]
        total = int(hist[-1]["at"] - hist[0]["at"]) if hist else 0
        return "⏱️ Timeline: " + " → ".join(parts) + f" · total {total // 60}m{total % 60:02d}s from form to live link."

    def maybe_sweep(self, min_interval_s: float = 600) -> None:
        """No scheduler on this platform (CHALLENGE C7): sweep opportunistically on inbound events."""
        if self.clock() - self._last_sweep >= min_interval_s:
            self._last_sweep = self.clock()
            self._run_async(self.sweep)

    def expire(self, demo_id: str, note: str, message: str) -> bool:
        """LIVE → EXPIRED: delete the builder sandbox, revoke cards, tell the thread. Used by the sweep and by the
        operator (/admin/expire). Returns False if the demo isn't LIVE."""
        demo = self.store.get(demo_id)
        if demo is None or demo.state != "LIVE":
            return False
        sid = (demo.data.get("build") or {}).get("sandbox_id")
        try:
            if sid and self.builder is not None:
                self.builder.delete_sandbox(sid)
        except Exception as e:  # already gone (platform auto-delete) is fine
            log.info("%s sandbox delete: %s", demo_id, e)
        self.store.revoke_open_tokens(demo_id)
        self.store.transition(demo_id, "EXPIRED", note, expect=("LIVE",))
        self._say(demo_id, message)
        return True

    def sweep(self) -> dict:
        """Expire live demos past keep_days (delete the builder sandbox) and remind about stale decisions once."""
        now, report = self.clock(), {"expired": [], "reminded": []}
        for demo in self.store.list():
            if demo.state == "LIVE":
                live_at = self.store.entered_at(demo.demo_id, "LIVE") or now
                if now - live_at >= self.keep_days * 86400:
                    self.expire(demo.demo_id, f"after {self.keep_days}d",
                                f"🧹 Expired after {self.keep_days} day(s): the demo sandbox was deleted and the link no longer works.")
                    report["expired"].append(demo.demo_id)
            elif demo.state == "FAILED" and (demo.data.get("build") or {}).get("sandbox_id") \
                    and not demo.data["build"].get("deleted"):
                failed_at = self.store.entered_at(demo.demo_id, "FAILED") or now
                if now - failed_at >= FAILED_BUILDER_KEEP_S:
                    self._delete_failed_builder(demo.demo_id)
                    report.setdefault("failed_builders_deleted", []).append(demo.demo_id)
            elif demo.state in ("AWAITING_APPROVAL", "AWAITING_CONFIRMATION", "CLARIFYING"):
                since = self.store.entered_at(demo.demo_id, demo.state) or now
                key = f"{demo.state}@{int(since)}"
                if now - since >= self.remind_after_h * 3600 and demo.data.get("reminded") != key:
                    self.store.update_data(demo.demo_id, reminded=key)
                    hours = (now - since) / 3600
                    self._say(demo.demo_id, f"⏰ Reminder: waiting for a human decision for {hours:.0f}h "
                                            f"({demo.state.replace('_', ' ').lower()}). The card above still works.")
                    report["reminded"].append(demo.demo_id)
        return report

    def _interpret(self, demo_id: str, text: str) -> None:
        with self._lock(demo_id):
            demo = self.store.get(demo_id)
            step = "interpreting your instructions"
            try:
                instructions = "\n".join(filter(None, [*demo.data.get("instructions_log", []), text]))
                self.store.update_data(demo_id, instructions_log=[*demo.data.get("instructions_log", []), text] if text
                                       else demo.data.get("instructions_log", []))
                prior = (demo.data.get("interpretation") or {}).get("spec")
                interp = self.agent.interpret(demo.data["form"], demo.data["summary"], self.catalog,
                                              instructions, prior).model_dump()
                problems = validate_spec(interp["spec"], self.catalog) if interp["outcome"] == "spec" else []
                if problems:  # deterministic guard overrides the model
                    interp["outcome"] = "clarify"
                    interp["clarifying_question"] = " ".join(problems) + " What should I do instead?"
                self.store.update_data(demo_id, interpretation=interp)
                step = "posting my interpretation"
                if interp["outcome"] == "clarify":
                    self._post_card(demo_id, "clarify", cards.clarify_card(demo_id, interp), "Thanks!")
                    self.store.transition(demo_id, "CLARIFYING")
                else:
                    self._post_card(demo_id, "confirm", cards.confirm_card(demo_id, interp),
                                    "Thanks — the concierge received your decision.")
                    self.store.transition(demo_id, "AWAITING_CONFIRMATION")
            except Exception as e:
                self._fail(demo_id, step, e)
