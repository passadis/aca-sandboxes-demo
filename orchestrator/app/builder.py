"""Builds one demo in its own locked-down builder sandbox (ADR-0004 variant c, ADR-0005).

Builder sandbox:
  - restored from the pack's warm snapshot (venv + template preinstalled, ~2 s to Running)
  - identitySettings lifecycle=None   → no token can be minted inside
  - egress Deny, plus one Transform rule that injects a managed-identity token for the Foundry host only
  - no connector connections         → it can't post to Teams or send mail
Claude Code customizes the template from the confirmed BuildSpec. Then the ORCHESTRATOR runs the smoke
test itself (it never trusts the agent's own claim) before exposing the site on an OnDemand public port.
"""
from __future__ import annotations

import json
import logging
import pathlib
import shlex
import time
from dataclasses import dataclass
from typing import Callable

import requests

from .sandboxes import SandboxAPI

# Pack test files shipped with the orchestrator (deploy-orchestrator.sh): written over the builder's copies before
# the independent smoke test, so the coding agent can't weaken the check that grades its own work.
PACKS_DIR = pathlib.Path(__file__).resolve().parents[1] / "packs"
TRUSTED_TEST_FILES = ("smoke.sh", "jscheck.mjs")

log = logging.getLogger("concierge.builder")

BUILD_PROMPT = ("Read /app/CLAUDE.md and /work/spec.json, then customize /app/site to match the spec exactly as "
                "CLAUDE.md describes. Run bash /app/smoke.sh until it prints SMOKE OK. "
                "End with a 3-5 line summary of what you changed.")


@dataclass
class BuildResult:
    sandbox_id: str
    url: str
    summary: str
    seconds_agent: int
    seconds_total: int
    cost_usd: float


class BuildFailed(RuntimeError):
    def __init__(self, msg: str, sandbox_id: str = ""):
        super().__init__(msg)
        self.sandbox_id = sandbox_id


