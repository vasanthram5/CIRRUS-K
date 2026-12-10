CIRRUS-K
Cloud-Native, Fault-Tolerant Resource Scheduling and Execution Platform for Semiconductor Simulation Workloads
CIRRUS-K is a resource-aware workflow scheduling and execution platform
designed to coordinate semiconductor simulation workloads across
heterogeneous compute workers. It provides a persistent control plane,
dependency-aware workflow orchestration, constraint-aware task
placement, concurrent worker execution, retry and recovery mechanisms,
and content-addressed artifact reuse.

The platform models a semiconductor design-evaluation pipeline as a
directed acyclic graph (DAG). Each candidate design is processed through
screening, circuit simulation, electromagnetic (EM) analysis,
extraction, and evaluation stages. CIRRUS-K coordinates these stages
while accounting for worker capacity, concurrency, tool capabilities,
and simulated floating-license availability.

The project includes a self-contained synthetic workload adapter for
repeatable functional demonstrations and optional adapters for external
engineering tools. Its architecture also includes integration points for
containerized and Kubernetes-based execution environments.
Project scope: CIRRUS-K demonstrates application-level scheduling
and orchestration for semiconductor simulation workflows. It does not
replace Kubernetes' native scheduler, provide commercial EDA
license-server integration, or claim production qualification for
multi-tenant untrusted workloads.

1. Problem Statement
Semiconductor simulation and design exploration involve multiple
dependent engineering tasks. A candidate design may require screening,
circuit-level analysis, electromagnetic simulation, parameter
extraction, and final evaluation. These stages have dependencies and
different resource requirements.

When multiple candidates are processed concurrently, execution systems
must coordinate:
- Task dependencies and execution order.
- Worker CPU, memory, and concurrency capacity.
- Tool-specific execution capabilities.
- Availability of floating-license tokens.
- Transient failures, worker interruptions, and stale worker state.
- Repeated computations and generated artifacts.
- Execution visibility, traceability, and recovery.
A basic queue or first-available-worker approach does not adequately
represent all these constraints. CIRRUS-K addresses this engineering
problem through a persistent workflow control plane and a
constraint-aware scheduling layer.
2. Objectives
The primary objectives are to:
1. Represent multi-stage semiconductor simulation pipelines as
   validated DAG workflows.
2. Persist workflow, task, dependency, worker, attempt, scheduling, and
   artifact state.
3. Schedule ready tasks using configurable scheduling policies.
4. Place tasks only when worker resource and capability constraints can
   be satisfied.
5. Coordinate simulated floating-license token leases.
6. Execute tasks concurrently through independent worker processes.
7. Recover eligible work after transient failures or stale worker
   heartbeats.
8. Apply bounded exponential-backoff retries.
9. Reuse successful outputs through SHA-256 content-addressed artifact
   identity.
10. Expose operational state and metrics through an API and monitoring
    integrations.
3. Key Capabilities
  Capability                          Description
  Workflow orchestration              Expands candidate batches into
dependency-aware task graphs.

  Persistent execution state          Stores batches, candidates, tasks,
dependencies, workers, attempts,
leases, artifacts, decisions, and
events.

  Scheduling policies                 Supports FIFO, Round Robin, and
CARS.

  Constraint-aware placement          Considers CPU, memory, concurrency,
tool capability, and license-token
availability.

  Concurrent execution                Runs tasks through worker
processes.

  Retry and recovery                  Retries transient failures with
bounded exponential backoff and
recovers eligible work after stale
heartbeats.

  Artifact reuse                      Uses SHA-256 hashes to identify and
reuse matching successful outputs.

  Candidate pruning                   Optionally prunes candidates after
screening with an explicit reason.

  Workload adapters                   Includes a deterministic synthetic
adapter and optional ngspice and
openEMS adapters.

  Observability                       Exposes system events, scheduler
