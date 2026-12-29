#!/usr/bin/env bash
# Deploy (or redeploy) the orchestrator into its sandbox. Idempotent; safe to re-run.
#   ./scripts/deploy-orchestrator.sh
set -euo pipefail
type -P python >/dev/null 2>&1 || python() { python3 "$@"; }   # macOS and many Linux distros only have python3
. "$(dirname "$0")/winbash.sh"   # Git Bash on Windows: path conversion off, pip-installed az works
cd "$(dirname "$0")/.."
[ -f config/demo.env ] || { echo "config/demo.env missing: run azd up, or copy config/demo.env.example"; exit 1; }
[ -f config/demo.env ] && { set -a; . config/demo.env; set +a; }

SUB="$(az account show --query id -o tsv | tr -d '\r')"
TENANT="$(az account show --query tenantId -o tsv | tr -d '\r')"
RG="${RG:-rg-demo-concierge}"; SG="${SG:-sg-demo-concierge}"; NS="${NS:-cn-demo-concierge}"; REGION="${REGION:-germanywestcentral}"
ACA="${ACA:-aca}"; command -v "$ACA" >/dev/null 2>&1 || { ACA="$HOME/.aca/bin/aca"; [ -x "$ACA" ] || ACA="$ACA.exe"; }
# Pin aca to THIS environment (otherwise it uses the region/RG it was last configured with).
[ -n "${RG:-}" ] && export ACA_RESOURCE_GROUP="$RG"; R="${REGION:-${LOC:-}}"; [ -n "$R" ] && export ACA_REGION="$R"
API_CN=2026-05-01-preview; API_DP=2026-02-01-preview
OPERATOR_OID="$(az ad signed-in-user show --query id -o tsv | tr -d '\r')"
CN="https://management.azure.com/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.Web/connectorGateways/$NS"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
winpath() { command -v cygpath >/dev/null && cygpath -w "$1" || echo "$1"; }
rt_url() { az rest --method GET --url "$CN/connections/$1?api-version=$API_CN" --query properties.connectionRuntimeUrl -o tsv | tr -d '\r'; }
GW_OID="$(az rest --method GET --url "$CN?api-version=$API_CN" --query identity.principalId -o tsv | tr -d '\r')"
FOUNDRY="$(az cognitiveservices account list -g "$RG" --query "[0].name" -o tsv | tr -d '\r')"

echo "▶ orchestrator sandbox (label role=orchestrator)"
ID="$("$ACA" sandbox list --group "$SG" -l role=orchestrator -o json | python -c "import json,sys; l=json.load(sys.stdin); print(l[0]['id'] if l else '')")"
if [ -z "$ID" ]; then
  P="/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.Web/connectorGateways/$NS/connections"
  "$ACA" sandbox create --group "$SG" --disk python-3.13 --cpu 1000m --memory 2048Mi -l role=orchestrator -l project=demo-concierge \
    --connection-id "$P/dc-forms" "$P/dc-teams" "$P/dc-o365" >/dev/null
  ID="$("$ACA" sandbox list --group "$SG" -l role=orchestrator -o json | python -c "import json,sys; print(json.load(sys.stdin)[0]['id'])")"
  "$ACA" sandbox lifecycle set --group "$SG" --id "$ID" --auto-suspend enable --idle-timeout-seconds 300 --mode Memory \
    --auto-delete enable --delete-after-days 30 >/dev/null
fi
echo "  id $ID"
"$ACA" sandbox resume --group "$SG" --id "$ID" >/dev/null 2>&1 || true

DINING_JSON="null"
if [ -n "${DINING_MCP:-}" ]; then
  MCP_ID="/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.Web/connectorGateways/$NS/mcpserverconfigs/$DINING_MCP"
  MCP_URL="$(az rest --method GET --url "https://management.azure.com$MCP_ID?api-version=$API_CN" --query properties.mcpEndpointUrl -o tsv | tr -d '\r')"
  "$ACA" sandboxgroup connector list --group "$SG" -o json | grep -q "mcpserverconfigs/$DINING_MCP\"" \
    || "$ACA" sandboxgroup connector add --group "$SG" --connection-id "$MCP_ID" --authorization system >/dev/null
  DINING_JSON="{\"mcp_id\":\"$MCP_ID\",\"mcp_url\":\"$MCP_URL\",\"site\":\"$DINING_SITE\",\"list\":\"$DINING_LIST\",\"columns\":\"$DINING_COLUMNS\"}"
  echo "▶ dining-tips: MCP $DINING_MCP linked to $SG"
fi

echo "▶ config (IDs and URLs only, no secrets)"
python - "$(winpath "$TMP/config.json")" <<PY
import json, sys
json.dump({
  "sandbox_id": "$ID", "region": "$REGION", "team_id": "$TEAM_ID", "channel_id": "$CHANNEL_ID",
  "form_id": "$FORM_ID", "approvers": "$APPROVERS".split(","), "model": "$MODEL",
  "forms_url": "$(rt_url dc-forms)", "teams_url": "$(rt_url dc-teams)", "o365_url": "$(rt_url dc-o365)",
  "foundry_resource": "$FOUNDRY", "gateway_name": "$NS",
  "subscription": "$SUB", "resource_group": "$RG", "sandbox_group": "$SG",
  "builder_keep_days": int("${DEMO_KEEP_DAYS:-7}"),
  "dining": json.loads(r"""$DINING_JSON""")}, open(sys.argv[1], "w"), indent=1)
