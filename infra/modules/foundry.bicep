// Foundry account + Claude deployment (Hosted on Azure) + keyless invoke roles.
// Shape follows the official starter kit: github.com/Azure-Samples/claude (infra-bicep/infra/foundry.bicep).
param location string
param name string
param tags object
param deployClaude bool
param model string
param modelVersion string
param capacity int
param organizationName string
param countryCode string
param industry string
param invokerPrincipalIds array
param operatorPrincipalId string

var cognitiveServicesUserRoleId = 'a97b65f3-24c7-4388-baec-2e87135dc908'

resource account 'Microsoft.CognitiveServices/accounts@2025-10-01-preview' = {
  name: name
  location: location
  tags: tags
  kind: 'AIServices'
  sku: { name: 'S0' }
  identity: { type: 'SystemAssigned' }
  properties: {
    customSubDomainName: name
    allowProjectManagement: true
    publicNetworkAccess: 'Enabled'
    disableLocalAuth: true // keyless only: Entra tokens; no API key exists to leak
  }
}

resource invokers 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for p in invokerPrincipalIds: {
  name: guid(account.id, p, cognitiveServicesUserRoleId)
  scope: account
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesUserRoleId)
    principalId: p
    principalType: 'ServicePrincipal'
  }
}]

resource operatorInvoker 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(account.id, operatorPrincipalId, cognitiveServicesUserRoleId)
  scope: account
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesUserRoleId)
    principalId: operatorPrincipalId
    principalType: 'User'
  }
}

resource claude 'Microsoft.CognitiveServices/accounts/deployments@2025-10-01-preview' = if (deployClaude) {
  parent: account
  name: model
  sku: { name: 'GlobalStandard', capacity: capacity }
  properties: {
    model: { format: 'Anthropic', name: model, version: modelVersion }
    modelProviderData: { organizationName: organizationName, countryCode: countryCode, industry: industry }
    versionUpgradeOption: 'NoAutoUpgrade'
    raiPolicyName: 'Microsoft.DefaultV2'
  }
  dependsOn: [ invokers, operatorInvoker ]
}

output accountName string = account.name
output claudeBaseUrl string = 'https://${account.name}.services.ai.azure.com/anthropic'
output deploymentName string = deployClaude ? model : ''
