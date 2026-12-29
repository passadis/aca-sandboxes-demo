#!/usr/bin/env bash
# azd preprovision: tool checks, Claude Marketplace attestation values, resource group + sandbox group.
# The sandbox group is created here because ARM template preflight rejects Microsoft.App/sandboxGroups
# (docs/FINDINGS.md); infra/resources.bicep then references it as `existing`.
set -euo pipefail
cd "$(dirname "$0")/.."
. hooks/common.sh
need_tools

step "Identity check (azd and the Azure CLI must be the same work account)"
AZ_OID="$(az ad signed-in-user show --query id -o tsv 2>/dev/null | tr -d '\r')" \
  || die "az is not signed in with a Microsoft Entra work account (personal accounts aren't supported by aca)"
if [ -n "${AZURE_PRINCIPAL_ID:-}" ] && [ "$AZURE_PRINCIPAL_ID" != "$AZ_OID" ]; then
  die "azd and az are signed in as different users. Easiest fix: azd config set auth.useAzCliAuth true   (azd then reuses az login), or sign both in with the same work account"
fi
echo "  ✓ $(az account show --query user.name -o tsv | tr -d '\r')"

step "Claude on Microsoft Foundry: Azure Marketplace attestation (your legal organization)"
if [ -z "${CLAUDE_ORG_NAME:-}" ] || [ -z "${CLAUDE_COUNTRY:-}" ]; then
  if [ -t 0 ]; then
    read -r -p "  Legal organization name: " org
    read -r -p "  Country code (2 letters, e.g. US, GR): " cc
    [ -n "$org" ] && [ -n "$cc" ] || die "both values are required"
    azd env set CLAUDE_ORG_NAME "$org" >/dev/null
    azd env set CLAUDE_COUNTRY "$cc" >/dev/null
  else
    die "set them first: azd env set CLAUDE_ORG_NAME '<legal org name>'; azd env set CLAUDE_COUNTRY <CC>"
  fi
fi
echo "  ✓ attestation values set"

RG="rg-$AZURE_ENV_NAME"; SG="sg-$AZURE_ENV_NAME"; LOC="$AZURE_LOCATION"
step "Resource providers"
for p in Microsoft.App Microsoft.Web Microsoft.CognitiveServices; do az provider register --namespace "$p" -o none; done
echo "  ✓ registered (or registering)"

step "Resource group $RG and sandbox group $SG ($LOC)"
az group create -n "$RG" -l "$LOC" --tags project=demo-concierge "azd-env-name=$AZURE_ENV_NAME" -o none
tmp="$(mktemp)"
printf '{"location":"%s","tags":{"project":"demo-concierge","azd-env-name":"%s"},"identity":{"type":"SystemAssigned"}}' "$LOC" "$AZURE_ENV_NAME" > "$tmp"
SG_URL="https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$RG/providers/Microsoft.App/sandboxGroups/$SG?api-version=2026-02-01-preview"
az rest --method PUT --headers Content-Type=application/json --url "$SG_URL" --body "@$(winpath "$tmp")" -o none
rm -f "$tmp"
# Bicep references the sandbox group as `existing`: make sure it's really there before provisioning.
for _ in $(seq 1 24); do
  st="$(az rest --method GET --url "$SG_URL" --query properties.provisioningState -o tsv 2>/dev/null | tr -d '\r' || true)"
  case "$st" in Succeeded) break ;; Failed|Canceled) die "sandbox group $SG: $st" ;; esac
  sleep 5
done
[ "$st" = Succeeded ] || die "sandbox group $SG in $RG isn't ready after 2 minutes (state: ${st:-not found})"
echo "  ✓ ready; Bicep runs next (namespace, connections, roles, Foundry + Claude)"