decisions, worker state, and
Prometheus metrics.
Execution backends                  Includes an application-level
worker runtime and an optional
Kubernetes Job controller.
4. High-Level Technical Architecture
CIRRUS-K is organized around a control plane, a scheduling and
orchestration layer, worker execution agents, persistent state, and
artifact storage.
```mermaid
flowchart TB
    Client[Client / Engineering Workflow]
    API[FastAPI Control Plane]
    WF[Workflow Validation and DAG Builder]
    DB[(Persistent State Database)]
    SCHED[Scheduling Engine]
    LIC[Simulated License Manager]
    WORKERS[Worker Agents]
    ADAPTERS[Workload Adapters]
    ART[Artifact Store]
    OBS[Events and Prometheus Metrics]
    KCTRL[Optional Kubernetes Job Controller]
    K8S[Kubernetes Jobs and Nodes]

    Client --> API
    API --> WF
    API <--> DB
    WF --> DB
    DB --> SCHED
    SCHED <--> LIC
    SCHED --> WORKERS
    WORKERS --> ADAPTERS
    ADAPTERS --> ART
    WORKERS --> DB
    API --> OBS
    SCHED --> OBS
    WORKERS --> OBS
    SCHED -. optional cluster execution .-> KCTRL
    KCTRL --> K8S
```
4.1 Control Plane
The FastAPI application provides the external interface for submitting
candidate batches and inspecting platform state. It exposes API
operations for workflow submission, batch status, workers, license
availability, scheduling decisions, events, and metrics.

The control plane coordinates workflow creation and reads or updates
persistent application state. The API documentation is generated through
OpenAPI.
4.2 Workflow and DAG Builder
A submitted batch contains candidate designs and their parameters.
CIRRUS-K expands each candidate into a five-stage workflow:
1. Screen -- initial candidate screening.
2. Circuit -- circuit-level analysis.
3. EM -- electromagnetic analysis.
4. Extraction -- extraction of required simulation outputs or
   parameters.
5. Evaluation -- final candidate evaluation.
The workflow is represented as a DAG so that dependencies determine task
readiness. A task becomes eligible for scheduling only after its
prerequisite tasks have reached the required successful state.
4.3 Scheduling Engine
The scheduling engine selects eligible tasks and assigns them to workers
that satisfy the task's execution constraints. It supports three
scheduling policies:
- FIFO (First In, First Out): prioritizes tasks according to queue
  arrival order.
- Round Robin: rotates scheduling preference across available
  workers to distribute assignments.
- CARS: a documented best-fit and reliability-oriented heuristic
  that evaluates placement feasibility against worker resources and
  capabilities.
CARS is an application-level scheduling heuristic. It is not presented
as a mathematically optimal scheduler or as a replacement for Kubernetes
kube-scheduler.
4.4 Constraint-Aware Placement
Before dispatch, CIRRUS-K evaluates whether a worker can satisfy the
task's requirements. Placement considers:
- Available CPU capacity.
- Available memory.
- Worker concurrency limits.
- Required workload or tool capabilities.
- Available simulated license tokens.
The scheduler reserves the relevant capacity and license lease before
dispatching work. This is intended to prevent tasks from being assigned
to workers that cannot satisfy their declared requirements.
4.5 Worker Runtime
Worker agents execute assigned tasks concurrently. They report worker
state and heartbeats so that the control plane can determine whether a
worker is active or stale.

The worker runtime invokes the selected workload adapter, records
execution attempts, and persists results and status transitions.
Transient failures can be retried using bounded exponential backoff.
Eligible work can be recovered when stale worker heartbeats indicate
that an execution agent is no longer healthy.
4.6 Workload Adapter Layer
CIRRUS-K separates workflow orchestration from the engineering tool used
to execute a task.
- Synthetic adapter: deterministic, self-contained workload used
  for repeatable functional testing and demonstrations.
- ngspice adapter: optional circuit simulation integration.
- openEMS adapter: optional electromagnetic simulation
  integration.
The external adapters require their respective native tools and
compatible runtime environments. They are not prerequisites for the
synthetic workflow.
4.7 Artifact Management
Task outputs are identified using SHA-256 content hashes. When a
matching successful artifact is available, CIRRUS-K can reuse it rather
than repeating equivalent work.

