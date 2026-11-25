"""Builder sandbox wiring: least privilege for the dining-tips MCP link (spike S10)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.builder import Builder  # noqa: E402

DINING = {"mcp_id": "/subscriptions/s/.../mcpserverconfigs/sp-restaurants",
          "mcp_url": "https://app-21.example/mcp", "site": "https://t.sharepoint.com/sites/Hotel",
          "list": "Restaurants", "columns": "name=Title,rating=field_1"}


def b(dining=DINING):
    return Builder(api=None, foundry_resource="fdy", model="claude-opus-5-5", dining=dining)


def test_mcp_link_only_when_spec_asks_for_dining():
    with_dining = b()._sandbox_body("DEMO-0009", "snap", {"features": ["nl-booking", "dining-tips"]})
    without = b()._sandbox_body("DEMO-0009", "snap", {"features": ["nl-booking"]})
    assert with_dining["gatewayConnections"] == [{"resourceId": DINING["mcp_id"]}]
    assert "gatewayConnections" not in without
    assert with_dining["egressPolicy"]["defaultAction"] == "Deny"                 # still locked down
    assert with_dining["identitySettings"] == [{"identity": "system", "lifecycle": "none"}]


def test_no_mcp_link_when_not_configured():
    body = b(dining=None)._sandbox_body("DEMO-0009", "snap", {"features": ["dining-tips"]})
    assert "gatewayConnections" not in body


def test_env_file_carries_ids_only_for_dining_demos():
    env = b()._env_file({"features": ["dining-tips"]})
    assert "DINING_SITE=https://t.sharepoint.com/sites/Hotel" in env and "DINING_LIST=Restaurants" in env
    assert "DINING_" not in b()._env_file({"features": ["nl-booking"]})
    assert "ANTHROPIC_FOUNDRY_AUTH_TOKEN=injected-by-egress-proxy" in env       # placeholder, not a secret
