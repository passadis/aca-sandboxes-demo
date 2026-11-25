#!/usr/bin/env bash
# Tools that have no dev container feature yet. Both installers come from Microsoft (aka.ms) and verify what they
# download; read them first if you like: https://aka.ms/aca-cli-install, https://aka.ms/connector-namespace-cli-install
set -euo pipefail
echo "▶ aca CLI (Azure Container Apps Sandboxes)"
curl -fsSL https://aka.ms/aca-cli-install | sh
echo "▶ az extension: connector-namespace"
curl -fsSL https://aka.ms/connector-namespace-cli-install | sh
echo "▶ uv + test dependencies"
pip install --quiet --user uv
echo
echo "=== Ready ==="
azd version; az version --query '"azure-cli"' -o tsv; aca --version; node --version
echo "Next: az login && azd auth login && azd up"
