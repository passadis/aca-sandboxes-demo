"""Connector Namespace calls via connection runtime URLs.

No credentials here: the sandbox was created with --connection-id for each connection, so the
platform proxy injects `Authorization: Bearer` from the sandbox group's managed identity.
Operation paths come from the connector Swagger (see spikes S0a, S2, S8 in docs/FINDINGS.md).
"""
from __future__ import annotations

import json
import logging
import os
import time
from typing import Any, Optional
from urllib.parse import quote

import requests

# The sandbox egress proxy re-signs TLS with its own CA (also in the system trust store).
os.environ.setdefault("REQUESTS_CA_BUNDLE", "/etc/ssl/certs/ca-certificates.crt")

log = logging.getLogger("concierge.connectors")
FLOW_BOT = "Flow%20bot"


class ConnectorError(RuntimeError):
    pass


class Connectors:
    def __init__(self, forms_url: str, teams_url: str, o365_url: str, team_id: str, channel_id: str,
                 timeout: float = 120.0):
        self.forms_url = forms_url.rstrip("/")
        self.teams_url = teams_url.rstrip("/")
        self.o365_url = o365_url.rstrip("/")
        self.team_id = team_id
        self.channel_id = channel_id
        self.timeout = timeout
        self._questions: dict[str, dict[str, str]] = {}
        self._http = requests.Session()

    # ---- plumbing ----------------------------------------------------------
    def _call(self, method: str, url: str, body: Any = None, retries: int = 3) -> Any:
        for attempt in range(retries):
            try:
                r = self._http.request(method, url, json=body, timeout=self.timeout)
            except requests.RequestException as e:  # cold connector or proxy hiccup
                if attempt == retries - 1:
                    raise ConnectorError(f"{method} {url.split('?')[0]}: {e}") from e
                time.sleep(2 * (attempt + 1))
                continue
            if r.status_code in (429, 502, 503, 504) and attempt < retries - 1:
                time.sleep(int(r.headers.get("Retry-After", 2 * (attempt + 1))))
                continue
            if r.status_code >= 400:
                raise ConnectorError(f"{method} {url.split('?')[0]} -> HTTP {r.status_code}: {r.text[:300]}")
            return r.json() if r.content else None
        raise ConnectorError("unreachable")

    @property
    def _recipient(self) -> dict:
        return {"groupId": self.team_id, "channelId": self.channel_id}

    # ---- Microsoft Forms ---------------------------------------------------
    def form_questions(self, form_id: str) -> dict[str, str]:
        """question id -> title (from the dynamic response schema)."""
        if form_id not in self._questions:
            data = self._call("GET", f"{self.forms_url}/formapi/api/forms('{quote(form_id)}')/questions")
            props = (data or {}).get("Schema", {}).get("properties", {})
            self._questions[form_id] = {k: v.get("x-ms-summary", k) for k, v in props.items()}
        return self._questions[form_id]

    def form_response(self, form_id: str, response_id: int) -> dict[str, str]:
        """Answers keyed by question *title* (plus responder / submitDate)."""
        raw = self._call(
            "GET", f"{self.forms_url}/formapi/api/forms('{quote(form_id)}')/responses?response_id={int(response_id)}"
        ) or {}
        titles = self.form_questions(form_id)
        return {titles.get(k, k): v for k, v in raw.items()}

    # ---- Microsoft Teams (poster: Flow bot) ---------------------------------
    def post_card_and_wait(self, card: dict, notification_url: str, update_message: str) -> str:
        """Post an adaptive card; Teams POSTs the click to notification_url. Returns message id."""
        body = {
            "notificationUrl": notification_url,
            "body": {"recipient": self._recipient, "messageBody": json.dumps(card),
                     "updateMessage": update_message},
        }
        res = self._call(
            "POST", f"{self.teams_url}/v1.0/teams/conversation/gatherinput/poster/{FLOW_BOT}/location/Channel/$subscriptions",
            body)
        return str((res or {}).get("id", ""))

    def reply(self, parent_message_id: str, html: str) -> None:
        body = {"recipient": self._recipient, "parentMessageId": parent_message_id, "messageBody": html}
        self._call("POST", f"{self.teams_url}/v1.0/teams/conversation/replyWithMessage/poster/{FLOW_BOT}/location/Channel", body)

    def post_message(self, html: str) -> str:
        body = {"recipient": self._recipient, "messageBody": html}
        res = self._call("POST", f"{self.teams_url}/beta/teams/conversation/message/poster/{FLOW_BOT}/location/Channel", body)
        return str((res or {}).get("id", ""))

    # ---- Office 365 Outlook (Phase 4) ----------------------------------------
    def send_mail(self, to: str, subject: str, html: str) -> None:
        self._call("POST", f"{self.o365_url}/v2/Mail", {"To": to, "Subject": subject, "Body": html})
