"""State-machine and security tests with fake connectors/agent (no Azure calls).
Run:  uv run --with pydantic --with pytest pytest orchestrator/tests -q
"""
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.llm import BuildSpec, Interpretation, Summary  # noqa: E402
from app.store import Store  # noqa: E402
from app.workflow import Workflow, validate_spec  # noqa: E402

CATALOG = json.loads((pathlib.Path(__file__).resolve().parents[2] / "packs" / "index.json").read_text())
APPROVER = "00000000-0000-4000-8000-0000000000a1"
FORM = "form-1"


class FakeCx:
    def __init__(self):
        self.cards, self.replies, self.n, self.mails = [], [], 0, []

    def send_mail(self, to, subject, html):
        self.mails.append((to, subject, html))

    def form_response(self, form_id, response_id):
        return {"Name": "Ada Test", "Company": "Example Ltd", "Email": "ada@example.test",
                "Demo Scenario": "Booking system", "Number of rooms": "16",
                "What you'd like to see": "AI chat that books rooms"}

    def post_card_and_wait(self, card, url, update):
        self.n += 1
        mid = f"msg-{self.n}"
        self.cards.append({"id": mid, "card": card, "token": url.rsplit("/", 1)[-1]})
        return mid

    def reply(self, parent, html):
        self.replies.append(html)

    def post_message(self, html):
        self.replies.append(html)
        return "top"


def spec(**kw):
    base = dict(pack="demo-bookings-small", rooms=16, features=["nl-booking", "chat-widget"],
                primary_language="en", languages=["en", "el"], prepared_for="Example Ltd",
                style_notes="warm", builder_notes="chat bubble + Book now", house_rules=[], perks=[])
    base.update(kw)
    return BuildSpec(**base)


class FakeAgent:
    def __init__(self):
        self.next_interp = Interpretation(outcome="spec", understanding="16-room booking site", clarifying_question="",
                                          assumptions=["English primary"], spec=spec())
        self.summaries = 0

    def summarize(self, form, catalog, feedback="", previous=None):
        self.summaries += 1
        return Summary(headline="Example Ltd wants a booking demo", customer_name="Ada", customer_company="Example Ltd",
                       wants=["AI booking chat"], suggested_pack="demo-bookings-small", suggested_rooms=16,
                       suggested_features=["nl-booking"], rationale="fits", open_questions=[], concerns=[])

    def interpret(self, form, summary, catalog, instructions, prior=None):
        return self.next_interp


class FakeBuilder:
    def __init__(self, fail=False):
        self.fail, self.calls, self.deleted = fail, [], []

    def delete_sandbox(self, sid):
        self.deleted.append(sid)

    def build(self, demo_id, spec, pack, say):
        self.calls.append((demo_id, spec["pack"], pack["snapshot"]["name"]))
        say("builder ready")
        n = len(self.calls)
        if self.fail:                       # True/1 = fail once; an int = fail that many times
            self.fail = self.fail - 1 if self.fail is not True else False
            from app.builder import BuildFailed
            raise BuildFailed("smoke test failed: SMOKE FAIL JS syntax error", f"sbx-{n}")
        from app.builder import BuildResult
        return BuildResult(f"sbx-{n}", f"https://sbx-{n}--8080.region.adcproxy.io", "changed config", 50, 70, 0.26)


@pytest.fixture
def env():
    cx, agent = FakeCx(), FakeAgent()
    wf = Workflow(Store(":memory:"), cx, agent, CATALOG, (APPROVER,), "https://x--8081.region.adcproxy.io",
                  run_async=lambda fn: fn(), builder=FakeBuilder())  # synchronous for tests
    return wf, cx, agent


def click(wf, cx, idx, decision, kind, oid=APPROVER, text="", demo="DEMO-0001"):
    c = cx.cards[idx]
    return wf.on_card_response(c["token"], {
        "messageId": c["id"], "responder": {"objectId": oid, "displayName": "Alex Approver"},
        "data": {"decision": decision, "demo": demo, "kind": kind, "instructions": text}})


def state(wf):
    return wf.store.get("DEMO-0001").state


def test_form_creates_demo_and_posts_approval_card(env):
    wf, cx, _ = env
    assert wf.on_form_response(FORM, 1) == ("DEMO-0001", True)
    assert state(wf) == "AWAITING_APPROVAL"
    assert len(cx.cards) == 1 and cx.cards[0]["card"]["actions"][0]["title"] == "Approve"


