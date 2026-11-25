"""Minimal ACA Sandboxes data-plane client, authenticated with the orchestrator sandbox group's managed
identity (role: Container Apps SandboxGroup Data Owner on its own group, spike S4).

REST rather than the SDK/CLI because builders need fields only the data plane accepts:
identitySettings (lifecycle none), snapshot sources and OnDemand ports (spikes S5, S7b, S9).
"""
from __future__ import annotations

import logging
import time
from typing import Any, Optional

import requests

log = logging.getLogger("concierge.sandboxes")
API = "2026-02-01-preview"


class SandboxError(RuntimeError):
    pass


class SandboxAPI:
    def __init__(self, subscription: str, resource_group: str, group: str, region: str, credential=None):
        if credential is None:
            from azure.identity import ManagedIdentityCredential
            credential = ManagedIdentityCredential()
        self._cred = credential
        self._tok: Optional[Any] = None
        self.base = (f"https://management.{region}.azuredevcompute.io/subscriptions/{subscription}"
                     f"/resourceGroups/{resource_group}/sandboxGroups/{group}")
        self.region = region
        self._http = requests.Session()

    def _token(self) -> str:
        if self._tok is None or self._tok.expires_on - time.time() < 300:
            self._tok = self._cred.get_token("https://dynamicsessions.io/.default")
        return self._tok.token

    def _req(self, method: str, path: str, *, json: Any = None, data: bytes | None = None,
             params: dict | None = None, timeout: float = 120) -> Any:
        headers = {"Authorization": f"Bearer {self._token()}"}
        if data is not None:
            headers["Content-Type"] = "application/octet-stream"
        r = self._http.request(method, f"{self.base}{path}", params={"api-version": API, **(params or {})},
                               json=json, data=data, headers=headers, timeout=timeout)
        if r.status_code >= 400:
            raise SandboxError(f"{method} {path} -> HTTP {r.status_code}: {r.text[:300]}")
        return r.json() if r.content and "json" in r.headers.get("Content-Type", "") else None

    # ---- lifecycle -------------------------------------------------------------------------------
    def create(self, body: dict) -> str:
        res = self._req("PUT", "/sandboxes", json=body)
        return res.get("id") or res["data"]["id"]

    def get(self, sandbox_id: str) -> dict:
        return self._req("GET", f"/sandboxes/{sandbox_id}")

    def wait_running(self, sandbox_id: str, timeout: float = 180) -> None:
        end = time.time() + timeout
        while time.time() < end:
            state = (self.get(sandbox_id) or {}).get("state")
            if state == "Running":
                return
            if state in ("Failed", "Deleting"):
                raise SandboxError(f"sandbox {sandbox_id} is {state}")
            time.sleep(2)
        raise SandboxError(f"sandbox {sandbox_id} not Running after {timeout}s")

    def delete(self, sandbox_id: str) -> None:
        self._req("DELETE", f"/sandboxes/{sandbox_id}")

    # ---- work ------------------------------------------------------------------------------------
    def exec(self, sandbox_id: str, command: str, timeout: float = 300) -> dict:
        res = self._req("POST", f"/sandboxes/{sandbox_id}/executeShellCommand",
                        json={"command": command}, timeout=timeout) or {}
        return {"exit_code": res.get("exitCode", 0), "stdout": res.get("stdout", ""), "stderr": res.get("stderr", "")}

    def write_file(self, sandbox_id: str, path: str, content: str | bytes) -> None:
        data = content.encode() if isinstance(content, str) else content
        self._req("PUT", f"/sandboxes/{sandbox_id}/files", data=data, params={"path": path, "createDirs": "true"})

    def add_port(self, sandbox_id: str, port: int, *, anonymous: bool = True, on_demand: bool = True) -> str:
        body: dict = {"port": port, "auth": {"anonymous": anonymous}}
        if on_demand:
            body["activationMode"] = "OnDemand"
        res = self._req("POST", f"/sandboxes/{sandbox_id}/ports/add", json=body) or {}
        for p in res.get("ports", []):
            if p.get("port") == port:
                return p["url"]
        raise SandboxError(f"port {port} not in response")
