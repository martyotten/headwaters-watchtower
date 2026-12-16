// Headwaters Watchtower: everything lives in one resource group, so teardown is one delete.
// Deploy: scripts/deploy.sh (first time) or the GitHub Actions workflow (after OIDC is set up).

targetScope = 'subscription'

@description('Azure region for Watchtower resources.')
param location string = 'centralus'

@description('Resource group that holds every Watchtower resource. Never put the site itself in here.')
param rgName string = 'rg-watchtower'

@description('Short prefix for resource names (lowercase letters and digits).')
param prefix string = 'wt'

@description('Public URLs to monitor, for example ["https://www.example.com"].')
param siteUrls array

@description('Receives alerts, budget warnings and the daily digest. Supplied at deploy time, never committed.')
param ownerEmail string

@secure()
@description('Anthropic Console API key for the daily digest. Stored in Key Vault.')
param anthropicApiKey string

@description('Managed availability test regions (location ids). Each region-run is billed, so keep this short.')
param availabilityLocations array = [
  'us-il-ch1-azr' // North Central US
  'us-tx-sn1-azr' // South Central US
]

@description('Seconds between managed availability test runs: 300, 600 or 900.')
@allowed([300, 600, 900])
param availabilityFrequencySeconds int = 900

@description('Log Analytics daily ingestion cap in GB. Data past the cap is dropped until the next day.')
param dailyCapGb string = '0.15'

@description('Monthly budget for the Watchtower resource group, in USD.')
param monthlyBudgetUsd int = 10
param budgetStartDate string = '${utcNow('yyyy-MM')}-01'

@description('Monthly cap the digest enforces on its own Claude spend, in USD.')
param monthlyClaudeBudgetUsd int = 2

@description('Optional: resource id of the storage account that holds the records. Empty skips the records scan.')
param recordsStorageAccountId string = ''

@description('Comma-separated containers to scan in the records storage account.')
param recordsContainers string = ''

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: rgName
  location: location
  tags: { project: 'headwaters-watchtower' }
}

module watchtower 'modules/watchtower.bicep' = {
  name: 'watchtower'
  scope: rg
  params: {
    location: location
    prefix: prefix
    siteUrls: siteUrls
    ownerEmail: ownerEmail
    anthropicApiKey: anthropicApiKey
    availabilityLocations: availabilityLocations
    availabilityFrequencySeconds: availabilityFrequencySeconds
    dailyCapGb: dailyCapGb
    monthlyBudgetUsd: monthlyBudgetUsd
    budgetStartDate: budgetStartDate
    monthlyClaudeBudgetUsd: monthlyClaudeBudgetUsd
    recordsAccountUrl: empty(recordsStorageAccountId)
      ? ''
      : 'https://${last(split(recordsStorageAccountId, '/'))}.blob.${environment().suffixes.storage}'
    recordsContainers: recordsContainers
  }
}

// Read-only access to the records, granted where the records live (outside rg-watchtower).
module recordsReader 'modules/records-reader.bicep' = if (!empty(recordsStorageAccountId)) {
  name: 'watchtower-records-reader'
  scope: resourceGroup(split(recordsStorageAccountId, '/')[2], split(recordsStorageAccountId, '/')[4])
  params: {
    storageAccountName: last(split(recordsStorageAccountId, '/'))
    principalId: watchtower.outputs.identityPrincipalId
  }
}

output resourceGroup string = rg.name
output functionAppName string = watchtower.outputs.functionAppName
output appInsightsConnectionString string = watchtower.outputs.appInsightsConnectionString
output digestSender string = watchtower.outputs.digestSender
output dashboardUrl string = watchtower.outputs.dashboardUrl
