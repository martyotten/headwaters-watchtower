// All Watchtower resources, deployed into rg-watchtower by main.bicep.

param location string
param prefix string
param siteUrls array
param ownerEmail string
@secure()
param anthropicApiKey string
param availabilityLocations array
param availabilityFrequencySeconds int
param dailyCapGb string
param monthlyBudgetUsd int
param budgetStartDate string
param monthlyClaudeBudgetUsd int
param recordsSqlServer string
param recordsSqlDatabase string

var suffix = uniqueString(resourceGroup().id)
var functionAppName = '${prefix}-func-${suffix}'
var roles = {
  storageBlobDataOwner: 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'
  keyVaultSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  logAnalyticsReader: '73c42c96-874c-492b-b04d-ab87d138a893'
  costManagementReader: '72fafb9e-0641-4937-9268-a91bfd8191a3'
}

// ---------- identity ----------
// One user-assigned identity for every Function. It can read telemetry and cost, read the two
// secrets, and use its own host storage. It cannot change any resource.
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${prefix}-id'
  location: location
}

// ---------- telemetry ----------
resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${prefix}-logs'
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
    workspaceCapping: { dailyQuotaGb: json(dailyCapGb) }
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: '${prefix}-appi'
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logs.id
    IngestionMode: 'LogAnalytics'
    RetentionInDays: 30
  }
}

// ---------- function host storage ----------
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: take('${prefix}st${suffix}', 24)
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    minimumTlsVersion: 'TLS1_2'
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource deployments 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'deployments'
}

// ---------- secrets ----------
resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: take('${prefix}-kv-${suffix}', 24)
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
  }
}

resource anthropicSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: vault
  name: 'anthropic-api-key'
  properties: { value: anthropicApiKey }
}

// ---------- email (Azure Communication Services, Azure-managed sender domain) ----------
resource emailService 'Microsoft.Communication/emailServices@2023-04-01' = {
  name: '${prefix}-email-${suffix}'
  location: 'global'
  properties: { dataLocation: 'United States' }
}

resource emailDomain 'Microsoft.Communication/emailServices/domains@2023-04-01' = {
  parent: emailService
  name: 'AzureManagedDomain'
  location: 'global'
  properties: {
    domainManagement: 'AzureManaged'
    userEngagementTracking: 'Disabled'
  }
}

resource acs 'Microsoft.Communication/communicationServices@2023-04-01' = {
  name: '${prefix}-acs-${suffix}'
  location: 'global'
  properties: {
    dataLocation: 'United States'
    linkedDomains: [emailDomain.id]
  }
}

resource acsSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: vault
  name: 'acs-connection-string'
  properties: { value: acs.listKeys().primaryConnectionString }
}

var digestSender = 'DoNotReply@${emailDomain.properties.mailFromSenderDomain}'

// ---------- Functions (Flex Consumption: pay per execution, generous monthly free grant) ----------
resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: '${prefix}-plan'
  location: location
  kind: 'functionapp'
  sku: { name: 'FC1', tier: 'FlexConsumption' }
  properties: { reserved: true }
}

resource functionApp 'Microsoft.Web/sites@2024-04-01' = {
  name: functionAppName
  location: location
  kind: 'functionapp,linux'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${identity.id}': {} }
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    keyVaultReferenceIdentity: identity.id
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storage.properties.primaryEndpoints.blob}deployments'
          authentication: { type: 'UserAssignedIdentity', userAssignedIdentityResourceId: identity.id }
        }
      }
      scaleAndConcurrency: { maximumInstanceCount: 40, instanceMemoryMB: 512 }
      runtime: { name: 'python', version: '3.12' }
    }
    siteConfig: {
      minTlsVersion: '1.2'
      appSettings: [
        { name: 'AzureWebJobsStorage__accountName', value: storage.name }
        { name: 'AzureWebJobsStorage__credential', value: 'managedidentity' }
        { name: 'AzureWebJobsStorage__clientId', value: identity.properties.clientId }
        { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
        { name: 'WATCHTOWER_PAUSED', value: 'false' }
        { name: 'SITE_URLS', value: join(siteUrls, ',') }
        { name: 'LOG_ANALYTICS_WORKSPACE_ID', value: logs.properties.customerId }
        { name: 'COST_SCOPE', value: resourceGroup().id }
        { name: 'RECORDS_SQL_SERVER', value: recordsSqlServer }
        { name: 'RECORDS_SQL_DATABASE', value: recordsSqlDatabase }
        { name: 'DIGEST_TO', value: ownerEmail }
        { name: 'DIGEST_FROM', value: digestSender }
        { name: 'MONTHLY_CLAUDE_BUDGET_USD', value: string(monthlyClaudeBudgetUsd) }
        { name: 'ANTHROPIC_API_KEY', value: '@Microsoft.KeyVault(SecretUri=${anthropicSecret.properties.secretUri})' }
        { name: 'ACS_CONNECTION_STRING', value: '@Microsoft.KeyVault(SecretUri=${acsSecret.properties.secretUri})' }
      ]
    }
  }
}

// ---------- role assignments (least privilege, all read-only except its own host storage) ----------
resource hostStorageRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, identity.id, roles.storageBlobDataOwner)
  scope: storage
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataOwner)
  }
}

