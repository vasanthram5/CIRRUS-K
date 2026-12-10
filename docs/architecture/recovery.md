# Fault detection and recovery

- Worker heartbeats update a persisted timestamp. A stale worker's scheduled tasks are returned to READY; running tasks are considered uncertain and retried only within the configured maximum attempts.
- Each execution attempt is persisted. Synthetic failure injection can fail a configured number of initial attempts or use deterministic seeded probability. Backoff is bounded exponential.
- Task execution uses a lease and idempotent output hash. A stale execution cannot overwrite a task after ownership/state has changed.
- Kubernetes Jobs use `backoffLimit: 0`; CIRRUS-K, not the Kubernetes Job controller, owns retries. The controller detects failed Jobs whose task rows remain non-terminal and releases/retries the task.
- Database state is authoritative. A Job exit alone never marks a task successful; only a task result committed by the worker does that.
- Artifacts are SHA-256 content addressed. A valid matching input fingerprint can satisfy a ready task from a previously stored result.

The current implementation does not provide exactly-once computation across a worker crash during an external simulator side effect. It provides at-least-once execution with idempotent result persistence and avoids claiming uncertain attempts as successful.

