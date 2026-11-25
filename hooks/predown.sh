#!/usr/bin/env bash
# azd predown: remove trigger configs first (they hold webhook subscriptions in Microsoft 365), then sandboxes
# (data plane). `azd down --purge` then deletes the resource group and purges the soft-deleted Foundry account.
set -uo pipefail
cd "$(dirname "$0")/.."
. hooks/common.sh
[ -n "${RG:-}" ] && [ -n "${NS:-}" ] && [ -n "${SG:-}" ] || { echo "nothing provisioned in this environment"; exit 0; }
az account set --subscription "$AZURE_SUBSCRIPTION_ID" 2>/dev/null || true

step "Trigger configs"
TB="https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$RG/providers/Microsoft.Web/connectorGateways/$NS/triggerConfigs"
for t in $(az rest --method GET --url "$TB?api-version=$API_CN" --query "value[].name" -o tsv 2>/dev/null | tr -d '\r'); do
  az rest --method DELETE --url "$TB/$t?api-version=$API_CN" -o none && echo "  deleted trigger $t"
done

step "Sandboxes"
for id in $("$ACA" sandbox list --group "$SG" -o json 2>/dev/null | python -c "import json,sys; print('\n'.join(s['id'] for s in json.load(sys.stdin)))" 2>/dev/null); do
  "$ACA" sandbox delete --group "$SG" --id "$id" --yes >/dev/null && echo "  deleted sandbox $id"
done
exit 0
