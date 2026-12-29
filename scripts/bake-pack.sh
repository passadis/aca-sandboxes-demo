#!/usr/bin/env bash
# Bake a pack into a warm sandbox snapshot (ADR-0005). Idempotent per pack version.
#   ./scripts/bake-pack.sh demo-bookings-small          # FORCE=1 to re-bake the same version
set -euo pipefail
type -P python >/dev/null 2>&1 || python() { python3 "$@"; }   # macOS and many Linux distros only have python3
. "$(dirname "$0")/winbash.sh"   # Git Bash on Windows: path conversion off, pip-installed az works
cd "$(dirname "$0")/.."
# Environment names first (azd writes config/demo.env): everything below targets that environment.
[ -f config/demo.env ] && { set -a; . config/demo.env; set +a; }
PACK="${1:?usage: bake-pack.sh <pack-id>}"
DIR="packs/$PACK"; [ -f "$DIR/manifest.json" ] || { echo "no $DIR/manifest.json"; exit 1; }
VER="$(python -c "import json; print(json.load(open('$DIR/manifest.json'))['version'])")"
SNAP="pack-$PACK-v$VER"

SUB="$(az account show --query id -o tsv | tr -d '\r')"
RG="${RG:-rg-demo-concierge}"; SG="${SG:-sg-demo-concierge}"; REGION="${REGION:-germanywestcentral}"
ACA="${ACA:-aca}"; command -v "$ACA" >/dev/null 2>&1 || { ACA="$HOME/.aca/bin/aca"; [ -x "$ACA" ] || ACA="$ACA.exe"; }
# Pin aca to THIS environment (otherwise it uses the region/RG it was last configured with).
[ -n "${RG:-}" ] && export ACA_RESOURCE_GROUP="$RG"; R="${REGION:-${LOC:-}}"; [ -n "$R" ] && export ACA_REGION="$R"
FOUNDRY="$(az cognitiveservices account list -g "$RG" --query "[0].name" -o tsv | tr -d '\r')"
DPG="https://management.$REGION.azuredevcompute.io/subscriptions/$SUB/resourceGroups/$RG/sandboxGroups/$SG"
API=2026-02-01-preview
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
GW=""; DINING_ENV=""
if [ -n "${DINING_MCP:-}" ]; then   # so the bake smoke test can exercise dining-tips (spike S10)
  MCP_ID="/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.Web/connectorGateways/${NS:-cn-demo-concierge}/mcpserverconfigs/$DINING_MCP"
  # The sandbox needs the MCP config linked to its group (the link can disappear, e.g. after a connection change).
  "$ACA" sandboxgroup connector list --group "$SG" -o json | grep -q "mcpserverconfigs/$DINING_MCP\"" \
    || "$ACA" sandboxgroup connector add --group "$SG" --connection-id "$MCP_ID" --authorization system >/dev/null
  MCP_URL="$(az rest --method GET --url "https://management.azure.com$MCP_ID?api-version=2026-05-01-preview" --query properties.mcpEndpointUrl -o tsv | tr -d '
')"
  GW="\"gatewayConnections\":[{\"resourceId\":\"$MCP_ID\"}],"
  printf 'DINING_MCP_URL=%s
