#!/usr/bin/env bash
# Hard stop: pause the Functions, stop the Function app, disable the managed availability tests
# and alert rules. Nothing is deleted. Undo with scripts/resume.sh.
set -euo pipefail
source "$(dirname "$0")/_common.sh"
az functionapp config appsettings set -g "$RG" -n "$APP" --settings WATCHTOWER_PAUSED=true -o none
az functionapp stop -g "$RG" -n "$APP" -o none
for id in $(az resource list -g "$RG" --resource-type Microsoft.Insights/webtests --query "[].id" -o tsv); do
  az resource update --ids "$id" --set properties.Enabled=false -o none
done
for id in $(az resource list -g "$RG" --resource-type Microsoft.Insights/scheduledQueryRules --query "[].id" -o tsv); do
  az resource update --ids "$id" --set properties.enabled=false -o none
done
echo "Watchtower stopped. Storage and logs remain (pennies). Resume with scripts/resume.sh."