PY

echo "▶ code"
mkdir -p "$TMP/cat/packs"
"$ACA" sandboxgroup snapshot list --group "$SG" -o json > "$TMP/snaps.json"
python - "$(winpath packs/index.json)" "$(winpath "$TMP/snaps.json")" "$(winpath "$TMP/cat/packs/index.json")" <<'PY'
import json, sys
cat = json.load(open(sys.argv[1], encoding="utf-8"))
by_name = {s.get("labels", {}).get("name"): s["id"] for s in json.load(open(sys.argv[2], encoding="utf-8"))}
for p in cat["packs"]:
    name = (p.get("snapshot") or {}).get("name")
    if name:
        if name not in by_name:
            sys.exit(f"snapshot {name} isn't baked in this sandbox group: ./scripts/bake-pack.sh {p['id']}")
        p["snapshot"]["id"] = by_name[name]
json.dump(cat, open(sys.argv[3], "w", encoding="utf-8"), indent=1, ensure_ascii=False)
PY
tar -czf "$TMP/app.tgz" -C orchestrator app requirements.txt -C "$TMP/cat" packs/index.json \
  -C "$PWD" $(ls packs/*/smoke.sh packs/*/jscheck.mjs 2>/dev/null)
"$ACA" sandbox exec --group "$SG" --id "$ID" -c 'mkdir -p /app /data' >/dev/null
"$ACA" sandbox fs write --group "$SG" --id "$ID" --path /app/app.tgz --file "$(winpath "$TMP/app.tgz")" >/dev/null
"$ACA" sandbox fs write --group "$SG" --id "$ID" --path /app/config.json --file "$(winpath "$TMP/config.json")" >/dev/null
"$ACA" sandbox exec --group "$SG" --id "$ID" -c 'cd /app && rm -rf app packs && tar -xzf app.tgz && pip install -q --root-user-action=ignore -r requirements.txt 2>&1 | grep -v -i notice; echo deps-ok'

echo "▶ (re)start service"
# python-3.13 disk (Debian slim) has no pkill/ss: stop every running server by scanning /proc, track the PID in a file.
"$ACA" sandbox exec --group "$SG" --id "$ID" -c 'for p in /proc/[0-9]*; do grep -qa "app.server" $p/cmdline 2>/dev/null && [ "${p#/proc/}" != "$$" ] && kill "${p#/proc/}" 2>/dev/null; done; sleep 1; cd /app && (nohup python3 -m app.server >> /data/orchestrator.log 2>&1 & echo $! > /data/orchestrator.pid); sleep 5; tail -2 /data/orchestrator.log; curl -s -o /dev/null -w "local events: %{http_code}\n" localhost:8443/healthz; curl -s -o /dev/null -w "local cards: %{http_code}\n" localhost:8081/x' || true

echo "▶ ports (data plane: CLI can't set OnDemand / Entra object IDs)"
DP="https://management.$REGION.azuredevcompute.io/subscriptions/$SUB/resourceGroups/$RG/sandboxGroups/$SG/sandboxes/$ID"
dp() { az rest --resource https://dynamicsessions.io --method POST --headers Content-Type=application/json --url "$DP/$1?api-version=$API_DP" --body "@$(winpath "$2")" -o none; }
for p in 8443 8081; do echo "{\"port\":$p}" > "$TMP/rm.json"; dp ports/remove "$TMP/rm.json" 2>/dev/null || true; done
echo "{\"port\":8443,\"auth\":{\"entraId\":{\"enabled\":true,\"objectIds\":[\"$GW_OID\",\"$OPERATOR_OID\"],\"tenantIds\":[\"$TENANT\"]}},\"activationMode\":\"OnDemand\"}" > "$TMP/p1.json"
echo '{"port":8081,"auth":{"anonymous":true},"activationMode":"OnDemand"}' > "$TMP/p2.json"
dp ports/add "$TMP/p1.json"; dp ports/add "$TMP/p2.json"

echo "▶ Forms trigger → orchestrator"
cat > "$TMP/trig.json" <<EOF
{"properties":{
 "connectionDetails":{"connectorName":"microsoftforms","connectionName":"dc-forms"},
 "operationName":"CreateFormWebhook",
 "parameters":[{"name":"form_id","value":"$FORM_ID"}],
 "metadata":{"sandboxGroupName":"$SG","sandboxId":"$ID"},
 "notificationDetails":{"callbackUrl":"https://$ID--8443.$REGION.adcproxy.io/events/forms","httpMethod":"Post",
   "authentication":{"type":"ManagedServiceIdentity","audience":"https://auth.adcproxy.io/"}}}}
EOF
az rest --method PUT --headers Content-Type=application/json --url "$CN/triggerConfigs/dc-forms-new-response?api-version=$API_CN" \
  --body "@$(winpath "$TMP/trig.json")" --query properties.state -o tsv

echo "▶ health"
TOK="$(az account get-access-token --resource https://auth.adcproxy.io --query accessToken -o tsv | tr -d '\r')"
curl -s -m 60 -H "Authorization: Bearer $TOK" "https://$ID--8443.$REGION.adcproxy.io/healthz"; echo
echo "✓ orchestrator $ID  events https://$ID--8443.$REGION.adcproxy.io  cards https://$ID--8081.$REGION.adcproxy.io"
