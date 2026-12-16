#!/usr/bin/env bash
# Delete everything Watchtower created: the whole rg-watchtower resource group.
# The Headwaters site and records are never in this group, so they are not touched.
# The one thing outside it is the read-only role on the records storage account (if you set one);
# it is removed too, below.
set -euo pipefail
RG=${RG:-rg-watchtower}
az group show -n "$RG" -o none 2>/dev/null || { echo "$RG does not exist. Nothing to do."; exit 0; }
echo "This deletes resource group $RG and everything in it:"
az resource list -g "$RG" --query "[].{type:type, name:name}" -o table
read -r -p "Type the group name to confirm: " answer
[[ "$answer" == "$RG" ]] || { echo "Cancelled."; exit 1; }

PRINCIPAL=$(az identity list -g "$RG" --query "[0].principalId" -o tsv || true)
if [[ -n "$PRINCIPAL" ]]; then
  for id in $(az role assignment list --assignee "$PRINCIPAL" --all --query "[].id" -o tsv); do
    az role assignment delete --ids "$id" -o none || true
  done
fi
VAULT=$(az keyvault list -g "$RG" --query "[0].name" -o tsv || true)
az group delete -n "$RG" --yes
[[ -n "$VAULT" ]] && az keyvault purge -n "$VAULT" -o none 2>/dev/null || true
echo "Deleted $RG. Billing for Watchtower stops within the hour."
