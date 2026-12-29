#!/usr/bin/env bash
# Take every demo URL offline (or back online) without rebuilding anything.
#   ./scripts/demo-access.sh lock     # remove public ports from all builders, stop them, pause the Forms trigger
#   ./scripts/demo-access.sh unlock   # re-add OnDemand public ports (same URLs), resume the Forms trigger
#   ./scripts/demo-access.sh status
# Why not just "stop": builder ports use activationMode=OnDemand, so a visit would wake a stopped sandbox.
# Removing the port makes the URL unroutable; the URL is {sandboxId}--8080.{region}.adcproxy.io, so it comes
# back identical on unlock. Memory-mode suspend keeps the running site (and its in-memory bookings).
set -euo pipefail
type -P python >/dev/null 2>&1 || python() { python3 "$@"; }   # macOS and many Linux distros only have python3
. "$(dirname "$0")/winbash.sh"   # Git Bash on Windows: path conversion off, pip-installed az works
cd "$(dirname "$0")/.."
[ -f config/demo.env ] && { set -a; . config/demo.env; set +a; }
MODE="${1:-status}"
SUB="$(az account show --query id -o tsv | tr -d '\r')"
RG="${RG:-rg-demo-concierge}"; SG="${SG:-sg-demo-concierge}"; NS="${NS:-cn-demo-concierge}"; REGION="${REGION:-germanywestcentral}"
ACA="${ACA:-aca}"; command -v "$ACA" >/dev/null 2>&1 || { ACA="$HOME/.aca/bin/aca"; [ -x "$ACA" ] || ACA="$ACA.exe"; }
# Pin aca to THIS environment (otherwise it uses the region/RG it was last configured with).
[ -n "${RG:-}" ] && export ACA_RESOURCE_GROUP="$RG"; R="${REGION:-${LOC:-}}"; [ -n "$R" ] && export ACA_REGION="$R"
DPG="https://management.$REGION.azuredevcompute.io/subscriptions/$SUB/resourceGroups/$RG/sandboxGroups/$SG"
TRIG="https://management.azure.com/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.Web/connectorGateways/$NS/triggerConfigs/dc-forms-new-response"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
winpath() { command -v cygpath >/dev/null && cygpath -w "$1" || echo "$1"; }
dp() { az rest --resource https://dynamicsessions.io --method POST --headers Content-Type=application/json \
         --url "$DPG/sandboxes/$1/$2?api-version=2026-02-01-preview" --body "@$(winpath "$3")" -o none; }
state() { "$ACA" sandbox get --group "$SG" --id "$1" -o json | python -c "import json,sys; print(json.load(sys.stdin).get('state'))"; }
probe() { curl -s -o /dev/null -m 20 -w '%{http_code}' "https://$1--8080.$REGION.adcproxy.io/healthz" || true; }

BUILDERS="$("$ACA" sandbox list --group "$SG" -l role=builder -o json | python -c "import json,sys; print(' '.join(s['id'] for s in json.load(sys.stdin)))")"
echo "{\"port\":8080}" > "$TMP/rm.json"
echo '{"port":8080,"auth":{"anonymous":true},"activationMode":"OnDemand"}' > "$TMP/add.json"

case "$MODE" in
  lock)
    for id in $BUILDERS; do
      "$ACA" sandbox resume --group "$SG" --id "$id" >/dev/null 2>&1 || true     # ports can only change while Running
      dp "$id" ports/remove "$TMP/rm.json" 2>/dev/null || true
      "$ACA" sandbox stop --group "$SG" --id "$id" >/dev/null 2>&1 || true
      echo "🔒 $id  port removed, $(state "$id"), public probe → HTTP $(probe "$id")"
    done
    az connector-namespace trigger update -g "$RG" --namespace "$NS" -n dc-forms-new-response --state Disabled --only-show-errors -o none && echo "⏸  Forms trigger disabled (new submissions won't create cards)"
    ;;
  unlock)
    az connector-namespace trigger update -g "$RG" --namespace "$NS" -n dc-forms-new-response --state Enabled --only-show-errors -o none && echo "▶  Forms trigger enabled"
    for id in $BUILDERS; do
      "$ACA" sandbox resume --group "$SG" --id "$id" >/dev/null 2>&1 || true
      dp "$id" ports/add "$TMP/add.json"
      echo "🔓 $id  https://$id--8080.$REGION.adcproxy.io  → HTTP $(probe "$id") (auto-suspends after idle, wakes on visit)"
    done
    ;;
  status)
    echo "Forms trigger: $(az rest --method GET --url "$TRIG?api-version=2026-05-01-preview" --query properties.state -o tsv | tr -d '\r')"
    for id in $BUILDERS; do echo "  $id  $(state "$id")  public probe → HTTP $(probe "$id")"; done
    ;;
  *) echo "usage: $0 lock|unlock|status"; exit 2 ;;
esac
