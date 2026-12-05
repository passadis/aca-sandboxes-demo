#!/usr/bin/env bash
# Idempotent foundation bring-up WITHOUT azd (azd users: `azd up`). Safe to re-run.
#   CLAUDE_ORG_NAME="<legal org>" CLAUDE_COUNTRY=GR ./scripts/up.sh
# Without CLAUDE_ORG_NAME/CLAUDE_COUNTRY the Claude deployment is skipped (Marketplace attestation needed).
set -euo pipefail
type -P python >/dev/null 2>&1 || python() { python3 "$@"; }   # macOS and many Linux distros only have python3
export MSYS_NO_PATHCONV=1   # Git Bash on Windows would rewrite "/subscriptions/..." args into "C:/Program Files/Git/..."
cd "$(dirname "$0")/.."

SUB="${SUB:-$(az account show --query id -o tsv | tr -d '\r')}"
RG="${RG:-rg-demo-concierge}"
LOC="${LOC:-germanywestcentral}"
SG="${SG:-sg-demo-concierge}"
NS="${NS:-cn-demo-concierge}"
ACA="${ACA:-aca}"
command -v "$ACA" >/dev/null 2>&1 || { ACA="$HOME/.aca/bin/aca"; [ -x "$ACA" ] || ACA="$ACA.exe"; }
# Pin aca to THIS environment (otherwise it uses the region/RG it was last configured with).
[ -n "${RG:-}" ] && export ACA_RESOURCE_GROUP="$RG"; R="${REGION:-${LOC:-}}"; [ -n "$R" ] && export ACA_REGION="$R"
API_CN=2026-05-01-preview
API_SG=2026-02-01-preview
OPERATOR_OID="$(az ad signed-in-user show --query id -o tsv | tr -d '\r')"
TENANT="$(az account show --query tenantId -o tsv | tr -d '\r')"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
winpath() { command -v cygpath >/dev/null && cygpath -w "$1" || echo "$1"; }

echo "▶ subscription $SUB  rg $RG  region $LOC  operator $OPERATOR_OID"

echo "▶ resource group"
az group create -n "$RG" -l "$LOC" --tags project=demo-concierge -o none

echo "▶ sandbox group (direct PUT: ARM template preflight rejects this type, see FINDINGS)"
printf '{"location":"%s","tags":{"project":"demo-concierge"},"identity":{"type":"SystemAssigned"}}' "$LOC" > "$TMP/sg.json"
az rest --method PUT --headers "Content-Type=application/json" \
  --url "https://management.azure.com/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.App/sandboxGroups/$SG?api-version=$API_SG" \
  --body "@$(winpath "$TMP/sg.json")" -o none

echo "▶ Bicep: namespace, connections, ACLs, roles, Foundry (+ Claude if attested)"
az deployment group create -g "$RG" -n "foundation" -f infra/resources.bicep \
  -p operatorPrincipalId="$OPERATOR_OID" \
     claudeOrganizationName="${CLAUDE_ORG_NAME:-}" claudeCountryCode="${CLAUDE_COUNTRY:-}" \
     claudeIndustry="${CLAUDE_INDUSTRY:-technology}" \
  --query "properties.outputs" -o json > "$TMP/outputs.json"
cat "$TMP/outputs.json" | python -c "import json,sys; print('\n'.join(f'  {k} = {v[\"value\"]}' for k,v in json.load(sys.stdin).items()))"

echo "▶ aca defaults"
"$ACA" config set -s "$SUB" -g "$RG" --sandbox-group "$SG" --region "$LOC" >/dev/null

echo "▶ connections: consent + attach to sandbox group"
RG="$RG" SG="$SG" NS="$NS" SUB="$SUB" ./scripts/connect.sh

echo "▶ aca doctor"; "$ACA" doctor | tail -2
