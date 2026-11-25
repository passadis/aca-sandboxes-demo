"""Prospect email (sent through the Office 365 Outlook connection, never from a builder sandbox)."""
from __future__ import annotations

import datetime as dt
import html
import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def valid_email(addr: str) -> bool:
    return bool(addr) and len(addr) <= 254 and bool(EMAIL_RE.match(addr.strip()))


def mask(addr: str) -> str:
    """j***@example.com: enough for the team to recognise, without spreading PII in Teams."""
    local, _, domain = addr.partition("@")
    return f"{local[:1]}***@{domain}"


def prospect_email(demo_id: str, name: str, company: str, url: str, spec: dict, expires: dt.date) -> tuple[str, str]:
    e = html.escape
    feats = {"nl-booking": "Book in plain language: just say what you need",
             "chat-widget": "Booking assistant behind a 'Book now' button and a chat bubble",
             "availability-calendar": "Live availability search",
             "multilingual": "Replies in the guest's language",
             "voice-input": "Speak instead of typing (microphone button)",
             "dark-mode": "Dark theme"}
    bullets = "".join(f"<li>{e(feats.get(f, f))}</li>" for f in spec.get("features", []))
    langs = ", ".join(spec.get("languages", []))
    subject = f"Your Aurelia Hotel Services demo is ready ({demo_id})"
    body = f"""
<div style="font-family:Segoe UI,Arial,sans-serif;max-width:620px;color:#1d2327">
  <h2 style="color:#1f4e5f;margin-bottom:4px">Your booking demo is ready</h2>
  <p>Hello {e(name or 'there')},</p>
  <p>Thank you for your interest. We've built a demo booking website for <b>{e(company or 'your team')}</b>.
     It has {spec.get('rooms')} rooms and an AI booking assistant ({e(langs)}).</p>
  <p style="margin:26px 0">
    <a href="{e(url)}" style="background:#1f4e5f;color:#fff;padding:12px 22px;border-radius:999px;text-decoration:none;font-weight:600">
      Open your demo</a>
  </p>
  <p><b>Things to try:</b></p>
  <ul>{bullets}</ul>
  <p>For example: <i>“A sea-view room for two, next Friday to Sunday, under 200 euros a night.”</i></p>
  <p style="color:#5b6770;font-size:13px">The demo is available until <b>{expires.strftime('%d %B %Y')}</b>. It may take a
     second to wake up on your first visit. Data is in-memory and no payments are taken.</p>
  <hr style="border:none;border-top:1px solid #e3e3e3">
  <p style="color:#5b6770;font-size:12px">Aurelia Hotel Services is a fictional company used for demonstrations.
     Reference {e(demo_id)}. Built and hosted in Azure Container Apps Sandboxes.</p>
</div>"""
    return subject, body