class Builder:
    def __init__(self, api: SandboxAPI, foundry_resource: str, model: str, keep_days: int = 7,
                 agent_timeout_s: int = 1200, dining: dict | None = None):
        self.api, self.foundry, self.model = api, foundry_resource, model
        self.dining = dining or {}  # {mcp_id, mcp_url, site, list, columns}: IDs only (spike S10)
        self.keep_days, self.agent_timeout_s = keep_days, agent_timeout_s
        self.fault_next = ""  # operator-armed, one-shot: "broken-js" corrupts the agent's output before the smoke test

    def _wants_dining(self, spec: dict) -> bool:
        return "dining-tips" in spec.get("features", []) and bool(self.dining.get("mcp_id"))

    def _sandbox_body(self, demo_id: str, snapshot_id: str, spec: dict | None = None) -> dict:
        host = f"{self.foundry}.services.ai.azure.com"
        body = {
            "sourcesRef": {"snapshot": {"id": snapshot_id}},
            "labels": {"role": "builder", "demo": demo_id, "project": "demo-concierge"},
            "identitySettings": [{"identity": "system", "lifecycle": "none"}],
            "egressPolicy": {"defaultAction": "Deny", "trafficInspection": "Full", "rules": [{
                "name": "foundry-mi-token", "match": {"host": host, "scheme": "https"},
                "action": {"type": "Transform", "headers": [{"operation": "Set", "name": "Authorization", "valueRef": {
                    "managedIdentityRef": {"type": "SystemAssigned", "resource": "https://ai.azure.com",
                                           "format": "Bearer {value}"}}}]}}]},
            "lifecycle": {"autoSuspendPolicy": {"enabled": True, "interval": 600, "mode": "Memory"},
                          "autoDeletePolicy": {"enabled": True, "deleteIntervalInSeconds": self.keep_days * 86400}},
        }
        if spec and self._wants_dining(spec):  # least privilege: only demos that asked for dining get the MCP link
            body["gatewayConnections"] = [{"resourceId": self.dining["mcp_id"]}]
        return body

    def delete_sandbox(self, sandbox_id: str) -> None:
        self.api.delete(sandbox_id)

    def _write_trusted_tests(self, sid: str, pack: dict) -> None:
        for name in TRUSTED_TEST_FILES:
            src = PACKS_DIR / pack["id"] / name
            if src.exists():
                self.api.write_file(sid, f"/app/{name}", src.read_bytes())

    def _env_file(self, spec: dict | None = None) -> str:  # not secrets: env can't be set on snapshot restores
        m = self.model
        dining = []
        if spec and self._wants_dining(spec):
            d = self.dining
            dining = [f"DINING_MCP_URL={d['mcp_url']}", f"DINING_SITE={d['site']}", f"DINING_LIST={d['list']}",
                      f"DINING_COLUMNS={d.get('columns', 'name=Title')}"]
        return "\n".join(dining + [
            "CLAUDE_CODE_USE_FOUNDRY=1", f"ANTHROPIC_FOUNDRY_RESOURCE={self.foundry}",
            "ANTHROPIC_FOUNDRY_AUTH_TOKEN=injected-by-egress-proxy", f"ANTHROPIC_MODEL={m}",
            f"ANTHROPIC_DEFAULT_OPUS_MODEL={m}", f"ANTHROPIC_DEFAULT_SONNET_MODEL={m}",
            f"ANTHROPIC_DEFAULT_HAIKU_MODEL={m}", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1",
            "IS_SANDBOX=1", f"ASSISTANT_MODEL={m}", ""])

    def build(self, demo_id: str, spec: dict, pack: dict, say: Callable[[str], None]) -> BuildResult:
        t0 = time.time()
        snap = (pack.get("snapshot") or {}).get("id")
        if not snap:
            raise BuildFailed(f"pack {pack['id']} has no baked snapshot")
        sid = self.api.create(self._sandbox_body(demo_id, snap, spec))
        try:
            self.api.wait_running(sid)
            boot = time.time() - t0
            say(f"🏗️ Builder sandbox ready in {boot:.1f}s from warm snapshot <code>{pack['snapshot']['name']}</code>. "
                "No credentials inside; outbound traffic denied except to the model endpoint.")
            self.api.write_file(sid, "/app/builder.env", self._env_file(spec))
            self.api.write_file(sid, "/work/spec.json", json.dumps({"demo_id": demo_id, **spec}, indent=1))
            self._write_trusted_tests(sid, pack)  # the agent works against the current tests, not the snapshot's
            inner = (f"date +%s > /work/build.start; claude -p {shlex.quote(BUILD_PROMPT)} --permission-mode "
                     "bypassPermissions --output-format json > /work/build.json 2> /work/build.err; "
                     "echo $? > /work/build.exit; date +%s > /work/build.end")
            self.api.exec(sid, "mkdir -p /work && cd /app && set -a && . /app/builder.env && set +a && "
                               f"(nohup sh -c {shlex.quote(inner)} >/dev/null 2>&1 &) ; echo started")
            say("🤖 Claude Code is customizing the pack from the confirmed spec…")
            ta = time.time()
            while True:
                r = self.api.exec(sid, "cat /work/build.exit 2>/dev/null || echo running")
                if r["stdout"].strip() != "running":
                    break
                if time.time() - ta > self.agent_timeout_s:
                    raise BuildFailed(f"coding agent timed out after {self.agent_timeout_s}s", sid)
                time.sleep(15)
            out = self.api.exec(sid, "cat /work/build.json")["stdout"]
            try:
                res = json.loads(out)
            except json.JSONDecodeError:
                err = self.api.exec(sid, "tail -c 400 /work/build.err")["stdout"]
                raise BuildFailed(f"coding agent produced no result: {err}", sid)
            if res.get("is_error"):
                raise BuildFailed(f"coding agent reported an error: {str(res.get('result'))[:300]}", sid)
            agent_s = int(time.time() - ta)

            fault, self.fault_next = self.fault_next, ""
            if fault == "broken-js":  # failure-path demo: simulate an agent that shipped a broken page
                self.api.exec(sid, "echo 'function broken( {' >> /app/site/static/app.js")
                say("🧨 Fault injection (operator-armed): the page's JavaScript was corrupted after the agent finished.")

            # Independent verification: the orchestrator runs ITS OWN copy of the smoke test, not the agent's.
            self._write_trusted_tests(sid, pack)
            smoke = self.api.exec(sid, "bash /app/smoke.sh 2>&1 | tail -5", timeout=300)
            if "SMOKE OK" not in smoke["stdout"]:
                raise BuildFailed(f"smoke test failed: {smoke['stdout'][-300:]}", sid)
            say("🧪 Smoke test passed: page loads, rooms match the spec, and a natural-language booking round trip works.")

            url = self.api.add_port(sid, 8080, anonymous=True, on_demand=True)
            for _ in range(10):
                try:
                    if requests.get(url, timeout=30).status_code == 200:
                        break
                except requests.RequestException:
                    pass
                time.sleep(3)
            else:
                raise BuildFailed(f"public URL not answering: {url}", sid)
            return BuildResult(sid, url, str(res.get("result", ""))[-900:], agent_s, int(time.time() - t0),
                               float(res.get("total_cost_usd") or 0))
        except BuildFailed:
            raise
        except Exception as e:
            raise BuildFailed(f"{type(e).__name__}: {e}", sid) from e