The local artifact store supports self-contained execution. Optional
object storage integration is provided through MinIO. Artifact identity
and reuse are distinct from workflow task identity: the hash identifies
content, while the task records the execution context and lifecycle.
4.8 Persistence Layer
The persistence layer stores the state required to coordinate workflow
execution and recovery, including:
- Batches and candidate designs.
- Tasks and dependency relationships.
- Worker registrations and heartbeat state.
- Simulated license leases.
- Artifacts and content hashes.
- Execution attempts and task outcomes.
- Scheduling decisions.
- System events.
SQLite is suitable for local and single-host demonstrations. PostgreSQL
is intended for multi-process or cluster-oriented deployments. The
database task state remains authoritative; optional Redis Streams
support does not replace the persistent task ledger.
4.9 Optional Kubernetes Execution
CIRRUS-K includes a Kubernetes Job controller integration. In Kubernetes
mode, the controller registers schedulable nodes as workers. CIRRUS-K's
application scheduler selects a worker and the controller creates a Job
with corresponding resource requests, limits, and node placement.

This is an application-level placement decision followed by Kubernetes
Job execution. CIRRUS-K does not replace kube-scheduler; Kubernetes
continues to perform native pod scheduling subject to the placement
constraints supplied by the controller.
5. Workflow Lifecycle
A typical candidate batch follows this lifecycle:
```mermaid
flowchart TD
    A[Batch Submission] --> B[Validate Candidate Input]
    B --> C[Build Candidate DAGs]
    C --> D[Persist Workflow and Tasks]
    D --> E[Identify Dependency-Ready Tasks]
    E --> F[Evaluate Scheduling Policy]
    F --> G{Feasible Worker and License?}
    G -- No --> E
    G -- Yes --> H[Reserve Resources and Lease]
    H --> I[Dispatch to Worker]
    I --> J[Execute Workload Adapter]
    J --> K{Execution Successful?}
    K -- Yes --> L[Persist Result and Artifact]
    K -- No --> M{Retry Eligible?}
    M -- Yes --> N[Backoff and Requeue]
    N --> E
    M -- No --> O[Record Terminal Failure]
    L --> P[Update Dependent Task Readiness]
    P --> Q{All Candidate Tasks Terminal?}
    Q -- No --> E
    Q -- Yes --> R[Complete Candidate / Batch]
    O --> Q
```
The workflow is state-driven. Dependency completion determines task
readiness, and the scheduler evaluates ready work against the current
worker and license state. Execution attempts and outcomes are persisted
to support traceability and recovery.
6. Scheduling Policies
6.1 FIFO
FIFO selects eligible work according to queue order. It provides a
simple baseline policy and is useful for comparing more resource-aware
approaches.
6.2 Round Robin
Round Robin rotates worker selection to distribute assignments. It
provides a straightforward distribution baseline, although rotation
alone does not guarantee optimal resource utilization when workers have
different capabilities or capacities.
6.3 CARS
CARS is CIRRUS-K's best-fit/reliability-oriented scheduling heuristic.
It evaluates task feasibility against worker resource availability,
concurrency, capabilities, and simulated license availability, then
prefers a suitable placement according to its implemented scoring and
selection logic.

CARS should be interpreted as a heuristic implemented in this project.
Its performance claims must be limited to the workloads and benchmark
methodology used; it is not evidence of universal superiority over
production cluster schedulers.
7. Resource and License Coordination
A task is dispatchable only when its declared execution constraints can
be met. The scheduling layer accounts for worker CPU, memory,
concurrency, required tool capabilities, and simulated license tokens.

