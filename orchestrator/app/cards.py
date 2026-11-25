"""Adaptive Cards (v1.4) posted by the Flow bot. Buttons carry {decision, demo, kind}."""
from __future__ import annotations

FOOTER = "Fictional demo company: Aurelia Hotel Services · built and hosted in Azure Container Apps Sandboxes"


def _card(body: list, actions: list) -> dict:
    return {"type": "AdaptiveCard", "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "version": "1.4", "body": body, "actions": actions}


def _title(text: str, sub: str = "") -> list:
    items = [{"type": "TextBlock", "size": "Medium", "weight": "Bolder", "wrap": True, "text": text}]
    if sub:
        items.append({"type": "TextBlock", "isSubtle": True, "spacing": "None", "wrap": True, "text": sub})
    return items


def _bullets(label: str, items: list[str]) -> list:
    if not items:
        return []
    return [{"type": "TextBlock", "weight": "Bolder", "text": label, "spacing": "Medium"},
            {"type": "TextBlock", "wrap": True, "text": "\n".join(f"- {i}" for i in items)}]


def _submit(title: str, demo_id: str, kind: str, decision: str, style: str = "default") -> dict:
    return {"type": "Action.Submit", "title": title, "style": style,
            "data": {"decision": decision, "demo": demo_id, "kind": kind}}


def approval_card(demo_id: str, s: dict, revision: int = 0) -> dict:
    rev = f" (revision {revision})" if revision else ""
    body = _title(f"{demo_id} · New demo request{rev}", s.get("headline", "")) + [
        {"type": "FactSet", "facts": [
            {"title": "Prospect", "value": f"{s.get('customer_name', '?')} — {s.get('customer_company', '?')}"},
            {"title": "Suggested pack", "value": s.get("suggested_pack", "?")},
            {"title": "Rooms", "value": str(s.get("suggested_rooms", "?"))},
            {"title": "Features", "value": ", ".join(s.get("suggested_features", [])) or "—"},
        ]},
        {"type": "TextBlock", "wrap": True, "text": f"**Why:** {s.get('rationale', '')}"},
    ]
    body += _bullets("What they want", s.get("wants", []))
    body += _bullets("Open questions", s.get("open_questions", []))
    body += _bullets("⚠ Concerns", s.get("concerns", []))
    body += [
        {"type": "Input.Text", "id": "instructions", "isMultiline": True,
         "label": "Instructions for the agent (optional)",
         "placeholder": "e.g. 5 rooms, sea-view theme, booking assistant in English and Greek"},
        {"type": "TextBlock", "isSubtle": True, "size": "Small", "wrap": True, "text": FOOTER},
    ]
    return _card(body, [
        _submit("Approve", demo_id, "approval", "approve", "positive"),
        _submit("Request changes", demo_id, "approval", "changes"),
        _submit("Reject", demo_id, "approval", "reject", "destructive"),
    ])


def perk_line(p: dict) -> str:
    where = f"{p['room_keyword']} rooms" if p.get("room_keyword") else "all rooms"
    stay = f", {p['min_nights']}+ nights" if p.get("min_nights") else ""
    return f"{p.get('title', '?')} ({where}{stay})"


def confirm_card(demo_id: str, interp: dict) -> dict:
    spec = interp["spec"]
    body = _title(f"{demo_id} · Here's what I understood", interp.get("understanding", "")) + [
        {"type": "FactSet", "facts": [
            {"title": "Pack", "value": spec["pack"]},
            {"title": "Rooms", "value": str(spec["rooms"])},
            {"title": "Features", "value": ", ".join(spec["features"]) or "—"},
            {"title": "Languages", "value": ", ".join(spec["languages"])},
            {"title": "Prepared for", "value": spec["prepared_for"]},
            {"title": "Style", "value": spec["style_notes"]},
        ]},
    ]
    body += _bullets("Booking assistant rules", spec.get("house_rules", []))
    body += _bullets("Perks (added to qualifying bookings by the site, not the model)",
                     [perk_line(x) for x in spec.get("perks", [])])
    body += _bullets("Assumptions I made", interp.get("assumptions", []))
    body += [
        {"type": "Input.Text", "id": "instructions", "isMultiline": True, "label": "Adjustments (optional)",
         "placeholder": "Tell me what to change, then press Adjust"},
        {"type": "TextBlock", "isSubtle": True, "size": "Small", "wrap": True,
         "text": "Nothing is built until you press Confirm & build."},
    ]
    return _card(body, [
        _submit("Confirm & build", demo_id, "confirm", "confirm", "positive"),
        _submit("Adjust", demo_id, "confirm", "adjust"),
        _submit("Cancel", demo_id, "confirm", "cancel", "destructive"),
    ])


def failed_card(demo_id: str, error: str, attempt: int, max_attempts: int, sandbox_id: str = "") -> dict:
    body = _title(f"{demo_id} · Build failed (attempt {attempt} of {max_attempts})",
                  "Nothing was published and nothing was sent to the prospect.") + [
        {"type": "TextBlock", "wrap": True, "fontType": "Monospace", "size": "Small", "text": error[:400]},
    ]
    if sandbox_id:
        body.append({"type": "TextBlock", "wrap": True, "isSubtle": True, "size": "Small",
                     "text": f"The failed builder sandbox {sandbox_id} is kept for inspection until you decide "
                             "(deleted automatically after 24 h)."})
    actions = []
    if attempt < max_attempts:
        actions.append(_submit("Retry build", demo_id, "failed", "retry", "positive"))
        body.append({"type": "TextBlock", "isSubtle": True, "size": "Small", "wrap": True,
                     "text": "Retry rebuilds from the same confirmed spec in a fresh sandbox."})
    actions.append(_submit("Discard", demo_id, "failed", "discard", "destructive"))
    return _card(body, actions)


def clarify_card(demo_id: str, interp: dict) -> dict:
    body = _title(f"{demo_id} · One question before I build", interp.get("understanding", "")) + [
        {"type": "TextBlock", "wrap": True, "weight": "Bolder", "text": interp.get("clarifying_question", "")},
        {"type": "Input.Text", "id": "instructions", "isMultiline": True, "label": "Your answer"},
    ]
    return _card(body, [
        _submit("Answer", demo_id, "clarify", "answer", "positive"),
        _submit("Cancel", demo_id, "clarify", "cancel", "destructive"),
    ])
