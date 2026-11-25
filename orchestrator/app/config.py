"""Runtime configuration. Written to /app/config.json by scripts/deploy-orchestrator.sh.

Holds IDs and URLs only, never credentials: connector auth is injected by the sandbox proxy
(gatewayConnections) and Foundry auth comes from the sandbox group's managed identity.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Config:
    sandbox_id: str
    region: str
    team_id: str
    channel_id: str
    form_id: str
    approvers: tuple[str, ...]          # Entra object IDs allowed to approve
    forms_url: str                      # connection runtime URLs (no secrets)
    teams_url: str
    o365_url: str
    foundry_resource: str
    subscription: str = ""
    resource_group: str = "rg-demo-concierge"
    sandbox_group: str = "sg-demo-concierge"
    builder_keep_days: int = 7
    model: str = "claude-opus-5-5"
    db_path: str = "/data/concierge.db"
    packs_path: str = "/app/packs/index.json"
    gateway_name: str = "cn-demo-concierge"
    extra: dict = field(default_factory=dict)

    @property
    def cards_base(self) -> str:
        return f"https://{self.sandbox_id}--8081.{self.region}.adcproxy.io"

    @property
    def events_base(self) -> str:
        return f"https://{self.sandbox_id}--8443.{self.region}.adcproxy.io"


def load(path: str | None = None) -> Config:
    path = path or os.environ.get("CONCIERGE_CONFIG", "/app/config.json")
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    raw["approvers"] = tuple(a.lower() for a in raw.get("approvers", []))
    known = {k: raw.pop(k) for k in list(raw) if k in Config.__dataclass_fields__}
    return Config(**known, extra=raw)
