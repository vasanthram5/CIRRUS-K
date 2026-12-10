# API overview

Base URL: `http://localhost:8000`. Interactive OpenAPI: `/docs`; machine-readable schema: `/openapi.json`. When `CIRRUS_API_TOKEN` is configured, send `Authorization: Bearer <token>` or `X-API-Key: <token>` on `/api/*`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/batches` | Validate and persist a candidate batch/DAG |
| GET | `/api/v1/batches?limit=50&offset=0` | Paginated batches |
| GET | `/api/v1/batches/{id}` | Candidates, task states, results, rejection details |
| GET | `/api/v1/tasks/{id}` | Task, dependency IDs, result/error/artifact |
| DELETE | `/api/v1/tasks/{id}` | Cancel pending/ready/retrying/scheduled task |
| POST | `/api/v1/workers` | Register/update worker capacity and tools |
| POST | `/api/v1/workers/{id}/heartbeat` | Update health heartbeat |
| GET | `/api/v1/workers` | Worker health/capacity |
| GET | `/api/v1/licenses` | Simulated pool capacity and availability |
| GET | `/api/v1/scheduler/decisions` | Persisted placement reasoning |
| GET | `/api/v1/events` | Persisted task and recovery events |
| GET | `/api/v1/metrics` | Measured execution summary |
| GET | `/metrics` | Prometheus exposition |
| GET | `/health` | Unauthenticated liveness endpoint |

Batch fields include `name`, one or more `candidates`, optional `scheduler` (`cars`, `fifo`, `round_robin`), `pruning_enabled`, `pruning_threshold`, `synthetic_duration_seconds`, and `fail_first_attempts`. Candidate `parameters` are JSON. Optional `parameters.adapters` selects an adapter by stage, `parameters.licenses` overrides simulated license names, and openEMS may set `parameters.scripts.openems` to a file under `workloads/openems`. Metrics report state counts, retries, recovery events, cache-hit rate, queue/execution duration, resource availability/utilization, and accumulated simulated-license wait.

