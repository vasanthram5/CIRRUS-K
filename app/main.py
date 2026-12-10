import logging
import multiprocessing
import os
from collections import Counter
from contextlib import asynccontextmanager
from datetime import UTC
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Gauge, generate_latest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_session, init_db
from app.licensing.manager import available
from app.models import (
    Artifact,
    Batch,
    Candidate,
    ExecutionAttempt,
    SchedulingDecision,
    SystemEvent,
    Task,
    TaskDependency,
    TaskState,
    Worker,
    utcnow,
)
from app.queue.publisher import publish_event
from app.scheduler.engine import refresh_ready
from app.schemas import BatchCreate, WorkerHeartbeat, WorkerRegistration

logging.basicConfig(
    level=getattr(logging, get_settings().log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def lifespan(_application: FastAPI):
    init_db()
    processes = []
    settings = get_settings()
    if settings.auto_workers > 0:
        from app.workers.runtime import run_worker

        context = multiprocessing.get_context("spawn")
        for index in range(settings.auto_workers):
            stop = context.Event()
            worker_id = f"local-{os.getpid()}-{index + 1}"
            process = context.Process(
                target=run_worker,
                kwargs={
                    "worker_id": worker_id,
                    "stop": stop,
                    "cpu": 4,
                    "memory_mb": 8192,
                    "concurrency": 2,
                    "tools": ["synthetic", "ngspice", "openems"],
                    "poll_seconds": 0.25,
                },
                name=worker_id,
                daemon=True,
            )
            process.start()
            processes.append((process, stop))
    try:
        yield
    finally:
        for process, stop in processes:
            stop.set()
            process.join(timeout=5)
            if process.is_alive():
                process.terminate()
                process.join(timeout=2)


app = FastAPI(
    title="CIRRUS-K",
    description="Constraint-aware scheduling and execution for semiconductor simulations.",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key"],
)


def require_auth(request: Request) -> None:
    token = get_settings().api_token
    if token and request.url.path.startswith("/api/"):
        supplied = request.headers.get("X-API-Key", "")
        authorization = request.headers.get("Authorization", "")
        if supplied != token and authorization != f"Bearer {token}":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API token"
            )


def _task_summary(task: Task) -> dict:
    return {
        "id": task.id,
        "candidate_id": task.candidate_id,
        "kind": task.kind,
        "adapter": task.adapter,
        "state": task.state,
        "worker_id": task.worker_id,
        "attempt": task.attempt,
        "cpu": task.cpu,
        "memory_mb": task.memory_mb,
        "license_name": task.license_name,
        "result": task.result,
        "error": task.error,
        "artifact_hash": task.artifact_hash,
        "created_at": task.created_at,
        "started_at": task.started_at,
        "completed_at": task.completed_at,
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/batches", dependencies=[Depends(require_auth)], status_code=201)
def create_batch(body: BatchCreate, session: Session = Depends(get_session)) -> dict:
    from app.models.entities import new_id
    from app.workflows.dag import validate_dag

    scheduler = (body.scheduler or get_settings().scheduler).lower()
    if scheduler not in {"cars", "fifo", "round_robin"}:
        raise HTTPException(status_code=422, detail="scheduler must be cars, fifo, or round_robin")
    batch = Batch(
        name=body.name,
        scheduler=scheduler,
        pruning_enabled=body.pruning_enabled,
        pruning_threshold=body.pruning_threshold,
    )
    session.add(batch)
    session.flush()
    session.add(
        SystemEvent(
            event_type="batch.submitted",
            batch_id=batch.id,
            details={"candidate_count": len(body.candidates), "scheduler": scheduler},
        )
    )
    publish_event(
        "batch.submitted",
        {"batch_id": batch.id, "candidate_count": str(len(body.candidates))},
    )
    stages = [
        ("screen", 0.25, 256, None),
        ("circuit", 1.0, 512, "ngspice"),
        ("em", 2.0, 1024, "openems"),
        ("extraction", 0.5, 384, None),
        ("evaluation", 0.25, 256, None),
    ]
    for candidate_input in body.candidates:
        candidate = Candidate(
            batch_id=batch.id, name=candidate_input.name, parameters=candidate_input.parameters
        )
        session.add(candidate)
        session.flush()
        created_tasks: list[Task] = []
        edges: list[tuple[str, str]] = []
        for kind, cpu, memory, default_license in stages:
            adapter = candidate.parameters.get("adapters", {}).get(kind, "synthetic")
            if adapter not in {"synthetic", "ngspice", "openems"}:
                raise HTTPException(
                    status_code=422, detail=f"Unsupported adapter for {kind}: {adapter}"
                )
            license_map = candidate.parameters.get("licenses", {})
            payload = {
                "candidate_id": candidate.id,
                "parameters": candidate.parameters,
                "duration_seconds": body.synthetic_duration_seconds,
                "fail_first_attempts": body.fail_first_attempts,
                "seed": candidate.parameters.get("seed", candidate.name),
            }
            if adapter == "ngspice":
                from pathlib import Path

                payload["workdir"] = str(
                    Path(get_settings().artifact_dir).resolve() / "adapter-runs" / new_id()
                )
            elif adapter == "openems":
                payload["script"] = candidate.parameters.get("scripts", {}).get(
                    "openems", "microstrip.py"
                )
            task = Task(
                id=new_id(),
                batch_id=batch.id,
                candidate_id=candidate.id,
                kind=kind,
                adapter=adapter,
                payload=payload,
                cpu=cpu,
                memory_mb=memory,
                required_tools=[adapter],
                license_name=license_map.get(
                    kind, default_license if adapter != "synthetic" else None
                ),
            )
            session.add(task)
            created_tasks.append(task)
        for previous, current in zip(created_tasks, created_tasks[1:]):
            session.add(TaskDependency(task_id=current.id, depends_on_id=previous.id))
            edges.append((current.id, previous.id))
        validate_dag([task.id for task in created_tasks], edges)
    session.commit()
    return _batch_detail(session, batch.id)


def _batch_detail(session: Session, batch_id: str) -> dict:
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    candidates = session.scalars(
        select(Candidate).where(Candidate.batch_id == batch_id).order_by(Candidate.name)
    ).all()
    tasks = session.scalars(
        select(Task).where(Task.batch_id == batch_id).order_by(Task.created_at, Task.id)
    ).all()
    counts = Counter(task.state.lower() for task in tasks)
    return {
        "id": batch.id,
        "name": batch.name,
        "scheduler": batch.scheduler,
        "pruning_enabled": batch.pruning_enabled,
        "pruning_threshold": batch.pruning_threshold,
        "created_at": batch.created_at,
        "status_counts": dict(counts),
        "candidates": [
            {
                "id": candidate.id,
                "name": candidate.name,
                "parameters": candidate.parameters,
                "status": candidate.status,
                "rejection_reason": candidate.rejection_reason,
                "result": candidate.result,
                "tasks": [
                    _task_summary(task) for task in tasks if task.candidate_id == candidate.id
                ],
            }
            for candidate in candidates
        ],
    }


@app.get("/api/v1/batches", dependencies=[Depends(require_auth)])
def list_batches(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(
        select(Batch).order_by(Batch.created_at.desc()).offset(offset).limit(limit)
    ).all()
    total = session.scalar(select(func.count()).select_from(Batch)) or 0
    return {
        "items": [_batch_detail(session, row.id) for row in rows],
        "limit": limit,
        "offset": offset,
        "total": total,
    }


@app.get("/api/v1/batches/{batch_id}", dependencies=[Depends(require_auth)])
def get_batch(batch_id: str, session: Session = Depends(get_session)) -> dict:
    return _batch_detail(session, batch_id)


@app.get("/api/v1/tasks/{task_id}", dependencies=[Depends(require_auth)])
def get_task(task_id: str, session: Session = Depends(get_session)) -> dict:
    task = session.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    dependencies = session.scalars(
        select(TaskDependency).where(TaskDependency.task_id == task_id)
    ).all()
    return {**_task_summary(task), "dependencies": [edge.depends_on_id for edge in dependencies]}


@app.delete("/api/v1/tasks/{task_id}", dependencies=[Depends(require_auth)])
def cancel_task(task_id: str, session: Session = Depends(get_session)) -> dict:
    from app.licensing.manager import release

    task = session.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.state not in {
        TaskState.PENDING.value,
        TaskState.READY.value,
        TaskState.RETRYING.value,
        TaskState.SCHEDULED.value,
    }:
        raise HTTPException(status_code=409, detail=f"Cannot cancel task in {task.state} state")
    release(session, task.id)
    task.state = TaskState.CANCELLED.value
    task.worker_id = None
    task.completed_at = utcnow()
    task.error = "Cancelled by API request"
    refresh_ready(session)
    session.commit()
    return _task_summary(task)


@app.post("/api/v1/workers", dependencies=[Depends(require_auth)])
def register_worker(body: WorkerRegistration, session: Session = Depends(get_session)) -> dict:
    worker = session.get(Worker, body.id)
    if worker is None:
        worker = Worker(
            id=body.id,
            cpu_capacity=body.cpu_capacity,
            memory_mb=body.memory_mb,
            max_concurrency=body.max_concurrency,
            tools=body.tools,
        )
        session.add(worker)
    worker.cpu_capacity = body.cpu_capacity
    worker.memory_mb = body.memory_mb
    worker.max_concurrency = body.max_concurrency
    worker.tools = body.tools
    worker.metadata_json = body.metadata
    worker.last_heartbeat = utcnow()
    worker.healthy = True
    session.commit()
    return _worker_summary(worker)


def _worker_summary(worker: Worker) -> dict:
    return {
        "id": worker.id,
        "cpu_capacity": worker.cpu_capacity,
        "memory_mb": worker.memory_mb,
        "tools": worker.tools,
        "max_concurrency": worker.max_concurrency,
        "last_heartbeat": worker.last_heartbeat,
        "healthy": worker.healthy,
        "metadata": worker.metadata_json,
    }


@app.post("/api/v1/workers/{worker_id}/heartbeat", dependencies=[Depends(require_auth)])
def worker_heartbeat(
    worker_id: str, body: WorkerHeartbeat, session: Session = Depends(get_session)
) -> dict:
    worker = session.get(Worker, worker_id)
    if worker is None:
        raise HTTPException(status_code=404, detail="Worker not found")
    worker.last_heartbeat = utcnow()
    worker.healthy = body.healthy
    worker.metadata_json = body.metadata
    session.commit()
    return _worker_summary(worker)


@app.get("/api/v1/workers", dependencies=[Depends(require_auth)])
def list_workers(session: Session = Depends(get_session)) -> dict:
    workers = session.scalars(select(Worker).order_by(Worker.id)).all()
    return {"items": [_worker_summary(worker) for worker in workers]}


@app.get("/api/v1/licenses", dependencies=[Depends(require_auth)])
def license_status(session: Session = Depends(get_session)) -> dict:
    pools = get_settings().license_pools
    return {
        name: {
            "capacity": capacity,
            "available": available(session, name),
            "leased": capacity - available(session, name),
        }
        for name, capacity in pools.items()
    }


@app.get("/api/v1/scheduler/decisions", dependencies=[Depends(require_auth)])
def scheduling_decisions(
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(
        select(SchedulingDecision).order_by(SchedulingDecision.created_at.desc()).limit(limit)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "task_id": row.task_id,
                "worker_id": row.worker_id,
                "strategy": row.strategy,
                "score": row.score,
                "reason": row.reason,
                "rejected": row.rejected,
                "created_at": row.created_at,
            }
            for row in rows
        ]
    }


@app.get("/api/v1/events", dependencies=[Depends(require_auth)])
def list_events(
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(
        select(SystemEvent).order_by(SystemEvent.created_at.desc()).limit(limit)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "event_type": row.event_type,
                "batch_id": row.batch_id,
                "task_id": row.task_id,
                "worker_id": row.worker_id,
                "details": row.details,
                "created_at": row.created_at,
            }
            for row in rows
        ]
    }


@app.get("/api/v1/metrics", dependencies=[Depends(require_auth)])
def execution_metrics(session: Session = Depends(get_session)) -> dict:
    states: dict[str, int] = {
        state: count
        for state, count in session.execute(
            select(Task.state, func.count()).group_by(Task.state)
        ).all()
    }
    workers = session.scalars(select(Worker)).all()
    tasks = session.scalars(select(Task)).all()
    decisions = session.scalar(select(func.count()).select_from(SchedulingDecision)) or 0
    cache_hits = sum(bool(task.result and task.result.get("cache_hit")) for task in tasks)
    durations = [
        (task.completed_at - task.started_at).total_seconds()
        for task in tasks
        if task.started_at and task.completed_at
    ]
    active_by_worker: dict[str, tuple[float, int]] = {}
    active = session.scalars(
        select(Task).where(Task.state.in_([TaskState.SCHEDULED.value, TaskState.RUNNING.value]))
    ).all()
    for task in active:
        if task.worker_id:
            cpu, memory = active_by_worker.get(task.worker_id, (0.0, 0))
            active_by_worker[task.worker_id] = (cpu + task.cpu, memory + task.memory_mb)
    now = utcnow()
    license_wait_seconds = sum(task.license_wait_seconds for task in tasks)
    for task in tasks:
        if task.license_wait_started_at:
            started = task.license_wait_started_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=UTC)
            license_wait_seconds += max((now - started).total_seconds(), 0)
    total_cpu = sum(worker.cpu_capacity for worker in workers if worker.healthy)
    cpu_available = sum(
        max(worker.cpu_capacity - active_by_worker.get(worker.id, (0.0, 0))[0], 0)
        for worker in workers
        if worker.healthy
    )
    retry_count = (
        session.scalar(
            select(func.count())
            .select_from(ExecutionAttempt)
            .where(ExecutionAttempt.outcome == "FAILED")
        )
        or 0
    )
    recovery_count = (
        session.scalar(
            select(func.count())
            .select_from(SystemEvent)
            .where(SystemEvent.event_type.in_(["worker.task_recovered", "worker.task_rescheduled"]))
        )
        or 0
    )
    queue_waits = [
        (task.started_at - task.created_at).total_seconds() for task in tasks if task.started_at
    ]
    return {
        "submitted_batches": session.scalar(select(func.count()).select_from(Batch)) or 0,
        "pending_tasks": sum(
            states.get(state, 0)
            for state in [TaskState.PENDING.value, TaskState.READY.value, TaskState.RETRYING.value]
        ),
        "running_tasks": states.get(TaskState.RUNNING.value, 0),
        "successful_tasks": states.get(TaskState.SUCCEEDED.value, 0),
        "failed_tasks": states.get(TaskState.FAILED.value, 0),
        "retry_count": retry_count,
        "tasks_by_state": states,
        "submitted_tasks": len(tasks),
        "scheduling_decisions": decisions,
        "artifact_cache_hits": cache_hits,
        "artifact_cache_hit_rate": cache_hits / len(tasks) if tasks else 0,
        "recovery_count": recovery_count,
        "worker_count": len(workers),
        "healthy_workers": sum(worker.healthy for worker in workers),
        "worker_cpu_available": cpu_available,
        "worker_cpu_utilization": (total_cpu - cpu_available) / total_cpu if total_cpu else 0,
        "worker_memory_available_mb": sum(
            max(worker.memory_mb - active_by_worker.get(worker.id, (0, 0))[1], 0)
            for worker in workers
            if worker.healthy
        ),
        "mean_execution_seconds": sum(durations) / len(durations) if durations else 0,
        "mean_queue_wait_seconds": sum(queue_waits) / len(queue_waits) if queue_waits else 0,
        "license_wait_seconds": license_wait_seconds,
    }


