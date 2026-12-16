#!/usr/bin/env bash
# Undo stop_all.sh.
set -euo pipefail
source "$(dirname "$0")/_common.sh"
for id in $(az resource list -g "$RG" --resource-type Microsoft.Insights/webtests --query "[].id" -o tsv); do
  az resource update --ids "$id" --set properties.Enabled=true -o none
done
for id in $(az resource list -g "$RG" --resource-type Microsoft.Insights/scheduledQueryRules --query "[].id" -o tsv); do
  az resource update --ids "$id" --set properties.enabled=true -o none
done
az functionapp start -g "$RG" -n "$APP" -o none
az functionapp config appsettings set -g "$RG" -n "$APP" --settings WATCHTOWER_PAUSED=false -o none
echo "Watchtower running again."