The license manager models floating-license leases for scheduling
demonstrations. It does not connect to or validate entitlements against
commercial EDA license servers. Lease state is part of the platform's
persisted execution state.
8. Fault Handling and Recovery
CIRRUS-K includes mechanisms intended to handle common execution
interruptions:
- Worker heartbeats provide a basis for detecting stale worker state.
- Eligible work can be recovered after stale heartbeats.
- Transient task failures can be retried.
- Retry delays use bounded exponential backoff.
- Execution attempts and state transitions are persisted.
- Resource and license reservations are coordinated with dispatch.
These mechanisms improve resilience in the implemented runtime, but they
do not constitute a formal guarantee of exactly-once execution. External
side effects performed by workload adapters may require idempotency
controls of their own.
9. API and Observability
The FastAPI control plane exposes operations for submitting and
inspecting workflows and for observing scheduler and worker state.
  API resource                        Purpose
  POST /api/v1/batches              Submit a candidate batch and create
its workflows.

  GET /api/v1/batches/{id}          Inspect batch and task execution
state.

  GET /api/v1/workers               Inspect registered workers and
their reported state.

  GET /api/v1/licenses              Inspect simulated license-token
state.

  GET /api/v1/scheduler/decisions   Inspect scheduling decisions.

  GET /api/v1/events                Inspect recorded system events.

  GET /api/v1/metrics               Retrieve application metrics in API
form.

  /metrics                          Prometheus metrics endpoint.
