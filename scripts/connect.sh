#!/usr/bin/env bash
# OAuth consent + attach every connection in the namespace to the sandbox group. Idempotent.
#   ./scripts/connect.sh          # print consent links for unconnected connections, attach the connected ones
#   WAIT=1 ./scripts/connect.sh   # also wait (up to 20 min) until you've consented to all of them
# Consent is a human step by design: each link signs you in and grants the connection access to your account.
set -euo pipefail
. "$(dirname "$0")/winbash.sh"   # Git Bash on Windows: path conversion off, pip-installed az works
cd "$(dirname "$0")/.."
[ -f config/demo.env ] && [ -z "${RG:-}" ] && { set -a; . config/demo.env; set +a; }
SUB="${SUB:-$(az account show --query id -o tsv | tr -d '\r')}"
RG="${RG:-rg-demo-concierge}"; SG="${SG:-sg-demo-concierge}"; NS="${NS:-cn-demo-concierge}"
ACA="${ACA:-aca}"; command -v "$ACA" >/dev/null 2>&1 || { ACA="$HOME/.aca/bin/aca"; [ -x "$ACA" ] || ACA="$ACA.exe"; }
# Pin aca to THIS environment (otherwise it uses the region/RG it was last configured with).
[ -n "${RG:-}" ] && export ACA_RESOURCE_GROUP="$RG"; R="${REGION:-${LOC:-}}"; [ -n "$R" ] && export ACA_REGION="$R"
API_CN=2026-05-01-preview
OPERATOR_OID="$(az ad signed-in-user show --query id -o tsv | tr -d '\r')"
TENANT="$(az account show --query tenantId -o tsv | tr -d '\r')"
CB="https://management.azure.com/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.Web/connectorGateways/$NS/connections"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
winpath() { command -v cygpath >/dev/null 2>&1 && cygpath -w "$1" || echo "$1"; }
printf '{"parameters":[{"objectId":"%s","tenantId":"%s","redirectUrl":"https://microsoft.com","parameterName":"token"}]}' "$OPERATOR_OID" "$TENANT" > "$TMP/consent.json"

status() { az rest --method GET --url "$CB/$1?api-version=$API_CN" --query "properties.overallStatus" -o tsv | tr -d '\r'; }
# Only the project's own connections (dc-*). A connection under an MCP server (e.g. SharePoint) is linked as the
# MCP config instead, so sandboxes get the pinned tool, never the raw connection (least privilege, ADR-0008).
# Note: `aca sandboxgroup connector remove` on such a raw connection also deletes the access policy the MCP link
# relies on; re-link the MCP config afterwards (remove + add).
NAMES="$(az rest --method GET --url "$CB?api-version=$API_CN" --query "value[?starts_with(name,'dc-')].name" -o tsv | tr -d '\r')"
what() {  # what each consent grants (bash 3.2 friendly: macOS)
  case "$1" in
    microsoftforms) echo "read your form responses" ;;
    teams) echo "post cards and replies in your channel as the Workflows bot" ;;
    office365) echo "send the demo link email from your mailbox" ;;
    sharepointonline) echo "read the Restaurants list" ;;
    *) echo "access" ;;
  esac
}

pending=""
for c in $NAMES; do
  [ "$(status "$c")" = "Connected" ] && continue
  api="$(az rest --method GET --url "$CB/$c?api-version=$API_CN" --query "properties.connectorName" -o tsv | tr -d '\r')"
  link="$(az rest --method POST --headers Content-Type=application/json --url "$CB/$c/listConsentLinks?api-version=$API_CN" \
          --body "@$(winpath "$TMP/consent.json")" --query "value[0].link" -o tsv | tr -d '\r')"
  echo "  ✋ $c ($api: $(what "$api")). Open, sign in, accept:"
  echo "     $link"
  pending="$pending $c"
done

if [ -n "$pending" ] && [ "${WAIT:-}" = "1" ]; then
  echo "  … waiting for consent (checks every 10 s, up to 20 min; the browser lands on microsoft.com when done)"
  for _ in $(seq 1 120); do
    left=""; for c in $pending; do [ "$(status "$c")" = "Connected" ] || left="$left $c"; done
    [ -z "$left" ] && break
    sleep 10
  done
  [ -z "$left" ] || { echo "  ✗ still not connected:$left (re-run when done)"; exit 1; }
elif [ -n "$pending" ]; then
  echo "  Re-run after consenting to attach them."
fi

ATTACHED="$("$ACA" sandboxgroup connector list --group "$SG" -o json 2>/dev/null || echo '[]')"
for c in $NAMES; do
  [ "$(status "$c")" = "Connected" ] || continue
  if echo "$ATTACHED" | grep -qi "connections/$c\""; then
    echo "  ✓ $c connected, attached"
  else
    "$ACA" sandboxgroup connector add --group "$SG" --authorization system \
      --connection-id "/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.Web/connectorGateways/$NS/connections/$c" >/dev/null \
      && echo "  ✓ $c connected, attached now"
  fi
done
