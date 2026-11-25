// Sandbox group + system MI + least-privilege data-plane roles (scoped to this group only).
param location string
param name string
param tags object
param operatorPrincipalId string
@description('Connector namespace MI: needs Data Owner only for ShellCommand/ExecuteCommand callbacks.')
param gatewayPrincipalId string

var dataOwnerRoleId = 'c24cf47c-5077-412d-a19c-45202126392c' // Container Apps SandboxGroup Data Owner

// ARM *preflight validation* of Microsoft.App/sandboxGroups fails inside a template deployment
// (2026-11-22, both 2026-02-01-preview and 2026-07-01), while a direct PUT succeeds. So
// scripts/up.sh PUTs the group (location, tags, SystemAssigned MI) first and Bicep only
// references it. See docs/FINDINGS.md §Phase 1.
#disable-next-line no-unused-params
param _location string = location
#disable-next-line no-unused-params
param _tags object = tags

#disable-next-line BCP081
resource sg 'Microsoft.App/sandboxGroups@2026-02-01-preview' existing = {
  name: name
}

resource operatorOwner 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(sg.id, operatorPrincipalId, dataOwnerRoleId)
  scope: sg
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', dataOwnerRoleId)
    principalId: operatorPrincipalId
    principalType: 'User'
  }
}

// The orchestrator sandbox creates builder sandboxes with the group MI (spike S4).
resource selfOwner 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(sg.id, 'self', dataOwnerRoleId)
  scope: sg
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', dataOwnerRoleId)
    principalId: sg.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// Connector namespace MI → ShellCommand/ExecuteCommand trigger callbacks (kept for spike S1 comparisons).
resource gatewayOwner 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(sg.id, gatewayPrincipalId, dataOwnerRoleId)
  scope: sg
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', dataOwnerRoleId)
    principalId: gatewayPrincipalId
    principalType: 'ServicePrincipal'
  }
}

output name string = sg.name
output id string = sg.id
output principalId string = sg.identity.principalId
