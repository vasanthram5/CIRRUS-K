# Deployment guide

## Native development

Use the SQLite defaults and launch `cirrus api` plus one or more `cirrus worker` processes. Workers reserve aggregate CPU, memory, and concurrency capacity in the same DB. This mode is suitable for local synthetic demonstrations.

## Compose

Compose starts PostgreSQL, MinIO, API, and two local workers. Secret values are injected through `.env`; the example values are only for a local laptop. Persisted state is in named volumes.

## Kubernetes

Apply namespace, secrets, config, PostgreSQL, MinIO, API, controller RBAC, controller, and HPA. The controller creates a Job per scheduled task; it needs `get/list/create` on Jobs within the namespace and read access to Node metadata. The Jobs receive only DB/object-store Secret keys and config. Nodes must have enough allocatable resources and optional `cirrus-k.io/tools` labels.

For an actual cloud deployment, prefer managed PostgreSQL and object storage, configure TLS/private networking and appropriate workload identity, set explicit image digests, and review AKS quotas/cost. `infrastructure/terraform` provisions a network and AKS cluster only; the user must configure databases, storage, registry access, and application secrets.

## Terraform / Ansible

Terraform requires authenticated Azure CLI or supported Azure environment credentials and permissions to create a resource group, network, subnet, AKS cluster, and managed node resources. Ansible targets Ubuntu hosts with SSH and sudo and uses Vault for database/object secrets. Review all variable and privilege scopes before applying.

