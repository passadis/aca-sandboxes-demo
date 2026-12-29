#!/usr/bin/env bash
# List the IDs config/demo.env needs: your Teams teams + channels and your Microsoft Forms.
# Read-only (ARM dynamicInvoke on the consented connections). Run after ./scripts/up.sh and OAuth consent.
#   ./scripts/list-ids.sh                 # teams + forms
#   ./scripts/list-ids.sh <team-id>       # channels of one team
set -euo pipefail
type -P python >/dev/null 2>&1 || python() { python3 "$@"; }   # macOS and many Linux distros only have python3
. "$(dirname "$0")/winbash.sh"   # Git Bash on Windows: path conversion off, pip-installed az works
cd "$(dirname "$0")/.."
[ -f config/demo.env ] && { set -a; . config/demo.env; set +a; }
SUB="$(az account show --query id -o tsv | tr -d '\r')"
RG="${RG:-rg-demo-concierge}"; NS="${NS:-cn-demo-concierge}"
CB="https://management.azure.com/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.Web/connectorGateways/$NS/connections"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
winpath() { command -v cygpath >/dev/null && cygpath -w "$1" || echo "$1"; }
invoke() {  # $1 connection  $2 path   (note: `az connector-namespace connection invoke` 404s on these paths)
  printf '{"request":{"method":"GET","path":"%s"}}' "$2" > "$TMP/req.json"
  az rest --method POST --headers Content-Type=application/json --url "$CB/$1/dynamicInvoke?api-version=2026-05-01-preview" \
    --body "@$(winpath "$TMP/req.json")" -o json
}
show() { python -c "import json,sys; b=json.load(sys.stdin)['response']['body']; v=b if isinstance(b,list) else b.get('value',[]); [print(f'  {x[\"id\"]}  {x.get(\"displayName\") or x.get(\"title\")}') for x in v]"; }

if [ $# -ge 1 ]; then
  echo "Channels of team $1  → CHANNEL_ID"; invoke dc-teams "/beta/groups/$1/channels" | show
  exit 0
fi
echo "Teams you belong to  → TEAM_ID (then: ./scripts/list-ids.sh <TEAM_ID> for channels)"; invoke dc-teams "/beta/me/joinedTeams" | show
echo "Your forms           → FORM_ID";  invoke dc-forms "/formapi/api/forms" | show
echo "Your Entra object id → APPROVERS: $(az ad signed-in-user show --query id -o tsv | tr -d '\r')"
