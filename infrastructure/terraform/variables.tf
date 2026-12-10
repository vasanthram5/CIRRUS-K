variable "project_name" {
  description = "Short lowercase resource name prefix."
  type        = string
  default     = "cirrusk"
}

variable "location" {
  description = "Azure region for the cluster."
  type        = string
  default     = "eastus"
}

variable "node_vm_size" {
  description = "AKS node VM size."
  type        = string
  default     = "Standard_D4s_v5"
}

variable "node_count" {
  description = "Initial system node count."
  type        = number
  default     = 2
}

variable "node_min_count" {
  type    = number
  default = 2
}

variable "node_max_count" {
  type    = number
  default = 6
}

variable "kubernetes_version" {
  description = "Optional supported AKS Kubernetes version."
  type        = string
  default     = null
}

variable "tags" {
  type    = map(string)
  default = { application = "cirrus-k", managed_by = "terraform" }
}

