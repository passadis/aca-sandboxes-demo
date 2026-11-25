"""Two HTTP surfaces in one process (ADR-0001, ADR-0002):

  :8443  events  — sandbox port with Entra auth admitting ONLY the connector namespace MI (+ operator).
                   The sandbox proxy validates the token and strips it before it reaches us.
  :8081  cards   — anonymous sandbox port; every route needs a single-use capability token.

Both ports use activationMode=OnDemand, so a request wakes the suspended sandbox.
Run:  cd /app && python3 -m app.server
"""
from __future__ import annotations

import asyncio
import json
import logging
import os

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import config as config_mod
from .builder import Builder
from .connectors import Connectors
from .llm import Agent
from .sandboxes import SandboxAPI
from .store import Store
from .workflow import Workflow

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("concierge")

cfg = config_mod.load()
with open(cfg.packs_path, encoding="utf-8") as f:
    CATALOG = json.load(f)
if not cfg.extra.get("dining"):  # optional feature with no SharePoint MCP source: never offer it to the agent
    CATALOG["features"].pop("dining-tips", None)
    for _p in CATALOG["packs"]:
        _p["features"] = [x for x in _p["features"] if x != "dining-tips"]
store = Store(cfg.db_path)
cx = Connectors(cfg.forms_url, cfg.teams_url, cfg.o365_url, cfg.team_id, cfg.channel_id)
builder = Builder(SandboxAPI(cfg.subscription, cfg.resource_group, cfg.sandbox_group, cfg.region),
                  cfg.foundry_resource, cfg.model, keep_days=cfg.builder_keep_days,
                  dining=cfg.extra.get("dining"))
wf = Workflow(store, cx, Agent(cfg.foundry_resource, cfg.model), CATALOG, cfg.approvers, cfg.cards_base,
              builder=builder, keep_days=cfg.builder_keep_days,
              remind_after_h=float(cfg.extra.get("remind_after_hours", 4)))

# ---------------------------------------------------------------- events (Entra-gated)
events = FastAPI(title="concierge-events", docs_url=None, redoc_url=None, openapi_url=None)


@events.get("/healthz")
def healthz():
    return {"ok": True, "demos": len(store.list())}


@events.post("/events/forms")
async def forms_event(request: Request):
    """Connector Namespace trigger `CreateFormWebhook` → {"body": {resourceData: {formId, responseId}, ...}}."""
    if request.headers.get("x-ms-gateway-resource-name", cfg.gateway_name) != cfg.gateway_name:
        return JSONResponse({"error": "unexpected gateway"}, status_code=403)
    payload = await request.json()
    rd = (payload.get("body") or payload).get("resourceData") or {}
    form_id, response_id = rd.get("formId"), rd.get("responseId")
    if form_id != cfg.form_id or response_id is None:
        log.warning("ignored forms event (form %s, response %s)", form_id, response_id)
        return {"ignored": True}
    demo_id, created = wf.on_form_response(form_id, int(response_id))
    return {"demo": demo_id, "created": created}


@events.post("/admin/replay-form/{response_id}")
def replay(response_id: int):
    """Operator tool (same Entra-gated port): process an existing form response. Idempotent."""
    demo_id, created = wf.on_form_response(cfg.form_id, response_id)
    return {"demo": demo_id, "created": created}


@events.post("/admin/build/{demo_id}")
def build(demo_id: str):
    """Operator tool: (re)start the build of a demo a human already CONFIRMED. Refuses any other state,
    so it can't bypass the approval gate."""
    d = store.get(demo_id)
    if d is None:
        return JSONResponse({"error": "unknown demo"}, status_code=404)
    if d.state != "CONFIRMED":
        return JSONResponse({"error": f"{demo_id} is {d.state}; only CONFIRMED demos can be built"}, status_code=409)
    wf._run_async(lambda: wf._build(demo_id))
    return {"demo": demo_id, "building": True}


@events.post("/admin/fault/next-build")
def arm_fault(kind: str = "broken-js"):
    """Operator tool for failure-path demos: the NEXT build gets its page JS corrupted after the coding agent
    finishes, so the orchestrator's own smoke test must catch it. One-shot; DELETE to disarm."""
    if kind != "broken-js" or builder is None:
        return JSONResponse({"error": "unsupported fault"}, status_code=400)
    builder.fault_next = kind
    return {"armed": kind}


@events.delete("/admin/fault/next-build")
def disarm_fault():
    if builder is not None:
        builder.fault_next = ""
    return {"armed": ""}


@events.post("/admin/expire/{demo_id}")
def expire(demo_id: str):
    """Operator tool: take a LIVE demo down now (delete its sandbox, mark EXPIRED, note it in Teams)."""
    ok = wf.expire(demo_id, "expired by operator", "🧹 Taken down by the operator: the demo sandbox was deleted "
                                                   "and the link no longer works.")
    if not ok:
        return JSONResponse({"error": f"{demo_id} is not LIVE"}, status_code=409)
    return {"demo": demo_id, "expired": True}


@events.post("/admin/sweep")
def sweep():
    """Operator/cron tool: expire old demos and send reminders now (also runs opportunistically on events)."""
    return wf.sweep()


@events.get("/admin/demos")
def demos():
    """State overview without customer PII."""
    return [{"demo": d.demo_id, "state": d.state, "response": d.response_id,
             "url": (d.data.get("build") or {}).get("url"),
             "pack": (d.data.get("interpretation") or {}).get("spec", {}).get("pack")
             or (d.data.get("summary") or {}).get("suggested_pack"),
             "history": [h["to_state"] for h in store.history(d.demo_id)]} for d in store.list()]


# ---------------------------------------------------------------- cards (anonymous + capability)
cards_app = FastAPI(title="concierge-cards", docs_url=None, redoc_url=None, openapi_url=None)


@cards_app.post("/cards/{token}")
async def card_callback(token: str, request: Request):
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"error": "bad json"}, status_code=400)
    status, msg = wf.on_card_response(token, payload)
    return JSONResponse({"result": msg}, status_code=status)


@cards_app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
def nothing_here(path: str):
    return JSONResponse({"error": "not found"}, status_code=404)


async def main() -> None:
    servers = [uvicorn.Server(uvicorn.Config(events, host="0.0.0.0", port=8443, log_level="warning")),
               uvicorn.Server(uvicorn.Config(cards_app, host="0.0.0.0", port=8081, log_level="warning"))]
    log.info("orchestrator up: events :8443, cards :8081, sandbox %s", cfg.sandbox_id)
    await asyncio.gather(*(s.serve() for s in servers))


if __name__ == "__main__":
    asyncio.run(main())
