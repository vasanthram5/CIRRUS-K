"""Discrete-event comparison of simulated scheduling policies."""

import argparse
import heapq
import json
import random
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict


class WorkerSpec(TypedDict):
    id: str
    cpu: float
    memory: int
    concurrency: int

WORKERS: list[WorkerSpec] = [
    {"id": "worker-a", "cpu": 4.0, "memory": 8192, "concurrency": 2},
    {"id": "worker-b", "cpu": 4.0, "memory": 8192, "concurrency": 2},
    {"id": "worker-c", "cpu": 8.0, "memory": 16384, "concurrency": 3},
]
STAGES = [
    ("screen", 0.25, 256, None),
    ("circuit", 1.0, 512, "ngspice"),
    ("em", 2.0, 1024, "openems"),
    ("extraction", 0.5, 384, None),
    ("evaluation", 0.25, 256, None),
]


@dataclass
class Job:
    id: str
    order: int
    candidate: int
    stage: str
    cpu: float
    memory: int
    license: str | None
    duration: float
    dependency: str | None
    ready_at: float = 0.0
    start: float | None = None
    finish: float | None = None
    worker: str | None = None


def _scenario(candidate_count: int, seed: int) -> list[Job]:
    randomizer = random.Random(seed)
    jobs = []
    sequence = 0
    previous_by_candidate: dict[int, str] = {}
    for candidate in range(candidate_count):
        for stage, cpu, memory, license_name in STAGES:
            sequence += 1
            job_id = f"candidate-{candidate:04d}-{stage}"
            jobs.append(
                Job(
                    id=job_id,
                    order=sequence,
                    candidate=candidate,
                    stage=stage,
                    cpu=cpu,
                    memory=memory,
                    license=license_name,
                    duration=round(randomizer.uniform(0.04, 0.20) * (1 + cpu / 4), 4),
                    dependency=previous_by_candidate.get(candidate),
                )
            )
            previous_by_candidate[candidate] = job_id
    return jobs


def simulate(strategy: str, candidate_count: int = 100, seed: int = 2026) -> dict[str, Any]:
    jobs = _scenario(candidate_count, seed)
    completed: set[str] = set()
    running: list[tuple[float, int, Job, str]] = []
    reservations: dict[str, list[Job]] = {worker["id"]: [] for worker in WORKERS}
    license_capacity = {"ngspice": 2, "openems": 1}
    license_in_use = {name: 0 for name in license_capacity}
    license_blocked_since: dict[str, float] = {}
    license_wait_seconds = 0.0
    round_robin_cursor = 0
    clock = 0.0
    total_wait = 0.0
    cpu_seconds = 0.0
    next_finish = 0

    while len(completed) < len(jobs):
        ready = [
            job
            for job in jobs
            if job.start is None and (job.dependency is None or job.dependency in completed)
        ]
        for job in ready:
            if job.license and license_in_use[job.license] >= license_capacity[job.license]:
                license_blocked_since.setdefault(job.id, clock)
            elif job.id in license_blocked_since:
                license_wait_seconds += clock - license_blocked_since.pop(job.id)
        scheduled_any = False
        ready.sort(key=lambda job: job.order)
        if strategy == "cars":
            ready.sort(key=lambda job: (-job.cpu, job.order))
        elif strategy == "kubernetes":
            ready.sort(key=lambda job: (-job.cpu, -job.memory, job.order))
        for job in ready:
            choices: list[tuple[float, WorkerSpec]] = []
            for worker in WORKERS:
                used = reservations[worker["id"]]
                cpu_free = worker["cpu"] - sum(item.cpu for item in used)
                memory_free = worker["memory"] - sum(item.memory for item in used)
                if (
                    len(used) >= worker["concurrency"]
                    or cpu_free < job.cpu
                    or memory_free < job.memory
                ):
                    continue
                if job.license and license_in_use[job.license] >= license_capacity[job.license]:
                    continue
                cpu_left = cpu_free - job.cpu
                memory_left = memory_free - job.memory
                score: float
                if strategy == "round_robin":
                    score = -((WORKERS.index(worker) - round_robin_cursor) % len(WORKERS))
                elif strategy == "kubernetes":
                    score = -(cpu_left + memory_left / 1024)
                elif strategy == "cars":
                    score = (
                        2 * (1 - cpu_left / worker["cpu"])
                        + (1 - memory_left / worker["memory"])
                        + 0.2 / max(worker["concurrency"] - len(used), 1)
                    )
                else:
                    score = -WORKERS.index(worker)
                choices.append((score, worker))
            if not choices:
                continue
            _, selected = max(choices, key=lambda pair: pair[0])
            job.start = clock
            job.finish = clock + job.duration
            job.worker = selected["id"]
            total_wait += clock - job.ready_at
            cpu_seconds += job.duration * job.cpu
            reservations[selected["id"]].append(job)
            if job.license:
                license_in_use[job.license] += 1
            heapq.heappush(running, (job.finish, next_finish, job, selected["id"]))
            next_finish += 1
            if strategy == "round_robin":
                round_robin_cursor = (WORKERS.index(selected) + 1) % len(WORKERS)
            scheduled_any = True

        if not running:
            if len(completed) != len(jobs):
                raise RuntimeError("Benchmark made no scheduling progress")
            break
        if not scheduled_any or running[0][0] > clock:
            clock = running[0][0]
        while running and running[0][0] <= clock:
            finish, _, job, worker_id = heapq.heappop(running)
            job.finish = finish
            completed.add(job.id)
            reservations[worker_id].remove(job)
            if job.license:
                license_in_use[job.license] -= 1
            for dependent in jobs:
                if dependent.dependency == job.id:
                    dependent.ready_at = finish

    makespan = max((job.finish or 0) for job in jobs)
    return {
        "strategy": strategy,
        "candidate_count": candidate_count,
        "task_count": len(jobs),
        "makespan_seconds": round(makespan, 6),
        "mean_queue_wait_seconds": round(total_wait / len(jobs), 6),
        "worker_cpu_utilization": round(
            cpu_seconds / (makespan * sum(w["cpu"] for w in WORKERS)), 6
        ),
        "license_wait_seconds": round(license_wait_seconds, 6),
        "failed_tasks": 0,
        "recomputed_tasks": 0,
        "artifact_cache_hits": 0,
        "candidate_retention": 1.0,
        "baseline_note": (
            "Kubernetes proxy: deterministic best-fit packing; not a measurement of kube-scheduler"
            if strategy == "kubernetes"
            else "Discrete-event simulation with fixed synthetic task durations"
        ),
    }


