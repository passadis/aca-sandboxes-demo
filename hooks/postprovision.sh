#!/usr/bin/env bash
# azd postprovision: OAuth consent (human) → attach connections → pick Teams channel + Form (human) →
# write config/demo.env → bake the pack snapshot → deploy the orchestrator + Forms trigger.
# Safe to re-run: `azd hooks run postprovision`.
set -euo pipefail
cd "$(dirname "$0")/.."
. hooks/common.sh
need_tools
: "${RG:?run azd provision first}" "${SG:?}" "${NS:?}" "${REGION:?}"
export RG SG NS REGION SUB="$AZURE_SUBSCRIPTION_ID"
"$ACA" config set -s "$SUB" -g "$RG" --sandbox-group "$SG" --region "$REGION" >/dev/null

step "Connections: OAuth consent (open each link, sign in, accept) and attach to the sandbox group"
WAIT=1 ./scripts/connect.sh

step "Microsoft 365 wiring (never guessed: you pick)"
pick TEAM_ID "team" "$(invoke dc-teams /beta/me/joinedTeams | rows)"
pick CHANNEL_ID "channel" "$(invoke dc-teams "/beta/groups/$TEAM_ID/channels" | rows)"
pick FORM_ID "form" "$(invoke dc-forms /formapi/api/forms | rows)" "Aurelia Hotel Services"
APPROVERS="${APPROVERS:-${AZURE_PRINCIPAL_ID:-$(az ad signed-in-user show --query id -o tsv | tr -d '\r')}}"
echo "  ✓ approvers: ${APPROVERS} (change with: azd env set APPROVERS <oid1,oid2>)"

step "config/demo.env (IDs only, gitignored)"
cat > config/demo.env <<EOF
# Written by hooks/postprovision.sh from azd environment '$AZURE_ENV_NAME'. IDs only, no secrets.
RG=$RG
SG=$SG
NS=$NS
REGION=$REGION
TEAM_ID=$TEAM_ID
CHANNEL_ID=$CHANNEL_ID
FORM_ID=$FORM_ID
APPROVERS=$APPROVERS
MODEL=${MODEL:-claude-opus-5-5}
DEMO_KEEP_DAYS=${DEMO_KEEP_DAYS:-1}
DINING_MCP=${DINING_MCP:-}
DINING_SITE=${DINING_SITE:-}
DINING_LIST=${DINING_LIST:-Restaurants}
DINING_COLUMNS=${DINING_COLUMNS:-name=Title,rating=field_1,cuisine=field_2,price=field_3,distance=field_4}
EOF
echo "  ✓ written"

step "Pack snapshot (warm builder image, includes a live smoke test with Claude)"
./scripts/bake-pack.sh demo-bookings-small

step "Orchestrator (sandbox, code, ports, Forms trigger)"
./scripts/deploy-orchestrator.sh

echo
echo "✅ Demo Concierge is live. Submit your Form and watch your Teams channel."
echo "   Operate: ./scripts/admin.sh demos | sweep | expire <DEMO-id>   ·   pause: ./scripts/demo-access.sh lock"
[ -z "${DINING_MCP:-}" ] && echo "   Optional dining tips: see samples/README.md, then azd env set DINING_MCP/DINING_SITE ... and azd hooks run postprovision"
exit 0
