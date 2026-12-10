# Operations runbook

## Health and progress

- Liveness: `GET /health`; database-backed overview: `GET /api/v1/metrics`.
- Worker heartbeat and advertised resources: `GET /api/v1/workers`.
- Queue and placement bottlenecks: inspect `GET /api/v1/scheduler/decisions` and `/api/v1/licenses`.
- Prometheus endpoint: `/metrics`; Grafana dashboard JSON is provisioned from `infrastructure/monitoring`.
- Task-level outcomes and recovery history: batch/task endpoints and `/api/v1/events`.

## Common failures

- Tasks stay READY: no registered healthy workers, missing tool label, CPU/memory request exceeds capacity, or no available simulated license token.
- Tasks stay PENDING: worker poll loop/controller is stopped or database connectivity is unavailable.
- Retry loop reaches FAILED: inspect task `error` and `execution_attempts`; check adapter executable, timeout, and resource limits.
- Kubernetes Job is Pending: inspect `kubectl describe pod`, node allocatable resources, PVC provisioning, image pull access, and node selector.
- Artifact writes fail: verify MinIO service reachability, endpoint, bucket credentials, and volume health.
- No local API auth: set a non-empty `CIRRUS_API_TOKEN`; do not expose an unauthenticated demo service.

## Recovery

Task state is persisted; start healthy workers/controller to resume eligible work. Do not manually mark uncertain simulator output as SUCCEEDED. Worker stale detection retries within the configured bound. Back up PostgreSQL and the object store together; the database artifact references alone cannot restore missing objects.