def test_duplicate_webhook_is_harmless(env):
    wf, cx, agent = env
    wf.on_form_response(FORM, 1)
    assert wf.on_form_response(FORM, 1) == ("DEMO-0001", False)
    assert len(cx.cards) == 1 and agent.summaries == 1


def test_happy_path_to_live(env):
    wf, cx, _ = env
    wf.on_form_response(FORM, 1)
    assert click(wf, cx, 0, "approve", "approval", text="small hotel") == (200, "accepted")
    assert state(wf) == "AWAITING_CONFIRMATION" and len(cx.cards) == 2
    assert wf.builder.calls == []                                     # nothing built before confirmation
    assert click(wf, cx, 1, "confirm", "confirm") == (200, "accepted")
    assert state(wf) == "LIVE"
    assert wf.builder.calls == [("DEMO-0001", "demo-bookings-small", CATALOG["packs"][0]["snapshot"]["name"])]
    assert wf.store.get("DEMO-0001").data["build"]["url"].startswith("https://")
    assert any("LIVE" in r for r in cx.replies)
    hist = [h["to_state"] for h in wf.store.history("DEMO-0001")]
    assert hist == ["RECEIVED", "SUMMARIZED", "AWAITING_APPROVAL", "APPROVED", "INTERPRETING",
                    "AWAITING_CONFIRMATION", "CONFIRMED", "BUILDING", "LIVE"]


def test_build_failure_is_reported_and_nothing_published(env):
    wf, cx, _ = env
    wf.builder.fail = True
    wf.on_form_response(FORM, 1)
    click(wf, cx, 0, "approve", "approval")
    click(wf, cx, 1, "confirm", "confirm")
    assert state(wf) == "FAILED"
    assert "url" not in wf.store.get("DEMO-0001").data["build"]
    card = cx.cards[-1]["card"]
    assert "Build failed (attempt 1 of 3)" in json.dumps(card)
    assert [a["title"] for a in card["actions"]] == ["Retry build", "Discard"]
    assert cx.mails == [] and wf.builder.deleted == []                     # kept for inspection, nothing sent


def test_build_runs_once_even_if_confirm_redelivered(env):
    wf, cx, _ = env
    wf.on_form_response(FORM, 1)
    click(wf, cx, 0, "approve", "approval")
    click(wf, cx, 1, "confirm", "confirm")
    assert click(wf, cx, 1, "confirm", "confirm") == (200, "already handled")
    assert len(wf.builder.calls) == 1


def test_token_is_single_use(env):
    wf, cx, _ = env
    wf.on_form_response(FORM, 1)
    click(wf, cx, 0, "approve", "approval")
    assert click(wf, cx, 0, "reject", "approval") == (200, "already handled")
    assert state(wf) == "AWAITING_CONFIRMATION"


def test_non_approver_cannot_approve_and_card_is_reposted(env):
    wf, cx, _ = env
    wf.on_form_response(FORM, 1)
    assert click(wf, cx, 0, "approve", "approval", oid="someone-else") == (200, "not an approver")
    assert state(wf) == "AWAITING_APPROVAL" and len(cx.cards) == 2
    assert any("not an approver" in r for r in cx.replies)


def test_forged_payloads_rejected(env):
    wf, cx, _ = env
    wf.on_form_response(FORM, 1)
    c = cx.cards[0]
    assert wf.on_card_response("not-a-token", {})[0] == 404
    assert wf.on_card_response(c["token"], {"messageId": "other", "responder": {"objectId": APPROVER},
                                            "data": {"decision": "approve", "demo": "DEMO-0001", "kind": "approval"}})[0] == 409
    assert click(wf, cx, 0, "confirm", "approval")[0] == 400          # decision not valid for this card
    assert click(wf, cx, 0, "approve", "approval", demo="DEMO-0999")[0] == 400
    assert state(wf) == "AWAITING_APPROVAL"                            # token still usable by the real click
    assert click(wf, cx, 0, "approve", "approval") == (200, "accepted")


def test_reject_and_changes(env):
    wf, cx, agent = env
    wf.on_form_response(FORM, 1)
    click(wf, cx, 0, "changes", "approval", text="make it 5 rooms")
    assert state(wf) == "AWAITING_APPROVAL" and agent.summaries == 2 and len(cx.cards) == 2
    click(wf, cx, 1, "reject", "approval")
    assert state(wf) == "REJECTED"


