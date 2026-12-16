#!/usr/bin/env bash
# Create (or update) the Headwaters records database, its schema, and Watchtower's read grant.
# Needs: az CLI (logged in as the person who will administer the database) and go-sqlcmd
# (https://learn.microsoft.com/sql/tools/sqlcmd/go-sqlcmd-utility).
#
#   scripts/deploy_records_db.sh
#
# Safe to run again: it re-applies the schema and the grant. It never deletes data.
set -euo pipefail
cd "$(dirname "$0")/.."
LOCATION=${LOCATION:-centralus}
RG=${RECORDS_RG:-rg-headwaters-records}

ADMIN_ID=$(az ad signed-in-user show --query id -o tsv)
ADMIN_LOGIN=$(az ad signed-in-user show --query userPrincipalName -o tsv)

echo "Deploying the records database to $RG..."
az deployment sub create --name headwaters-records --location "$LOCATION" \
  --template-file infra/records-db.bicep \
  --parameters location="$LOCATION" rgName="$RG" adminObjectId="$ADMIN_ID" adminLogin="$ADMIN_LOGIN" \
  --output none
SERVER=$(az deployment sub show --name headwaters-records --query properties.outputs.sqlServerFqdn.value -o tsv)
DB=$(az deployment sub show --name headwaters-records --query properties.outputs.databaseName.value -o tsv)
SERVER_NAME=${SERVER%%.*}

# Let this machine in just long enough to apply the schema.
MY_IP=$(curl -s https://api.ipify.org)
az sql server firewall-rule create -g "$RG" -s "$SERVER_NAME" -n deployer --start-ip-address "$MY_IP" --end-ip-address "$MY_IP" -o none
trap 'az sql server firewall-rule delete -g "$RG" -s "$SERVER_NAME" -n deployer -o none' EXIT

echo "Applying schema (the first connection may wait about a minute while the database resumes)..."
sqlcmd -S "$SERVER" -d "$DB" --authentication-method ActiveDirectoryAzCli -l 120 -i sql/schema.sql

if az identity show -g rg-watchtower -n wt-id -o none 2>/dev/null; then
  sqlcmd -S "$SERVER" -d "$DB" --authentication-method ActiveDirectoryAzCli -l 120 -i sql/grant_watchtower.sql
  echo "Watchtower can read dbo.records_health."
else
  echo "Watchtower is not deployed yet. Run scripts/deploy.sh, then this script again to grant read access."
fi

echo
echo "Records database: $SERVER / $DB"
echo "Pass RECORDS_SQL_SERVER=$SERVER to scripts/deploy.sh."
