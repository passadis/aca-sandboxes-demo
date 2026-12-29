# Shared helpers for the azd hooks (sourced, not executed).
. scripts/winbash.sh   # Git Bash on Windows: path conversion off, pip-installed az works
type -P python >/dev/null 2>&1 || python() { python3 "$@"; }   # macOS and many Linux distros only have python3
ACA="${ACA:-aca}"
command -v "$ACA" >/dev/null 2>&1 || { ACA="$HOME/.aca/bin/aca"; [ -x "$ACA" ] || ACA="$ACA.exe"; }
# Pin aca to THIS environment (otherwise it uses the region/RG it was last configured with).
[ -n "${RG:-}" ] && export ACA_RESOURCE_GROUP="$RG"; R="${REGION:-${LOC:-}}"; [ -n "$R" ] && export ACA_REGION="$R"
API_CN=2026-05-01-preview

die()  { echo "✗ $*" >&2; exit 1; }
step() { echo; echo "▶ $*"; }
winpath() { command -v cygpath >/dev/null 2>&1 && cygpath -w "$1" || echo "$1"; }

need_tools() {
  command -v az >/dev/null 2>&1 || die "Azure CLI (az) not found: https://learn.microsoft.com/cli/azure/install-azure-cli"
  { type -P python || type -P python3; } >/dev/null 2>&1 || die "python not found (3.10+), the scripts use it for JSON"
  "$ACA" --version >/dev/null 2>&1 || die "aca CLI not found. Install: curl -fsSL https://aka.ms/aca-cli-install | sh   (Windows: irm https://aka.ms/aca-cli-install-ps | iex)"
  local err; err="$(az extension show --name connector-namespace -o none 2>&1)" \
    || die "az extension 'connector-namespace' check failed: ${err:-not installed}
  Install (any OS): az extension add --upgrade --yes --source https://github.com/Azure/Connectors/releases/download/v1.0.0b33/connector_namespace-1.0.0b33-py3-none-any.whl"
  az account show >/dev/null 2>&1 || die "Azure CLI not logged in. Run: az login   (the scripts use the az login, azd uses its own)"
  if [ -n "${AZURE_SUBSCRIPTION_ID:-}" ]; then az account set --subscription "$AZURE_SUBSCRIPTION_ID" || die "az can't select subscription $AZURE_SUBSCRIPTION_ID"; fi
}

# Read-only connector call through ARM (dynamicInvoke on a consented connection): $1 connection, $2 path
invoke() {
  local tmp; tmp="$(mktemp)"
  printf '{"request":{"method":"GET","path":"%s"}}' "$2" > "$tmp"
  az rest --method POST --headers Content-Type=application/json \
    --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$RG/providers/Microsoft.Web/connectorGateways/$NS/connections/$1/dynamicInvoke?api-version=$API_CN" \
    --body "@$(winpath "$tmp")" -o json
  rm -f "$tmp"
}
# JSON from invoke → "id<TAB>name" lines
rows() { python -c "import json,sys; b=json.load(sys.stdin)['response']['body']; v=b if isinstance(b,list) else b.get('value',[]); [print(f'{x[\"id\"]}\t{x.get(\"displayName\") or x.get(\"title\")}') for x in v]"; }

# pick VAR "what" "<id\tname lines>" [preferred-name-regex]
# Never guesses: keeps an existing value, takes the preferred or only match, else asks (or explains how to set it).
pick() {
  local var="$1" what="$2" lines="$3" pref="${4:-}" choice="" n i
  if [ -n "${!var:-}" ]; then echo "  ✓ $var already set"; return; fi
  n="$(printf '%s\n' "$lines" | grep -c . || true)"
  [ "$n" -gt 0 ] || die "no $what found for this account"
  if [ -n "$pref" ]; then
    local m; m="$(printf '%s\n' "$lines" | grep -i -E "$pref" || true)"
    [ "$(printf '%s\n' "$m" | grep -c . || true)" = "1" ] && choice="$m"
  fi
  [ -z "$choice" ] && [ "$n" = "1" ] && choice="$lines"
  if [ -z "$choice" ]; then
    printf '%s\n' "$lines" | awk -F'\t' '{printf "     %2d) %s\n", NR, $2}'
    if [ -t 0 ]; then
      read -r -p "  Pick the $what [1-$n]: " i
      choice="$(printf '%s\n' "$lines" | sed -n "${i}p")"
      [ -n "$choice" ] || die "invalid choice"
    else
      printf '%s\n' "$lines" | awk -F'\t' '{printf "     %s  %s\n", $1, $2}'
      die "pick the $what: azd env set $var <id>   then: azd hooks run postprovision"
    fi
  fi
  local id="${choice%%$'\t'*}"
  azd env set "$var" "$id" >/dev/null
  printf -v "$var" '%s' "$id"
  echo "  ✓ $var → ${choice#*$'\t'}"
}
