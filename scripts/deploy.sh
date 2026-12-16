#!/usr/bin/env bash
# First-time (or manual) deploy: infrastructure, then Function code.
# Needs: az CLI (logged in), Azure Functions Core Tools v4 (`func`).
#
#   SITE_URLS='["https://www.example.com"]' OWNER_EMAIL=you@example.com \
#   ANTHROPIC_API_KEY=sk-ant-... scripts/deploy.sh
#
# Optional: LOCATION, RECORDS_STORAGE_ACCOUNT_ID, RECORDS_CONTAINERS.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${SITE_URLS:?set SITE_URLS to a JSON array of URLs}"
: "${OWNER_EMAIL:?set OWNER_EMAIL (alerts and digest go here)}"
: "${ANTHROPIC_API_KEY:?set ANTHROPIC_API_KEY (Anthropic Console key)}"
LOCATION=${LOCATION:-centralus}

echo "Deploying infrastructure to rg-watchtower in $LOCATION..."
az deployment sub create \
  --name watchtower \
  --location "$LOCATION" \
  --template-file infra/main.bicep \
  --parameters location="$LOCATION" siteUrls="$SITE_URLS" ownerEmail="$OWNER_EMAIL" \
               anthropicApiKey="$ANTHROPIC_API_KEY" \
               recordsStorageAccountId="${RECORDS_STORAGE_ACCOUNT_ID:-}" \
               recordsContainers="${RECORDS_CONTAINERS:-}" \
  --output none

APP=$(az deployment sub show --name watchtower --query properties.outputs.functionAppName.value -o tsv)
echo "Publishing Functions to $APP..."
(cd functions && func azure functionapp publish "$APP" --python)

echo
echo "Done. Function app: $APP (resource group rg-watchtower)."
echo "Dashboard: $(az deployment sub show --name watchtower --query properties.outputs.dashboardUrl.value -o tsv)"
echo "Pause:    scripts/pause.sh       Resume: scripts/pause.sh off"
echo "Stop all: scripts/stop_all.sh    Delete: scripts/teardown.sh"