def test_catalog_guard_turns_bad_spec_into_question(env):
    wf, cx, agent = env
    agent.next_interp = Interpretation(outcome="spec", understanding="x", clarifying_question="", assumptions=[],
                                       spec=spec(rooms=40))
    wf.on_form_response(FORM, 1)
    click(wf, cx, 0, "approve", "approval")
    assert state(wf) == "CLARIFYING"
    assert "1–20 rooms" in json.dumps(cx.cards[-1]["card"], ensure_ascii=False)


def test_validate_spec_rules():
    assert validate_spec(spec().model_dump(), CATALOG) == []
    assert "Unknown pack" in validate_spec(spec(pack="demo-spa-upsell", rooms=0).model_dump(), CATALOG)[0]  # ADR-0007
    assert validate_spec(spec(features=["nl-booking", "spa-upsell"]).model_dump(), CATALOG) == []           # now a feature
    assert "Unknown pack" in validate_spec(spec(pack="demo-concierge-chat", rooms=0).model_dump(), CATALOG)[0]  # ADR-0008
    assert validate_spec(spec(features=["nl-booking", "dining-tips"]).model_dump(), CATALOG) == []


def test_llm_failure_marks_failed_and_tells_humans(env):
    wf, cx, agent = env
    agent.summarize = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("model declined"))
    wf.on_form_response(FORM, 1)
    assert state(wf) == "FAILED" and any("Failed" in r for r in cx.replies)


# ---------------------------------------------------------------- Phase 4: notify + lifecycle
def go_live(wf, cx):
    wf.on_form_response(FORM, 1)
    click(wf, cx, 0, "approve", "approval")
    click(wf, cx, 1, "confirm", "confirm")


def test_prospect_emailed_once_after_live_to_form_address(env):
    wf, cx, _ = env
    go_live(wf, cx)
    assert state(wf) == "LIVE" and len(cx.mails) == 1
    to, subject, body = cx.mails[0]
    assert to == "ada@example.test" and "DEMO-0001" in subject and "https://sbx-1--8080" in body
    assert "fictional" in body.lower()
    assert any("emailed to the prospect (a***@example.test)" in r for r in cx.replies)   # masked in Teams
    assert not any("ada@example.test" in r for r in cx.replies)
    wf._notify_prospect("DEMO-0001")                                     # re-run is a no-op
    assert len(cx.mails) == 1
    assert any(r.startswith("<b>DEMO-0001</b> · ⏱️ Timeline") for r in cx.replies)


def test_no_email_before_live_or_without_valid_address(env):
    wf, cx, _ = env
    cx.form_response = lambda f, r: {"Name": "X", "Company": "Y", "Email": "not-an-email"}
    go_live(wf, cx)
    assert state(wf) == "LIVE" and cx.mails == []
    assert any("not</b> emailed" in r for r in cx.replies)


def test_sweep_expires_old_live_demos_and_deletes_sandbox(env):
    wf, cx, _ = env
    go_live(wf, cx)
    now = [wf.clock()]
    wf.clock = lambda: now[0]
    assert wf.sweep() == {"expired": [], "reminded": []}
    now[0] += 7 * 86400 + 1
    assert wf.sweep()["expired"] == ["DEMO-0001"]
    assert state(wf) == "EXPIRED" and wf.builder.deleted == ["sbx-1"]
    assert wf.sweep()["expired"] == []                                     # idempotent


def test_sweep_reminds_once_per_waiting_state(env):
    wf, cx, _ = env
    wf.on_form_response(FORM, 1)
    now = [wf.clock() + 5 * 3600]
    wf.clock = lambda: now[0]
    assert wf.sweep()["reminded"] == ["DEMO-0001"]
    assert wf.sweep()["reminded"] == []
    assert sum("Reminder" in r for r in cx.replies) == 1


