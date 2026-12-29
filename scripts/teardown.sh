#!/usr/bin/env bash
# Removes EVERYTHING Demo Concierge created in one resource group (RG, default rg-demo-concierge).
# azd users: `azd down --purge` does the same (hooks/predown.sh handles triggers and sandboxes first).
#   ./scripts/teardown.sh            # asks for confirmation
#   YES=1 ./scripts/teardown.sh      # no prompt
set -euo pipefail
type -P python >/dev/null 2>&1 || python() { python3 "$@"; }   # macOS and many Linux distros only have python3
. "$(dirname "$0")/winbash.sh"   # Git Bash on Windows: path conversion off, pip-installed az works
cd "$(dirname "$0")/.."
[ -f config/demo.env ] && { set -a; . config/demo.env; set +a; }   # Git Bash on Windows would rewrite "/subscriptions/..." args
SUB="${SUB:-$(az account show --query id -o tsv | tr -d '\r')}"
RG="${RG:-rg-demo-concierge}"
SG="${SG:-sg-demo-concierge}"
NS="${NS:-cn-demo-concierge}"
ACA="${ACA:-aca}"
command -v "$ACA" >/dev/null 2>&1 || { ACA="$HOME/.aca/bin/aca"; [ -x "$ACA" ] || ACA="$ACA.exe"; }
# Pin aca to THIS environment (otherwise it uses the region/RG it was last configured with).
[ -n "${RG:-}" ] && export ACA_RESOURCE_GROUP="$RG"; R="${REGION:-${LOC:-}}"; [ -n "$R" ] && export ACA_REGION="$R"
API_CN=2026-05-01-preview

az group show -n "$RG" -o none 2>/dev/null || { echo "nothing to do: $RG does not exist"; exit 0; }
echo "About to delete resource group '$RG' in subscription $SUB and everything in it:"
az resource list -g "$RG" --query "[].{name:name,type:type}" -o table
if [ "${YES:-}" != "1" ]; then read -r -p "Type the RG name to confirm: " ans; [ "$ans" = "$RG" ] || { echo aborted; exit 1; }; fi

echo "▶ 1/4 trigger configs first (they hold webhook subscriptions in M365)"
TB="https://management.azure.com/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.Web/connectorGateways/$NS/triggerConfigs"
for t in $(az rest --method GET --url "$TB?api-version=$API_CN" --query "value[].name" -o tsv 2>/dev/null | tr -d '\r'); do
  az rest --method DELETE --url "$TB/$t?api-version=$API_CN" -o none && echo "  deleted trigger $t"
done

echo "▶ 2/4 sandboxes (data plane; not removed by ARM until the group goes)"
for id in $("$ACA" sandbox list --group "$SG" -o json 2>/dev/null | python -c "import json,sys; print('\n'.join(s['id'] for s in json.load(sys.stdin)))" 2>/dev/null); do
  "$ACA" sandbox delete --group "$SG" --id "$id" --yes >/dev/null && echo "  deleted sandbox $id"
done

echo "▶ 3/4 resource group"
FOUNDRY="$(az cognitiveservices account list -g "$RG" --query "[].{n:name,l:location}" -o tsv | tr -d '\r')"
az group delete -n "$RG" --yes

echo "▶ 4/4 purge soft-deleted Foundry accounts (otherwise they hold model quota ~48h)"
echo "$FOUNDRY" | while read -r n l; do
  [ -n "$n" ] && az cognitiveservices account purge -g "$RG" -n "$n" -l "$l" -o none && echo "  purged $n"
done
echo "✓ teardown complete"