@app.get("/metrics", dependencies=[Depends(require_auth)])
def prometheus_metrics(session: Session = Depends(get_session)) -> PlainTextResponse:
    registry = CollectorRegistry()
    task_gauge = Gauge("cirrus_tasks", "Tasks by lifecycle state", ["state"], registry=registry)
    batch_gauge = Gauge(
        "cirrus_batches_submitted", "Persisted simulation batches", registry=registry
    )
    worker_gauge = Gauge("cirrus_workers", "Workers by health state", ["state"], registry=registry)
    cpu_utilization = Gauge(
        "cirrus_worker_cpu_utilization_ratio", "Reserved worker CPU ratio", registry=registry
    )
    license_gauge = Gauge(
        "cirrus_license_tokens_available",
        "Free simulated license tokens",
        ["license"],
        registry=registry,
    )
    decision_gauge = Gauge(
        "cirrus_scheduling_decisions_total", "Persisted scheduling decisions", registry=registry
    )
    retry_gauge = Gauge(
        "cirrus_task_retries_total", "Persisted failed execution attempts", registry=registry
    )
    recovery_gauge = Gauge(
        "cirrus_recoveries_total", "Recovered or rescheduled tasks", registry=registry
    )
    cache_gauge = Gauge(
        "cirrus_artifact_cache_hit_rate",
        "Fraction of submitted tasks from cache",
        registry=registry,
    )
    queue_wait_gauge = Gauge(
        "cirrus_queue_wait_seconds_average", "Mean start-to-submit delay", registry=registry
    )
    execution_gauge = Gauge(
        "cirrus_execution_seconds_average", "Mean completed task runtime", registry=registry
    )
    license_wait_gauge = Gauge(
        "cirrus_license_wait_seconds_total", "Accumulated license wait time", registry=registry
    )
    for state, count in session.execute(select(Task.state, func.count()).group_by(Task.state)):
        task_gauge.labels(state=state.lower()).set(count)
    for healthy, count in session.execute(
        select(Worker.healthy, func.count()).group_by(Worker.healthy)
    ):
        worker_gauge.labels(state="healthy" if healthy else "unhealthy").set(count)
    for name in get_settings().license_pools:
        license_gauge.labels(license=name).set(available(session, name))
    decision_gauge.set(session.scalar(select(func.count()).select_from(SchedulingDecision)) or 0)
    summary = execution_metrics(session)
    batch_gauge.set(summary["submitted_batches"])
    cpu_utilization.set(summary["worker_cpu_utilization"])
    retry_gauge.set(summary["retry_count"])
    recovery_gauge.set(summary["recovery_count"])
    cache_gauge.set(summary["artifact_cache_hit_rate"])
    queue_wait_gauge.set(summary["mean_queue_wait_seconds"])
    execution_gauge.set(summary["mean_execution_seconds"])
    license_wait_gauge.set(summary["license_wait_seconds"])
    return PlainTextResponse(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/v1/artifacts", dependencies=[Depends(require_auth)])
def list_artifacts(
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(
        select(Artifact).order_by(Artifact.created_at.desc()).offset(offset).limit(limit)
    ).all()
    total = session.scalar(select(func.count()).select_from(Artifact)) or 0
    return {
        "items": [
            {
                "hash": row.hash,
                "path": row.path,
                "size_bytes": row.size_bytes,
                "media_type": row.media_type,
                "metadata": row.metadata_json,
                "created_at": row.created_at,
            }
            for row in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@app.post("/api/v1/benchmarks/run", dependencies=[Depends(require_auth)])
def run_benchmark(
    candidates: int = Query(default=50, ge=1, le=1000),
    seed: int = Query(default=2026, ge=0),
) -> dict:
    from benchmarks.run import simulate

    results = [
        simulate(strategy, candidates, seed)
        for strategy in ("fifo", "round_robin", "cars", "kubernetes")
    ]
    return {
        "benchmark_type": "simulated_discrete_event",
        "seed": seed,
        "candidate_count": candidates,
        "results": results,
        "note": "Deterministic local simulation. It is not a Kubernetes cluster measurement.",
    }


static_dir = Path(__file__).parent / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="dashboard")
