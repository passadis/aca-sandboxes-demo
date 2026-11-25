// Connector Namespace (Microsoft.Web/connectorGateways). No published Bicep types yet → BCP081 warnings are expected.
param location string
param name string
param tags object
param connections array

#disable-next-line BCP081
resource ns 'Microsoft.Web/connectorGateways@2026-05-01-preview' = {
  name: name
  location: location
  tags: tags
  identity: { type: 'SystemAssigned' }
}

#disable-next-line BCP081
resource conn 'Microsoft.Web/connectorGateways/connections@2026-05-01-preview' = [for c in connections: {
  parent: ns
  name: c.name
  location: location
  properties: { connectorName: c.connectorName }
}]

output name string = ns.name
output id string = ns.id
#disable-next-line BCP053
output principalId string = ns.identity.principalId