DINING_SITE=%s
DINING_LIST=%s
DINING_COLUMNS=%s
' "$MCP_URL" "$DINING_SITE" "$DINING_LIST" "$DINING_COLUMNS" > "$TMP/dining.env"
fi
winpath() { command -v cygpath >/dev/null && cygpath -w "$1" || echo "$1"; }
dp() { az rest --resource https://dynamicsessions.io --method "$1" --headers Content-Type=application/json --url "$DPG$2?api-version=$API" ${3:+--body "@$(winpath "$3")"}; }

if [ "${FORCE:-}" != "1" ] && "$ACA" sandboxgroup snapshot list --group "$SG" -o json 2>/dev/null | grep -q "\"$SNAP\""; then
  echo "✓ $SNAP already baked (FORCE=1 to rebake)"; exit 0
fi

echo "▶ bake sandbox for $PACK v$VER (claude disk, egress open for installs, Foundry token injected by proxy)"
cat > "$TMP/bake.json" <<EOF
{"sourcesRef":{"diskImage":{"name":"claude","isPublic":true}},
 "resources":{"cpu":"2000m","memory":"4096Mi"},
 "labels":{"role":"bake","pack":"$PACK","project":"demo-concierge"},
 "environment":{"ANTHROPIC_FOUNDRY_RESOURCE":"$FOUNDRY"},
 "identitySettings":[{"identity":"system","lifecycle":"none"}],
 $GW
 "egressPolicy":{"defaultAction":"Allow","trafficInspection":"Full","rules":[{"name":"foundry-mi-token",
   "match":{"host":"$FOUNDRY.services.ai.azure.com","scheme":"https"},
   "action":{"type":"Transform","headers":[{"operation":"Set","name":"Authorization",
     "valueRef":{"managedIdentityRef":{"type":"SystemAssigned","resource":"https://ai.azure.com","format":"Bearer {value}"}}}]}}]},
 "lifecycle":{"autoSuspendPolicy":{"enabled":true,"interval":900,"mode":"Memory"},
              "autoDeletePolicy":{"enabled":true,"deleteIntervalInSeconds":86400}}}
EOF
ID="$(dp PUT /sandboxes "$TMP/bake.json" | python -c "import json,sys; d=json.load(sys.stdin); print(d.get('id') or d['data']['id'])")"
echo "  bake sandbox $ID"
for i in $(seq 1 60); do
  # a just-created sandbox can briefly return 404 (eventual consistency): treat any error as "not yet"
  S="$("$ACA" sandbox get --group "$SG" --id "$ID" -o json 2>/dev/null | python -c "import json,sys
try: print(json.load(sys.stdin).get('state'))
except Exception: print('Pending')" || echo Pending)"
  [ "$S" = "Running" ] && break; sleep 3
done

echo "▶ upload pack"
tar -czf "$TMP/pack.tgz" -C "$DIR" .
"$ACA" sandbox exec --group "$SG" --id "$ID" -c 'mkdir -p /app /work' >/dev/null
"$ACA" sandbox fs write --group "$SG" --id "$ID" --path /app/pack.tgz --file "$(winpath "$TMP/pack.tgz")" >/dev/null
"$ACA" sandbox exec --group "$SG" --id "$ID" -c 'cd /app && tar -xzf pack.tgz && rm pack.tgz && chmod +x smoke.sh && ls'

echo "▶ dependencies into /opt/site-venv (the only time this sandbox lineage has open egress)"
"$ACA" sandbox exec --group "$SG" --id "$ID" -c 'curl -LsSf https://astral.sh/uv/install.sh | sh >/tmp/uv.log 2>&1; export PATH=$HOME/.local/bin:$PATH; uv venv -q /opt/site-venv --python python3 && uv pip install -q --python /opt/site-venv/bin/python -r /app/site/requirements.txt && /opt/site-venv/bin/python -c "import fastapi, anthropic; print(\"deps ok\", anthropic.__version__)"'

echo "▶ Node.js for the front-end syntax check in smoke.sh (builders have no egress, so it must be baked in)"
"$ACA" sandbox exec --group "$SG" --id "$ID" -c 'command -v node >/dev/null || { (apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq nodejs) >/tmp/node.log 2>&1 || sudo -n sh -c "apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq nodejs" >>/tmp/node.log 2>&1; }; node --version || { tail -5 /tmp/node.log; exit 1; }'

if [ -f "$TMP/dining.env" ]; then
  "$ACA" sandbox fs write --group "$SG" --id "$ID" --path /app/builder.env --file "$(winpath "$TMP/dining.env")" >/dev/null
fi

echo "▶ smoke test (includes one live NL booking via Claude, keyless)"
OUT="$("$ACA" sandbox exec --group "$SG" --id "$ID" -c 'bash /app/smoke.sh' 2>&1 || true)"
echo "$OUT" | tail -4
echo "$OUT" | grep -q "SMOKE OK" || { echo "✗ smoke failed; bake sandbox $ID kept for debugging"; exit 1; }

echo "▶ clean + snapshot $SNAP"
"$ACA" sandbox exec --group "$SG" --id "$ID" -c 'for p in /proc/[0-9]*; do grep -qa uvicorn $p/cmdline 2>/dev/null && kill ${p#/proc/} 2>/dev/null; done; rm -rf /work/* /root/.cache/uv /app/builder.env; sync; echo cleaned' >/dev/null || true
if [ "${FORCE:-}" = "1" ]; then "$ACA" sandboxgroup snapshot delete --group "$SG" --selector "name=$SNAP" >/dev/null 2>&1 || true; fi
echo "{\"labels\":{\"name\":\"$SNAP\",\"pack\":\"$PACK\",\"version\":\"$VER\"}}" > "$TMP/snap.json"
SNAP_ID="$(dp POST "/sandboxes/$ID/snapshot" "$TMP/snap.json" | python -c "import json,sys; print(json.load(sys.stdin)['id'])")"
echo "  snapshot id $SNAP_ID"

echo "▶ catalog: packs/index.json ← $SNAP"
python - "$PACK" "$SNAP" "$SNAP_ID" <<'PY'
import json, sys
pack, name, sid = sys.argv[1:4]
p = "packs/index.json"; cat = json.load(open(p, encoding="utf-8"))
for e in cat["packs"]:
    if e["id"] == pack:
        e["snapshot"] = {"name": name}  # the id differs per environment: resolved at deploy time
json.dump(cat, open(p, "w", encoding="utf-8"), indent=2, ensure_ascii=False); open(p, "a").write("\n")
PY
"$ACA" sandbox delete --group "$SG" --id "$ID" --yes >/dev/null && echo "✓ baked $SNAP ($SNAP_ID); bake sandbox deleted. Redeploy the orchestrator to use it."
