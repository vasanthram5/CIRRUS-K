# Scheduling and DAG semantics

Tasks are eligible when all incoming dependency edges point to `SUCCEEDED`. A failed or cancelled prerequisite cancels dependent work rather than allowing an invalid downstream result. `validate_dag` uses topological sorting and rejects missing endpoints, self-edges, and cycles.

All strategies use the same compatibility and reservation checks:

1. Worker is healthy and has an available concurrency slot.
2. Remaining CPU/memory fit the task request.
3. Advertised tools include the adapter requirement.
4. A floating license token can be leased.
5. Capacity is reserved by changing the task to `SCHEDULED` before work starts.

FIFO selects the oldest eligible ready task and the lexically first eligible worker. Round Robin uses persisted decision count to rotate among eligible worker IDs. CARS uses a transparent heuristic:

`score = 2 × CPU-fit + memory-fit + 0.25 × tool-affinity + 0.2 / free-slots − 0.1 × recorded-failures`

The fit terms favor workers whose remaining resources fit the task with less stranded capacity. Tool affinity rewards compatible workers; recorded failed attempts modestly penalize unreliable workers. Ties are stable by worker ID. This is an engineering heuristic, not a research claim. Each decision persists its score/reason and worker rejections.

License leases are acquired during scheduling, have a TTL, are renewed by workers, and are released on completion, failure, cancellation, or recovery. Counts are bounded by `CIRRUS_LICENSE_POOLS`. These are simulated tokens.

## Pruning

When enabled on a batch, a completed `screen` result below the configured score threshold marks the candidate `PRUNED`, cancels its pending/ready/retrying/scheduled downstream work, and stores the threshold reason. Screening result remains available. Pruning defaults off.

