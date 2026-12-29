#!/usr/bin/env bash
# Tools that have no dev container feature yet, both from Microsoft. The aca installer (aka.ms) verifies what it
# downloads; read it first if you like: https://aka.ms/aca-cli-install. The extension is the tested release wheel.
set -euo pipefail
echo "▶ aca CLI (Azure Container Apps Sandboxes)"
curl -fsSL https://aka.ms/aca-cli-install | sh
echo "▶ az extension: connector-namespace"
az extension add --upgrade --yes --source https://github.com/Azure/Connectors/releases/download/v1.0.0b33/connector_namespace-1.0.0b33-py3-none-any.whl
echo "▶ uv + test dependencies"
pip install --quiet --user uv
echo
echo "=== Ready ==="
azd version; az version --query '"azure-cli"' -o tsv; aca --version; node --version
echo "Next: az login && azd auth login && azd up"
