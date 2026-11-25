// Demo Concierge: resources (resource-group scope). azd deploys it through infra/main.bicep; without azd,
// scripts/up.sh runs: az deployment group create -g <rg> -f infra/resources.bicep ...
// What Bicep can't do (scripts/up.sh does it): OAuth consent, sandboxes (data plane),
// trigger configs (need sandbox IDs), `aca sandboxgroup connector add`.
targetScope = 'resourceGroup'

@description('Region for sandbox group + connector namespace (must support both).')
param location string = resourceGroup().location
@description('Region for the Foundry account (must offer the Claude model, Hosted on Azure).')
param foundryLocation string = 'swedencentral'
@description('Short name used in every resource name.')
param prefix string = 'demo-concierge'
@description('Object ID of the human operator (gets data-plane + model-invoke roles for spikes).')
param operatorPrincipalId string
@description('Connector connections to create (consent happens afterwards, by a human).')
param connections array = [
  { name: 'dc-forms', connectorName: 'microsoftforms' }
  { name: 'dc-teams', connectorName: 'teams' }
  { name: 'dc-o365', connectorName: 'office365' }
]
@description('Deploy the Claude model (needs Marketplace attestation values below).')
param deployClaude bool = true
param claudeModel string = 'claude-opus-5-5'
@description('Model version: 2 = Hosted on Azure, 1 = Hosted on Anthropic.')
param claudeModelVersion string = '2'
param claudeCapacity int = 25
@description('Marketplace attestation: the real legal organization using Claude.')
param claudeOrganizationName string = ''
param claudeCountryCode string = ''
param claudeIndustry string = 'technology'

var tags = { project: 'demo-concierge' }

module connector 'modules/connector.bicep' = {
  name: 'connector'
  params: { location: location, name: 'cn-${prefix}', tags: tags, connections: connections }
}

module sandbox 'modules/sandbox.bicep' = {
  name: 'sandbox'
  params: {
    location: location
    name: 'sg-${prefix}'
    tags: tags
    operatorPrincipalId: operatorPrincipalId
    gatewayPrincipalId: connector.outputs.principalId
  }
}

module foundry 'modules/foundry.bicep' = {
  name: 'foundry'
  params: {
    location: foundryLocation
    name: 'fdy-${prefix}-${take(uniqueString(resourceGroup().id), 5)}'
    tags: tags
    deployClaude: deployClaude && !empty(claudeOrganizationName) && !empty(claudeCountryCode)
    model: claudeModel
    modelVersion: claudeModelVersion
    capacity: claudeCapacity
    organizationName: claudeOrganizationName
    countryCode: claudeCountryCode
    industry: claudeIndustry
    invokerPrincipalIds: [ sandbox.outputs.principalId ]
    operatorPrincipalId: operatorPrincipalId
  }
}

// Each connection is usable only by its creator until granted:
//  gateway MI -> triggers can subscribe; sandbox-group MI -> runtime-URL calls from sandboxes.
module acls 'modules/connection-acls.bicep' = {
  name: 'connection-acls'
  params: {
    location: location
    namespaceName: connector.outputs.name
    connectionNames: [for c in connections: c.name]
    gatewayPrincipalId: connector.outputs.principalId
    sandboxGroupPrincipalId: sandbox.outputs.principalId
    tenantId: tenant().tenantId
  }
}

output namespaceName string = connector.outputs.name
output namespaceId string = connector.outputs.id
output gatewayPrincipalId string = connector.outputs.principalId
output sandboxGroupName string = sandbox.outputs.name
output sandboxGroupPrincipalId string = sandbox.outputs.principalId
output foundryAccountName string = foundry.outputs.accountName
output claudeBaseUrl string = foundry.outputs.claudeBaseUrl
output claudeDeploymentName string = foundry.outputs.deploymentName
