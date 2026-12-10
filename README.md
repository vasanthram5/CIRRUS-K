# CIRRUS-K

## Fast local start (Windows)

## Quickest Windows launch

For the local browser demo, Docker and WSL are **not required**. Install Python 3.11+, open this folder in VS Code, and double-click `start.bat`. The dashboard opens at `http://127.0.0.1:8000`. The local API starts its configured worker processes automatically. Use `http://127.0.0.1:8000/docs` for the API interface.

Docker Compose and Kubernetes sections below are optional deployment paths only.


No Docker, WSL, Redis, PostgreSQL, Kubernetes, or container runtime is required.

```powershell
cd C:\path\to\CIRRUS-K
python -m pip install -e .
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. For interactive API documentation, open <http://127.0.0.1:8000/docs>.

Alternatively, run [start.bat](start.bat) from Windows Explorer or a terminal. It verifies Python and package dependencies, starts the application, and opens the dashboard in Chrome or the default browser.

**CIRRUS-K** is a runnable, cloud-native scheduling and execution platform for semiconductor simulation workflows. It provides a FastAPI control plane, persistent DAGs, worker agents, constraint-aware placement, simulated floating licenses, SHA-256 artifact reuse, optional MinIO storage, and a Kubernetes Job controller.

The local synthetic workflow is self-contained: SQLite, Python 3.11+, and the included worker runtime are enough. Docker Compose adds PostgreSQL and MinIO; Kubernetes execution uses actual per-task Jobs. ngspice and openEMS are optional workload adapters, not prerequisites.

## What it does

- Accepts batches of candidates and expands each into `screen → circuit → EM → extraction → evaluation` tasks.
- Persists batches, candidates, task/dependency state, workers, simulated license leases, artifacts, attempts, scheduling decisions, and system events.
- Implements FIFO, Round Robin, and CARS (a documented best-fit/reliability heuristic).
- Reserves worker CPU, memory, concurrency, tool capabilities, and license tokens before dispatch.
- Executes tasks concurrently in worker processes; retries transient failures with bounded exponential backoff and recovers work after stale heartbeats.
- Hashes JSON outputs and reuses matching successful artifacts; can optionally prune candidates after screening with an explicit reason.
- Exposes OpenAPI docs, Prometheus metrics, a Grafana dashboard, Docker Compose, Kubernetes Jobs, Terraform (Azure AKS), and Ansible worker-host scaffolding.

## Architecture

```mermaid
flowchart LR
  Client --> API[FastAPI control plane]
  API --> DB[(SQLite / PostgreSQL)]
  API --> DAG[DAG + batch state]
  DAG --> S[Scheduler: FIFO / RR / CARS]
  S -->|local| W[Python worker agents]
  S -->|Kubernetes| K[Kubernetes Job controller]
  K --> J[One Kubernetes Job per task]
  W --> L[Simulated license leases]
  J --> L
  W --> A[Artifact store]
  J --> A
  A --> O[(Local files / MinIO)]
  API --> P[Prometheus]
  P --> G[Grafana]
```

In Kubernetes mode, the controller registers schedulable nodes as workers, CARS assigns application tasks, and a Job is pinned to the selected node with matching resource requests/limits. CIRRUS-K does not replace kube-scheduler.

## Requirements

- Python 3.11+ for the local path.
- Windows PowerShell, macOS, or Linux.
- Docker Desktop with WSL2 for Compose; kind and kubectl for local Kubernetes.
- Optional native ngspice/openEMS installations for those adapters.

## Local Python setup (Windows PowerShell)

From the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

The checked-in example uses local-only demo credentials for Compose. Change them before exposing any service. For native Python, `.env` defaults to a local SQLite database and local `artifacts` directory.

Start the API in one terminal:

```powershell
.\.venv\Scripts\Activate.ps1
cirrus api --host 127.0.0.1 --port 8000
```

Start two local workers in a second terminal:

```powershell
.\.venv\Scripts\Activate.ps1
cirrus worker --count 2 --cpu 2 --memory-mb 4096 --concurrency 2
```

Open interactive API documentation at <http://127.0.0.1:8000/docs>. Submit a deterministic synthetic batch from PowerShell:

```powershell
$body = @{
  name = "rc-screening"
  scheduler = "cars"
  pruning_enabled = $false
  synthetic_duration_seconds = 0.05
  candidates = @(
    @{ name = "candidate-a"; parameters = @{ resistance_ohm = 1000; capacitance_f = 0.000001 } },
    @{ name = "candidate-b"; parameters = @{ resistance_ohm = 2200; capacitance_f = 0.00000047 } }
  )
} | ConvertTo-Json -Depth 10
$batch = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/batches `
  -ContentType "application/json" -Body $body
$batch.id
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/batches/$($batch.id)"
```

