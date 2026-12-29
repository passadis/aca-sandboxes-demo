#!/usr/bin/env bash
# Operator calls to the orchestrator's Entra-gated events port (your az login must be on the port's allow-list).
#   ./scripts/admin.sh demos                 # states and URLs (no customer PII)
#   ./scripts/admin.sh sweep                 # expire old demos, reminders, delete failed builders > 24 h
#   ./scripts/admin.sh fault                 # failure-path demo: break the NEXT build after the agent finishes
#   ./scripts/admin.sh unfault               # disarm it
#   ./scripts/admin.sh build DEMO-0007       # restart a build a human already CONFIRMED
#   ./scripts/admin.sh expire DEMO-0007      # take a LIVE demo down now (sandbox deleted, EXPIRED)
#   ./scripts/admin.sh replay <responseId>   # re-process a Forms response (idempotent)
set -euo pipefail
type -P python >/dev/null 2>&1 || python() { python3 "$@"; }   # macOS and many Linux distros only have python3
. "$(dirname "$0")/winbash.sh"   # Git Bash on Windows: path conversion off, pip-installed az works
cd "$(dirname "$0")/.."
[ -f config/demo.env ] && { set -a; . config/demo.env; set +a; }
SG="${SG:-sg-demo-concierge}"; REGION="${REGION:-germanywestcentral}"
ACA="${ACA:-aca}"; command -v "$ACA" >/dev/null 2>&1 || { ACA="$HOME/.aca/bin/aca"; [ -x "$ACA" ] || ACA="$ACA.exe"; }
# Pin aca to THIS environment (otherwise it uses the region/RG it was last configured with).
[ -n "${RG:-}" ] && export ACA_RESOURCE_GROUP="$RG"; R="${REGION:-${LOC:-}}"; [ -n "$R" ] && export ACA_REGION="$R"
ID="$("$ACA" sandbox list --group "$SG" -l role=orchestrator -o json | python -c "import json,sys; print(json.load(sys.stdin)[0]['id'])")"
BASE="https://$ID--8443.$REGION.adcproxy.io"
TOKEN="$(az account get-access-token --resource https://auth.adcproxy.io --query accessToken -o tsv | tr -d '\r')"
call() { curl -sS -m 120 -X "$1" -H "Authorization: Bearer $TOKEN" "$BASE$2"; echo; }

case "${1:-demos}" in
  demos)   call GET /admin/demos | python -m json.tool ;;
  sweep)   call POST /admin/sweep ;;
  fault)   call POST /admin/fault/next-build ;;
  unfault) call DELETE /admin/fault/next-build ;;
  build)   call POST "/admin/build/${2:?demo id}" ;;
  expire)  call POST "/admin/expire/${2:?demo id}" ;;
  replay)  call POST "/admin/replay-form/${2:?response id}" ;;
  *) echo "usage: $0 demos|sweep|fault|unfault|build <DEMO-id>|expire <DEMO-id>|replay <responseId>"; exit 2 ;;
esac
