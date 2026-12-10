resource "azurerm_resource_group" "cirrus" {
  name     = "${var.project_name}-rg"
  location = var.location
  tags     = var.tags
}

resource "azurerm_virtual_network" "cirrus" {
  name                = "${var.project_name}-vnet"
  address_space       = ["10.40.0.0/16"]
  location            = azurerm_resource_group.cirrus.location
  resource_group_name = azurerm_resource_group.cirrus.name
  tags                = var.tags
}

resource "azurerm_subnet" "aks" {
  name                 = "aks"
  resource_group_name  = azurerm_resource_group.cirrus.name
  virtual_network_name = azurerm_virtual_network.cirrus.name
  address_prefixes     = ["10.40.0.0/20"]
}

resource "azurerm_kubernetes_cluster" "cirrus" {
  name                = "${var.project_name}-aks"
  location            = azurerm_resource_group.cirrus.location
  resource_group_name = azurerm_resource_group.cirrus.name
  dns_prefix          = var.project_name
  kubernetes_version  = var.kubernetes_version
  sku_tier            = "Free"
  node_resource_group = "${var.project_name}-nodes-rg"

  default_node_pool {
    name                 = "system"
    vm_size              = var.node_vm_size
    node_count           = var.node_count
    min_count            = var.node_min_count
    max_count            = var.node_max_count
    auto_scaling_enabled = true
    vnet_subnet_id        = azurerm_subnet.aks.id
    os_disk_size_gb       = 64
    type                  = "VirtualMachineScaleSets"
    tags                  = var.tags
  }

  identity {
    type = "SystemAssigned"
  }

  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
    load_balancer_sku   = "standard"
    outbound_type       = "loadBalancer"
  }

  role_based_access_control_enabled = true
  tags                              = var.tags
}

