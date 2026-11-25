// Demo Concierge: azd entry point (subscription scope). Creates the resource group and deploys resources.bicep.
// What Bicep can't do runs in hooks/: the sandbox group (ARM preflight rejects the type, see docs/FINDINGS.md),
// OAuth consent (human), connection attach, pack snapshot (data plane), orchestrator sandbox, Forms trigger.
targetScope = 'subscription'

@minLength(1)
@maxLength(20)
@description('azd environment name; used in every resource name.')
param environmentName string

@description('Region for the sandbox group and the Connector Namespace (must support both).')
@allowed([
  'australiaeast', 'brazilsouth', 'canadacentral', 'centralus', 'eastasia', 'eastus2', 'francecentral'
  'germanywestcentral', 'japaneast', 'koreacentral', 'mexicocentral', 'northcentralus', 'northeurope'
  'norwayeast', 'polandcentral', 'southafricanorth', 'southeastasia', 'southindia', 'spaincentral'
  'swedencentral', 'switzerlandnorth', 'uksouth', 'westcentralus', 'westus', 'westus2', 'westus3'
])
@metadata({ azd: { type: 'location' } })
param location string

@description('Region for the Foundry account (must offer Claude, Hosted on Azure).')
param foundryLocation string = 'swedencentral'

@description('Object ID of the deploying user (azd sets AZURE_PRINCIPAL_ID): operator roles and default approver.')
param principalId string

@description('Azure Marketplace attestation for Claude: your legal organization name and 2-letter country code.')
param claudeOrganizationName string
param claudeCountryCode string
param claudeIndustry string = 'technology'

var tags = { project: 'demo-concierge', 'azd-env-name': environmentName }

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: 'rg-${environmentName}'
  location: location
  tags: tags
}

module resources 'resources.bicep' = {
  name: 'resources'
  scope: rg
  params: {
    location: location
    foundryLocation: foundryLocation
    prefix: environmentName
    operatorPrincipalId: principalId
    claudeOrganizationName: claudeOrganizationName
    claudeCountryCode: claudeCountryCode
    claudeIndustry: claudeIndustry
  }
}

// azd stores these in the environment; the hooks and scripts read them.
output AZURE_RESOURCE_GROUP string = rg.name
output RG string = rg.name
output SG string = resources.outputs.sandboxGroupName
output NS string = resources.outputs.namespaceName
output REGION string = location
output FOUNDRY_ACCOUNT_NAME string = resources.outputs.foundryAccountName
