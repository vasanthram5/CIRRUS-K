# Benchmark methodology

Run `python -m benchmarks.run --candidates N --seed S --output benchmark-results/run.json`. The runner creates a deterministic synthetic DAG with five stages per candidate, fixed task-resource classes, seeded durations, a fixed three-worker capacity model, and constrained ngspice/openEMS license pools. It performs discrete-event scheduling for FIFO, Round Robin, CARS, and a best-fit Kubernetes proxy and emits JSON plus an SVG makespan comparison. License wait accumulates only during intervals when a ready licensed task has no free token.

The results are measured outputs of this simulation, not timings from CIRRUS-K API/worker processes, an actual Kubernetes cluster, or EDA simulators. The `kubernetes` row is a transparent best-fit proxy, not kube-scheduler behavior. The simulated scenario currently has no injected worker failures and no duplicate candidate inputs, so its recovery and cache-hit counts are zero. Use live telemetry for production comparisons; do not generalize this benchmark beyond its stated model.

