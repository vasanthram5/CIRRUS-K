output "resource_group_name" {
  value = azurerm_resource_group.cirrus.name
}

output "cluster_name" {
  value = azurerm_kubernetes_cluster.cirrus.name
}

output "cluster_fqdn" {
  value = azurerm_kubernetes_cluster.cirrus.fqdn
}

output "kubeconfig_command" {
  value = "az aks get-credentials --resource-group ${azurerm_resource_group.cirrus.name} --name ${azurerm_kubernetes_cluster.cirrus.name}"
}