def test_validate_spec_caps_house_rules_and_perks():
    cat = json.loads((pathlib.Path(__file__).parents[2] / "packs" / "index.json").read_text(encoding="utf-8"))
    ok = spec(house_rules=["Recommend suites first"],
              perks=[{"title": "Welcome dinner with wine", "details": "Dinner for two on arrival.",
                      "room_keyword": "Suite", "min_nights": 2}]).model_dump()
    assert validate_spec(ok, cat) == []
    too_many = spec(house_rules=[f"rule {i}" for i in range(7)]).model_dump()
    assert any("house rules" in p for p in validate_spec(too_many, cat))
    bad_nights = dict(ok, perks=[dict(ok["perks"][0], min_nights=99)])
    assert any("minimum stay" in p for p in validate_spec(bad_nights, cat))


def test_confirm_card_shows_rules_and_perks():
    from app.cards import confirm_card
    s = spec(house_rules=["Recommend suites first"],
             perks=[{"title": "Welcome dinner", "details": "x", "room_keyword": "Suite", "min_nights": 2}]).model_dump()
    text = json.dumps(confirm_card("DEMO-0009", {"understanding": "u", "assumptions": [], "spec": s}))
    assert "Recommend suites first" in text and "Welcome dinner (Suite rooms, 2+ nights)" in text


def fail_build(wf, cx, times=1):
    wf.builder.fail = times
    wf.on_form_response(FORM, 1)
    click(wf, cx, 0, "approve", "approval")
    click(wf, cx, 1, "confirm", "confirm")
    assert state(wf) == "FAILED"


def test_retry_after_failed_build_goes_live_with_same_spec(env):
    wf, cx, _ = env
    fail_build(wf, cx)
    assert click(wf, cx, 2, "retry", "failed") == (200, "accepted")
    assert state(wf) == "LIVE"
    assert wf.builder.deleted == ["sbx-1"]                                 # failed sandbox removed on retry
    assert len(wf.builder.calls) == 2 and len(cx.mails) == 1
    hist = [h["to_state"] for h in wf.store.history("DEMO-0001")]
    assert hist[-5:] == ["BUILDING", "FAILED", "CONFIRMED", "BUILDING", "LIVE"]
    assert click(wf, cx, 2, "retry", "failed") == (200, "already handled")


def test_discard_failed_build_deletes_sandbox(env):
    wf, cx, _ = env
    fail_build(wf, cx)
    click(wf, cx, 2, "discard", "failed")
    assert state(wf) == "DISCARDED" and wf.builder.deleted == ["sbx-1"] and cx.mails == []


def test_retries_are_capped(env):
    wf, cx, _ = env
    fail_build(wf, cx, times=5)
    click(wf, cx, 2, "retry", "failed")
    click(wf, cx, 3, "retry", "failed")
    assert state(wf) == "FAILED" and len(wf.builder.calls) == 3
    last = cx.cards[-1]["card"]
    assert "attempt 3 of 3" in json.dumps(last) and [a["title"] for a in last["actions"]] == ["Discard"]
    assert click(wf, cx, 4, "retry", "failed") == (200, "accepted")      # forged retry on the Discard-only card
    assert state(wf) == "FAILED" and len(wf.builder.calls) == 3           # …is refused by code, not by the UI
    assert any("retry limit" in r for r in cx.replies)


def test_non_approver_cannot_retry(env):
    wf, cx, _ = env
    fail_build(wf, cx)
    assert click(wf, cx, 2, "retry", "failed", oid="intruder") == (200, "not an approver")
    assert state(wf) == "FAILED" and len(wf.builder.calls) == 1
    assert "Build failed" in json.dumps(cx.cards[-1]["card"])              # fresh card re-posted


def test_sweep_deletes_failed_builder_after_a_day(env):
    wf, cx, _ = env
    fail_build(wf, cx)
    now = [wf.clock()]
    wf.clock = lambda: now[0]
    assert "failed_builders_deleted" not in wf.sweep()
    now[0] += 24 * 3600 + 1
    assert wf.sweep()["failed_builders_deleted"] == ["DEMO-0001"]
    assert wf.builder.deleted == ["sbx-1"] and state(wf) == "FAILED"
    assert "failed_builders_deleted" not in wf.sweep()                     # idempotent


def test_operator_expire_takes_live_demo_down_once(env):
    wf, cx, _ = env
    go_live(wf, cx)
    assert wf.expire("DEMO-0001", "expired by operator", "🧹 Taken down") is True
    assert state(wf) == "EXPIRED" and wf.builder.deleted == ["sbx-1"]
    assert wf.expire("DEMO-0001", "again", "x") is False                    # idempotent, not LIVE any more