/health                           Health endpoint.
OpenAPI documentation is generated by FastAPI. API authentication can be
enabled using the configured CIRRUS API token, supporting bearer-token
or X-API-Key authentication on /api/*. The health endpoint is
intentionally unauthenticated in the described configuration.

Observability data includes worker state, scheduling decisions, system
events, and Prometheus metrics. A provisioned Grafana dashboard can
visualize actual API metric samples; benchmark visualizations are
separate from live operational monitoring.
10. Technology Stack
  Layer                               Technology
  Application language                Python 3.11+

  API and control plane               FastAPI

  API schema                          OpenAPI

  Persistence and ORM                 SQLAlchemy

  Relational databases                SQLite; PostgreSQL for
multi-process or cluster
deployments

  Schema migration                    Alembic

  Worker execution                    Python worker processes

  Artifact integrity and identity     SHA-256 content hashing

  Optional object storage             MinIO

  Optional event transport            Redis Streams

  Metrics                             Prometheus

  Dashboards                          Grafana

  Optional cluster execution          Kubernetes Jobs and controller

  Infrastructure scaffolding          Terraform for Azure AKS; Ansible
for Ubuntu worker hosts

  Optional circuit simulation         ngspice

  Optional EM simulation              openEMS
Testing and quality tools           pytest, Ruff, mypy
11. Data and State Model
The platform persists the entities needed to represent and operate a
workflow execution system:
- Batch: a submitted group of candidate designs and workflow
  configuration.
- Candidate: a design instance with its parameters and execution
  outcome.
- Task: an individual stage in a candidate workflow.
- Dependency: a directed relationship that controls task
  readiness.
- Worker: an execution agent with reported capacity, capabilities,
  concurrency, and heartbeat state.
- License lease: a simulated reservation of a floating-license
  token.
- Artifact: a stored task output identified by content hash.
- Attempt: an individual execution attempt and its result.
- Scheduling decision: a record of placement evaluation and
  assignment.
- System event: an operational event recorded during workflow
  processing.
The initial migration establishes the baseline schema. Automatic schema
creation is used for convenient local setup; production schema evolution
should be managed through reviewed Alembic revisions.
12. Testing and Benchmark Methodology
The repository includes unit and integration tests for application
behavior, along with a deterministic benchmark simulation.

The benchmark runner can generate JSON and SVG outputs for a configured
candidate count and seed. The checked-in benchmark artifacts represent
simulated workload results generated during the project build.

Interpretation constraints:
- A deterministic discrete-event simulation is not a live production
  cluster benchmark.
- The Kubernetes comparison in the benchmark is explicitly a best-fit
  proxy, not a measurement of kube-scheduler.
- Simulated execution duration and scheduler outcomes should not be
  presented as measured semiconductor tool runtime.
- Reproducible comparisons require the same workload definitions,
  candidate parameters, resource assumptions, and random seed.
- Real performance claims require equivalent workloads to be executed
  on actual deployments with retained API and Prometheus measurements.
The project uses pytest for tests, Ruff for linting, and mypy for static
type checking. These tools are part of the documented validation
workflow; their presence in the repository does not by itself imply that
every check passes in every environment.
13. Repository Structure
CIRRUS-K/
├── app/
│   ├── adapters/        # Synthetic, ngspice, and openEMS adapters
│   ├── artifacts/       # Local and MinIO artifact storage
│   ├── core/            # Application configuration
│   ├── database/        # Database sessions and persistence
│   ├── licensing/       # Simulated floating-token leases
│   ├── models/          # Persistent data models
│   ├── orchestration/   # Kubernetes Job controller
│   ├── queue/           # Optional Redis Streams utility
│   ├── scheduler/       # FIFO, Round Robin, CARS, readiness, recovery
│   ├── workflows/       # DAG validation and workflow construction
│   ├── workers/         # Concurrent worker runtime
│   ├── main.py          # FastAPI application
│   └── cli.py           # CIRRUS command-line interface
├── benchmarks/          # Deterministic benchmark simulation
├── benchmark-results/  # Generated benchmark JSON and SVG
├── docs/                # Architecture, API, operations, deployment guides
├── infrastructure/
│   ├── ansible/         # Worker-host automation
│   ├── kubernetes/      # API, database, MinIO, controller, RBAC manifests
│   ├── monitoring/      # Prometheus and Grafana configuration
│   └── terraform/       # Azure AKS infrastructure scaffold
├── migrations/          # Alembic migration history
├── tests/               # Unit and integration tests
├── workloads/
│   ├── ngspice/         # Example circuit workload
│   └── openems/         # Example EM workload
├── README.md
└── pyproject.toml
14. Limitations and Known Constraints
CIRRUS-K is an engineering prototype and demonstration platform. Its
current boundaries should be understood before using it for production
or research claims.
14.1 License Integration
Floating-license pools are simulated. There is no claimed integration
with commercial EDA license servers, vendor entitlement systems, or
real-time license checkout protocols.
14.2 Database and High Availability
SQLite is intended for local or single-host demonstrations. PostgreSQL
is the intended relational backend for multi-process or cluster-oriented
execution. The example Kubernetes database and object-store StatefulSets
are single-replica demonstration services, not highly available managed
services.
14.3 Scheduler Scope
FIFO, Round Robin, and CARS operate at the application task-placement
layer. CARS is a heuristic, not a proof of globally optimal scheduling.
In Kubernetes mode, Kubernetes still performs native pod scheduling;
CIRRUS-K does not replace kube-scheduler.
14.4 Workload Realism
The synthetic adapter is intended for deterministic testing and
repeatable demonstrations. It does not reproduce the numerical behavior,
runtime distribution, memory profile, or licensing behavior of real
semiconductor EDA tools.
14.5 Optional Tool Dependencies
ngspice and openEMS adapters depend on separately installed native tools
and compatible Python modules. Their availability and behavior are
environment-dependent. They are not prerequisites for the synthetic
workflow.
14.6 Delivery Semantics and External Side Effects
Retry and recovery mechanisms can cause a task to be attempted more than
once. Workload adapters that interact with external systems or produce
non-repeatable side effects should implement idempotency, safe output
handling, and duplicate-execution protection.
14.7 Artifact and Storage Operations
Content hashing supports identity and reuse of matching successful
outputs. It does not by itself provide artifact authenticity,
encryption, retention policy, backup, disaster recovery, or access
isolation. These controls must be added for production use.
14.8 Kubernetes and Infrastructure Scaffolding
The included Kubernetes, Terraform, and Ansible assets are deployment
scaffolding. They require environment-specific review of images,
credentials, storage classes, networking, identity, quotas, and
operational policies. Their presence does not mean a cloud deployment
has been performed or production-certified.
14.9 Multi-Tenant Isolation
The current worker and API design should not be treated as a hardened
execution boundary for arbitrary untrusted tenants. Strong isolation,
admission controls, workload sandboxing, quotas, and tenant-aware
authorization require additional engineering.
15. Security Considerations
Security controls must be strengthened before exposing CIRRUS-K beyond a
trusted development or demonstration environment.
15.1 Authentication and Transport Security
- Configure a strong, unique API token when API authentication is
  enabled.
- Do not expose the API over an untrusted network without TLS
  termination.
- Do not use example credentials or empty tokens outside an isolated
  development environment.
- The shared bearer-token model is not a substitute for an identity
  provider, user-level authorization, or short-lived credentials.
- Add rate limiting and request monitoring at the API boundary.
15.2 Secret Management
- Keep database passwords, object-store credentials, API tokens, and
  cloud credentials out of source control.
- Use a dedicated secret manager or an appropriately protected
  platform secret mechanism.
- Use Ansible Vault or an equivalent protected secret workflow for
  automation.
- Rotate credentials and restrict their scope and lifetime.
- Review example environment files before using them in shared or
  exposed environments.
15.3 Workload Execution
- Treat candidate parameters and submitted workload data as untrusted
  input.
- Validate schemas, payload sizes, file paths, and adapter selection.
- Continue to use argument-array subprocess invocation rather than
  shell-interpolated commands.
- Apply execution timeouts, CPU and memory limits, and process
  isolation.
- Restrict workload scripts to approved locations and prevent path
  traversal.
- Do not assume subprocess argument safety alone makes arbitrary
  workloads safe.
15.4 Kubernetes and Cloud Permissions
- Apply least-privilege RBAC and service identities.
- Review controller permissions, node placement behavior, and Job
  resource limits.
- Use trusted, scanned, pinned container images and protect the image
  supply chain.
- Configure network policies, ingress restrictions, storage
  permissions, and secret encryption.
- Replace demonstration database and object-store services with
  appropriately managed, backed-up services where required.
- Review Terraform plans, cloud quotas, and costs before provisioning
  infrastructure.
15.5 Data Protection and Auditability
- Define retention and deletion policies for submitted designs, task
  outputs, and artifacts.
- Restrict access to stored simulation inputs and outputs.
- Protect database and object-store backups.
- Monitor authentication failures, scheduling anomalies, worker
  failures, and unusual resource consumption.
- Avoid logging secrets or sensitive design data.
15.6 Production Readiness Checklist
Before production use, assess and implement at least:
- Identity-provider integration and role-based authorization.
- TLS, rate limiting, and network segmentation.
- Managed secret storage and credential rotation.
- Hardened worker isolation and tenant boundaries.
- Resource quotas and workload admission validation.
- Managed database and object storage with backup and recovery.
- Artifact retention, integrity, and access-control policies.
- Container scanning, signing, and deployment policy enforcement.
- Centralized logs, metrics, alerting, and incident response.
- Load, failure-injection, security, and recovery testing.
16. Future Engineering Directions
Potential extensions include:
- Integration with real EDA license managers and vendor tool
  environments.
- Stronger multi-tenant identity, authorization, and isolation.
- More detailed scheduling objectives, workload prediction, and policy
  evaluation.
- Live-cluster benchmarking against clearly defined baselines.
- Advanced artifact provenance, retention, and reproducibility
  metadata.
- Improved failure-injection and recovery validation.
- Production-grade high availability for persistent state and artifact
  storage.
- Richer workflow templates for additional semiconductor design and
  verification pipelines.
These are potential directions, not claims about currently implemented
capabilities.
17. Project Summary
CIRRUS-K demonstrates an end-to-end architecture for scheduling and
executing dependency-driven semiconductor simulation workloads. It
combines a FastAPI control plane, persistent DAG workflows, FIFO/Round
Robin/CARS scheduling policies, constraint-aware worker placement,
simulated license coordination, concurrent execution, retry and recovery
mechanisms, SHA-256 artifact reuse, and optional Kubernetes Job
orchestration.

Its principal contribution is the integration of workflow state
management, resource-aware application scheduling, and recoverable task
execution in a single extensible platform. Its benchmark and integration
claims are intentionally bounded by the synthetic workload model and the
deployment components actually exercised.
