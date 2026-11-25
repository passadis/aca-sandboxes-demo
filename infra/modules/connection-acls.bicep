param location string
param namespaceName string
param connectionNames array
param gatewayPrincipalId string
param sandboxGroupPrincipalId string
param tenantId string

#disable-next-line BCP081
resource gwAcl 'Microsoft.Web/connectorGateways/connections/accessPolicies@2026-05-01-preview' = [for c in connectionNames: {
  name: '${namespaceName}/${c}/gateway-acl'
  location: location
  properties: { principal: { type: 'ActiveDirectory', identity: { objectId: gatewayPrincipalId, tenantId: tenantId } } }
}]

#disable-next-line BCP081
resource sgAcl 'Microsoft.Web/connectorGateways/connections/accessPolicies@2026-05-01-preview' = [for c in connectionNames: {
  name: '${namespaceName}/${c}/sandbox-acl'
  location: location
  properties: { principal: { type: 'ActiveDirectory', identity: { objectId: sandboxGroupPrincipalId, tenantId: tenantId } } }
}]
