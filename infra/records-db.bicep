// The Headwaters records database: Azure SQL Database on the free tier (serverless, auto-pauses
// for the rest of the month if the free allowance runs out, so it never bills).
// It lives in its OWN resource group, so scripts/teardown.sh (which deletes rg-watchtower) never touches records.
// Deploy: scripts/deploy_records_db.sh

targetScope = 'subscription'

param location string = 'centralus'
param rgName string = 'rg-headwaters-records'
param prefix string = 'hw'

@description('Entra ID object id of the database admin (you). scripts/deploy_records_db.sh fills this in.')
param adminObjectId string

@description('Display name or UPN of that admin.')
param adminLogin string

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: rgName
  location: location
  tags: { project: 'headwaters-records' }
}

module db 'modules/records-db.bicep' = {
  name: 'records-db'
  scope: rg
  params: {
    location: location
    prefix: prefix
    adminObjectId: adminObjectId
    adminLogin: adminLogin
  }
}

output sqlServerFqdn string = db.outputs.sqlServerFqdn
output databaseName string = db.outputs.databaseName
