# Engineering decisions

- **SQLAlchemy and JSON columns:** one typed persistence model supports SQLite and PostgreSQL without keeping critical state in process memory.
- **DB ledger as source of truth:** Redis Streams are an optional transport, not a second authority that could diverge from persisted task state.
- **CARS as a heuristic:** transparent best-fit placement with reliability and tool terms; no unsupported novelty claim.
- **Local artifacts plus MinIO:** the same SHA-256 object identity works with filesystem storage locally or MinIO-compatible object storage in multi-container deployments.
- **Application scheduling plus Kubernetes Jobs:** CARS chooses a node from advertised capacity, while kube-scheduler remains responsible for creating the pod on that selected node and enforcing the Job resources.
- **Synthetic-first:** deterministic, inexpensive execution keeps local development and tests independent of proprietary tools or cloud services.
- **At-least-once execution:** uncertain work is retried rather than falsely reported as successful; external simulator side effects cannot generally be made exactly-once.

