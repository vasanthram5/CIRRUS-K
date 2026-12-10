# Database schema

SQLAlchemy models are the executable schema; Alembic migration `0001_initial` creates the initial baseline.

| Table | Data |
|---|---|
| `batches` | Scheduler choice, pruning settings, submission timestamp |
| `candidates` | Candidate input, status, explicit pruning reason |
| `tasks` | Adapter, resources, state, result/error, attempt count, worker/artifact references |
| `task_dependencies` | Unique task-to-prerequisite edge with foreign keys |
| `workers` | Capacity, concurrency, tool labels, health heartbeat |
| `license_leases` | Unique per-task floating-token lease and expiry |
| `artifacts` | SHA-256 identity, storage location, byte size, input-fingerprint metadata |
| `execution_attempts` | Worker, attempt number, outcome, timestamps, error |
| `scheduling_decisions` | Strategy, chosen worker, score, reason, rejected alternatives |
| `system_events` | Task/recovery event stream and correlation IDs |

For production, apply reviewed migrations with `alembic upgrade head`; startup `create_all` is retained as a convenient local bootstrap. Configure `CIRRUS_DATABASE_URL` with a SQLAlchemy URL such as `postgresql+psycopg://...`. Database migrations should be run once by a controlled deployment job rather than concurrently by application replicas.