def _svg_chart(results: list[dict[str, Any]], path: Path) -> None:
    width, height = 760, 420
    chart_top, chart_bottom = 60, 340
    max_value = max(row["makespan_seconds"] for row in results) or 1
    bar_width = 100
    gap = 70
    start_x = 90
    colors = ["#2563eb", "#16a34a", "#9333ea", "#ea580c"]
    bars = []
    for index, row in enumerate(results):
        value = row["makespan_seconds"]
        bar_height = value / max_value * (chart_bottom - chart_top)
        x = start_x + index * (bar_width + gap)
        y = chart_bottom - bar_height
        bars.append(
            f'<rect x="{x}" y="{y:.1f}" width="{bar_width}" height="{bar_height:.1f}" '
            f'fill="{colors[index % len(colors)]}"/><text x="{x + bar_width / 2}" y="{y - 10:.1f}" '
            f'text-anchor="middle">{value:.2f}s</text><text x="{x + bar_width / 2}" y="370" '
            f'text-anchor="middle">{row["strategy"]}</text>'
        )
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}"><style>text{{font:14px sans-serif}}</style>'
        f'<text x="380" y="30" text-anchor="middle">Simulated makespan by strategy</text>'
        f'<line x1="60" y1="{chart_bottom}" x2="720" y2="{chart_bottom}" stroke="#555"/>'
        f'{"".join(bars)}<text x="380" y="405" text-anchor="middle">'
        "Measured by deterministic discrete-event simulation; not cluster telemetry</text></svg>",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=int, default=100)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--output", default="benchmark-results/latest.json")
    args = parser.parse_args()
    results = [
        simulate(strategy, args.candidates, args.seed)
        for strategy in ("fifo", "round_robin", "cars", "kubernetes")
    ]
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "benchmark_type": "simulated_discrete_event",
        "seed": args.seed,
        "worker_model": WORKERS,
        "license_pool": {"ngspice": 2, "openems": 1},
        "results": results,
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    _svg_chart(results, output.with_suffix(".svg"))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