resource secretsRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(vault.id, identity.id, roles.keyVaultSecretsUser)
  scope: vault
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultSecretsUser)
  }
}

resource logsReaderRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(logs.id, identity.id, roles.logAnalyticsReader)
  scope: logs
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.logAnalyticsReader)
  }
}

resource costReaderRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(resourceGroup().id, identity.id, roles.costManagementReader)
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.costManagementReader)
  }
}

// ---------- managed availability tests (one per URL) ----------
resource webTests 'Microsoft.Insights/webtests@2022-06-15' = [
  for (url, i) in siteUrls: {
    name: '${prefix}-avail-${i}'
    location: location
    kind: 'standard'
    tags: { 'hidden-link:${appInsights.id}': 'Resource' }
    properties: {
      SyntheticMonitorId: '${prefix}-avail-${i}'
      Name: 'avail ${replace(replace(url, 'https://', ''), 'http://', '')}'
      Kind: 'standard'
      Enabled: true
      Frequency: availabilityFrequencySeconds
      Timeout: 30
      RetryEnabled: true
      Locations: [for loc in availabilityLocations: { Id: loc }]
      Request: { RequestUrl: url, HttpVerb: 'GET', ParseDependentRequests: false }
      ValidationRules: {
        ExpectedHttpStatusCode: 200
        SSLCheck: startsWith(url, 'https://')
        SSLCertRemainingLifetimeCheck: startsWith(url, 'https://') ? 14 : null
      }
    }
  }
]

// ---------- alerts ----------
resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: '${prefix}-owner'
  location: 'global'
  properties: {
    groupShortName: 'watchtower'
    enabled: true
    emailReceivers: [{ name: 'owner', emailAddress: ownerEmail, useCommonAlertSchema: true }]
  }
}

var alerts = [
  {
    name: 'site-down'
    displayName: 'Headwaters site is failing checks'
    severity: 1
    frequency: 'PT15M'
    window: 'PT15M'
    threshold: 2
    autoMitigate: true
    query: 'availabilityResults | where success == false'
  }
  {
    name: 'expiry-soon'
    displayName: 'Certificate or domain expires within 21 days'
    severity: 2
    frequency: 'P1D'
    window: 'P2D'
    threshold: 1
    autoMitigate: false // Azure refuses auto-resolve on rules evaluated once a day
    query: 'customMetrics | where name in ("ssl_days_left", "domain_days_left") | summarize arg_max(timestamp, value) by name, target = tostring(customDimensions.target) | where value < 21'
  }
  {
    name: 'watchtower-failing'
    displayName: 'Watchtower Functions are failing'
    severity: 3
    frequency: 'PT1H'
    window: 'PT1H'
    threshold: 3
    autoMitigate: true
    query: 'requests | where success == false and cloud_RoleName =~ "${functionAppName}"'
  }
]

resource alertRules 'Microsoft.Insights/scheduledQueryRules@2023-12-01' = [
  for a in alerts: {
    name: '${prefix}-${a.name}'
    location: location
    properties: {
      displayName: a.displayName
      severity: a.severity
      enabled: true
      evaluationFrequency: a.frequency
      windowSize: a.window
      scopes: [appInsights.id]
      autoMitigate: a.autoMitigate
      criteria: {
        allOf: [
          {
            query: a.query
            timeAggregation: 'Count'
            operator: 'GreaterThanOrEqual'
            threshold: a.threshold
            failingPeriods: { numberOfEvaluationPeriods: 1, minFailingPeriodsToAlert: 1 }
          }
        ]
      }
      actions: { actionGroups: [actionGroup.id] }
    }
  }
]

// ---------- dashboard (Azure Workbook, free) ----------
// The layout lives in infra/workbook.json. Edit it in the portal, then use "Advanced editor" to copy the JSON back.
resource workbook 'Microsoft.Insights/workbooks@2023-06-01' = {
  name: guid(resourceGroup().id, 'watchtower-workbook')
  location: location
  kind: 'shared'
  properties: {
    displayName: 'Headwaters Watchtower'
    category: 'workbook'
    sourceId: appInsights.id
    serializedData: loadTextContent('../workbook.json')
  }
}

// ---------- budget ----------
resource budget 'Microsoft.Consumption/budgets@2023-11-01' = {
  name: '${prefix}-monthly'
  properties: {
    category: 'Cost'
    amount: monthlyBudgetUsd
    timeGrain: 'Monthly'
    timePeriod: { startDate: budgetStartDate }
    notifications: {
      actual50: { enabled: true, operator: 'GreaterThan', threshold: 50, thresholdType: 'Actual', contactEmails: [ownerEmail] }
      actual80: { enabled: true, operator: 'GreaterThan', threshold: 80, thresholdType: 'Actual', contactEmails: [ownerEmail] }
      forecast100: { enabled: true, operator: 'GreaterThan', threshold: 100, thresholdType: 'Forecasted', contactEmails: [ownerEmail] }
    }
  }
}

output functionAppName string = functionApp.name
output identityPrincipalId string = identity.properties.principalId
output appInsightsConnectionString string = appInsights.properties.ConnectionString
output digestSender string = digestSender
output dashboardUrl string = 'https://portal.azure.com/#@${subscription().tenantId}/resource${workbook.id}/workbook'
