"""S10 probe: call a Connector Namespace MCP server from inside a sandbox, with NO key or token in the code.

Plain stdlib MCP client (streamable HTTP, JSON-RPC 2.0). The sandbox egress proxy is expected to add the
managed-identity auth for the MCP runtime URL because the MCP config is a gateway connection of the sandbox.
Usage: python3 mcp_probe.py <mcpRuntimeUrl> <site-url> <list-name>
"""
import json
import sys
import urllib.error
import urllib.request

URL, SITE, LIST = sys.argv[1:4]
session = None


def rpc(method, params=None, notify=False, _id=[0]):
    global session
    _id[0] += 1
    body = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if not notify:
        body["id"] = _id[0]
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "MCP-Protocol-Version": "2025-06-18"}
    if session:
        headers["Mcp-Session-Id"] = session
    req = urllib.request.Request(URL, json.dumps(body).encode(), headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            session = r.headers.get("Mcp-Session-Id") or session
            raw = r.read().decode("utf-8", "replace")
            ctype = r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code} on {method}: {e.read().decode('utf-8', 'replace')[:500]}")
        sys.exit(1)
    if notify or not raw.strip():
        return None
    if "event-stream" in ctype:  # take the last data: line
        raw = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")][-1]
    msg = json.loads(raw)
    if "error" in msg:
        print(f"RPC error on {method}: {msg['error']}")
        sys.exit(1)
    return msg["result"]


init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                          "clientInfo": {"name": "s10-probe", "version": "0"}})
print("server:", init.get("serverInfo"), "protocol:", init.get("protocolVersion"), "session:", bool(session))
rpc("notifications/initialized", notify=True)
tools = rpc("tools/list")["tools"]
for t in tools:
    print("tool:", t["name"], "| inputs:", list(t.get("inputSchema", {}).get("properties", {})))
name = next(t["name"] for t in tools if "item" in t["name"].lower())
res = rpc("tools/call", {"name": name, "arguments": {"dataset": SITE, "table": LIST, "top": 20}})
print("isError:", res.get("isError"))
for c in res.get("content", []):
    print(c.get("type"), (c.get("text") or "")[:1500])