The response includes the five-task DAG per candidate. Poll the batch endpoint until task states are terminal. Other useful requests:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/workers
Invoke-RestMethod http://127.0.0.1:8000/api/v1/licenses
Invoke-RestMethod http://127.0.0.1:8000/api/v1/scheduler/decisions
Invoke-RestMethod http://127.0.0.1:8000/api/v1/events
Invoke-RestMethod http://127.0.0.1:8000/api/v1/metrics
Invoke-WebRequest http://127.0.0.1:8000/metrics
```

Set `CIRRUS_API_TOKEN` to enable bearer-token or `X-API-Key` authentication on `/api/*`; `/health` remains unauthenticated. Do not use the example Compose credentials or an empty API token on an untrusted network.

## Docker Compose

Copy `.env.example` to `.env`, update the local-only PostgreSQL/MinIO demo credentials, then:

```powershell
docker compose up --build
docker compose ps
```

The API is at `http://localhost:8000`, and MinIO's console is at `http://localhost:9001`. API and worker containers share PostgreSQL state and use MinIO for content-addressed artifacts. To stop:

```powershell
docker compose down
```

To delete local persistent data as well:

```powershell
docker compose down -v
```

Redis is optional; start the included Redis Streams service with `docker compose --profile redis up --build`. `app.queue.RedisStreams` is an optional event transport utility; the SQLite/PostgreSQL task state remains authoritative.

For Prometheus/Grafana, use the example Compose overlay:

```powershell
docker compose -f docker-compose.yml -f docker-compose.override.yml.example --profile monitoring up --build
```

Prometheus is on port 9090 and Grafana on port 3000. The provisioned dashboard reads actual API Prometheus samples; it does not include fabricated historical values.

## Kubernetes with kind

Prerequisites: Docker Desktop, `kind`, `kubectl`, and a locally built image. Create the cluster and build/load the image:

```powershell
kind create cluster --name cirrus
docker build -t cirrus-k:local .
kind load docker-image cirrus-k:local --name cirrus
```

For the local kind example, replace the image reference in `api.yaml` and `controller.yaml` with `cirrus-k:local` (and the controller `--image` argument likewise). Create namespace and runtime secrets using PowerShell values rather than committing a populated Secret:

```powershell
kubectl apply -f infrastructure/kubernetes/namespace.yaml
$env:DB_USER = "cirrus"
$env:DB_PASSWORD = [guid]::NewGuid().ToString("N")
$env:MINIO_USER = "cirrus-local"
$env:MINIO_PASSWORD = [guid]::NewGuid().ToString("N") + "Aa1!"
$env:API_TOKEN = [guid]::NewGuid().ToString("N")
$encodedPassword = [uri]::EscapeDataString($env:DB_PASSWORD)
$databaseUrl = "postgresql+psycopg://$($env:DB_USER):$encodedPassword@postgres:5432/cirrus"
kubectl -n cirrus-k create secret generic cirrus-db `
  --from-literal=username=$env:DB_USER --from-literal=password=$env:DB_PASSWORD
kubectl -n cirrus-k create secret generic cirrus-secrets `
  --from-literal=database-url=$databaseUrl --from-literal=api-token=$env:API_TOKEN `
  --from-literal=object-access-key=$env:MINIO_USER --from-literal=object-secret-key=$env:MINIO_PASSWORD
```

Apply the remaining resources and wait:

```powershell
Get-ChildItem infrastructure/kubernetes -Filter *.yaml |
  Where-Object { $_.Name -ne "namespace.yaml" } |
  ForEach-Object { kubectl apply -f $_.FullName }
kubectl -n cirrus-k rollout status statefulset/postgres
kubectl -n cirrus-k rollout status statefulset/minio
kubectl -n cirrus-k rollout status deployment/cirrus-api
kubectl -n cirrus-k rollout status deployment/cirrus-controller
kubectl -n cirrus-k port-forward service/cirrus-api 8000:8000
```

Submit the same API request as the local setup. The controller places each execution in an actual Kubernetes Job. Jobs use node resource requests/limits and `kubernetes.io/hostname` placement from scheduler decisions. Nodes advertise tools with label `cirrus-k.io/tools=synthetic,ngspice`; otherwise they advertise the synthetic adapter only. Inspect with:

```powershell
kubectl -n cirrus-k get jobs,pods
kubectl -n cirrus-k logs deployment/cirrus-controller
```

The MinIO and PostgreSQL StatefulSets use persistent volumes. The default kind storage class supports single-node `ReadWriteOnce`; cloud clusters need an appropriate storage class. Replace demo images, secrets, storage settings, and the sample single-replica database/object store before production. RBAC grants the controller node discovery and namespaced Job create/list/get only.

## Terraform and Ansible

`infrastructure/terraform` is an Azure AKS network/cluster scaffold. It uses AzureRM 4.x and system-assigned identity; credentials come from Azure CLI/environment. Review costs and quota before applying:

```powershell
cd infrastructure/terraform
Copy-Item terraform.tfvars.example terraform.tfvars
az login
terraform init
terraform fmt -check
terraform validate
terraform plan
terraform apply
az aks get-credentials --resource-group cirrusk-demo-rg --name cirrusk-demo-aks
```

The AKS scaffold provisions networking and compute, not a managed PostgreSQL database or object store. Configure those services and Kubernetes Secrets separately. Use an Azure identity with permissions to create resource groups, VNets/subnets, and AKS, plus required quota; no subscription or credentials are embedded in Terraform.

`infrastructure/ansible` installs Docker and a systemd-managed CIRRUS worker on Ubuntu hosts. Copy and edit the example inventory, provide database/object-store secrets with Ansible Vault, then:

```powershell
python -m pip install ansible
cd infrastructure/ansible
ansible-vault create group_vars/cirrus_workers/vault.yml
ansible-playbook site.yml --ask-vault-pass
```

The vault file should define `vault_cirrus_database_url` and, when needed, object-store credentials. Do not put secret values in inventory or source control.

## Optional simulation tools

- **ngspice:** `workloads/ngspice/rc_demo.cir`; install `ngspice` and submit a candidate with `parameters.adapters.circuit = "ngspice"`. The worker invokes the executable without a shell and captures output. The example Docker image does not bundle ngspice.
- **openEMS:** `workloads/openems/microstrip.py`; install openEMS and its Python modules and submit `parameters.adapters.em = "openems"`. The API restricts the configured script to `workloads/openems`; openEMS support is optional and environment-dependent.
- For all repeatable tests and demonstrations, use the default `synthetic` adapter.

## Tests and benchmarks

```powershell
python -m pip install -e ".[dev]"
ruff check app tests benchmarks
mypy app
pytest
python -m benchmarks.run --candidates 100 --seed 2026 --output benchmark-results/latest.json
```

The benchmark writes JSON and SVG from the current deterministic discrete-event simulation. Its Kubernetes comparison is explicitly a best-fit **proxy**, not a measurement of kube-scheduler or a live cluster. For real system timing, submit identical workloads to actual deployments and retain their API/Prometheus exports.

The checked-in `benchmark-results/latest.json` and `latest.svg` were generated by the command above during this build; they report only simulated workload results.

## Repository map

```text
app/
  adapters/       synthetic, ngspice, and openEMS adapters
  artifacts/      SHA-256 local/MinIO artifact store
  core/           configuration
  database/       SQLAlchemy sessions
  licensing/      floating-token leases
  models/         persistent schema
  orchestration/  Kubernetes Job controller
  queue/          optional Redis Streams client
  scheduler/      FIFO, Round Robin, CARS, readiness/recovery
  workflows/      DAG validation
  workers/        concurrent worker runtime
  main.py         FastAPI
  cli.py          cirrus CLI
infrastructure/
  ansible/        worker host role and playbook
  kubernetes/     API, database, MinIO, Job controller, and RBAC
  monitoring/     Prometheus and Grafana configuration
  terraform/      Azure AKS scaffold
migrations/       Alembic schema migration
benchmarks/       deterministic simulation and SVG/JSON output
tests/            unit and integration tests
docs/             architecture, API, operations and deployment guides
```

## Limitations and security notes

- License pools are simulated; no commercial EDA license server integration is claimed.
- SQLite is suitable for local/single-host demonstrations; use PostgreSQL for multi-process/cluster deployments. Redis Streams are optional and do not replace the database task ledger.
- The initial migration establishes the baseline schema. Automatic `create_all` is for convenient local setup; manage production schema changes with reviewed Alembic revisions.
- Kubernetes database and MinIO manifests are single-replica demonstration services, not highly available managed services. Configure managed PostgreSQL/object storage, backups, TLS/ingress, image scanning/signing, policies, and secret management for production.
- The API token is a simple shared bearer secret. Add an identity provider, TLS termination, rate limiting, network policy, and least-privilege credentials before public deployment.
- Worker subprocesses use argument arrays and timeouts; workload paths and payload sizes should still be constrained further for multi-tenant untrusted submissions.
- Kubernetes and optional EDA adapter paths require their external runtimes, permissions, storage classes, and compatible images. No cloud deployment is performed by CI.

## GitHub initialization

Create a GitHub repository, then from the repository root:

```powershell
git init
git add .
git commit -m "Build CIRRUS-K distributed scheduler"
git branch -M main
git remote add origin https://github.com/<OWNER>/CIRRUS-K.git
git push -u origin main
```

Configure cloud credentials only in protected GitHub environments if you later add an explicit deployment workflow.

