import logging
import socket
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import timedelta

from sqlalchemy import select

from app.adapters import execute_adapter
from app.artifacts.store import ArtifactStore, input_fingerprint
from app.core.config import get_settings
from app.database.session import SessionLocal, init_db
from app.licensing.manager import heartbeat as heartbeat_license
from app.licensing.manager import release
from app.models import (
    Batch,
    Candidate,
    ExecutionAttempt,
    SystemEvent,
    Task,
    TaskState,
    Worker,
    utcnow,
)
from app.queue.publisher import publish_event
from app.scheduler.engine import dispatch, recover_stale, refresh_ready

logger = logging.getLogger("cirrus.worker")


def _register(
    worker_id: str, cpu: float, memory_mb: int, concurrency: int, tools: list[str]
) -> None:
    with SessionLocal() as session:
        worker = session.get(Worker, worker_id)
        if worker is None:
            worker = Worker(
                id=worker_id,
                cpu_capacity=cpu,
                memory_mb=memory_mb,
                max_concurrency=concurrency,
                tools=tools,
                healthy=True,
            )
            session.add(worker)
        else:
            worker.cpu_capacity = cpu
            worker.memory_mb = memory_mb
            worker.max_concurrency = concurrency
            worker.tools = tools
            worker.healthy = True
            worker.last_heartbeat = utcnow()
        session.commit()


def _execute(task_id: str, worker_id: str) -> None:
    with SessionLocal() as session:
        task = session.get(Task, task_id)
        if task is None or task.state != TaskState.RUNNING.value or task.worker_id != worker_id:
            return
        attempt_number = task.attempt
        kind, adapter, payload = task.kind, task.adapter, dict(task.payload)
        execution_attempt = ExecutionAttempt(
            task_id=task.id, worker_id=worker_id, attempt=attempt_number, outcome="RUNNING"
        )
        session.add(execution_attempt)
        session.commit()

    try:
        result = execute_adapter(adapter, kind, payload, attempt_number)
        with SessionLocal() as session:
            task = session.get(Task, task_id)
            attempt_row = session.scalar(
                select(ExecutionAttempt)
                .where(
                    ExecutionAttempt.task_id == task_id,
                    ExecutionAttempt.attempt == attempt_number,
                    ExecutionAttempt.outcome == "RUNNING",
                )
                .order_by(ExecutionAttempt.id.desc())
            )
            if task is None or task.state != TaskState.RUNNING.value or task.worker_id != worker_id:
                return
            fingerprint = input_fingerprint(task.kind, task.adapter, task.payload)
            digest = ArtifactStore().put(session, result, {"input_fingerprint": fingerprint})
            task.result = {**result, "candidate_id": task.candidate_id}
            task.artifact_hash = digest
            task.state = TaskState.SUCCEEDED.value
            task.completed_at = utcnow()
            task.error = None
            task.worker_id = None
            release(session, task.id)
            if attempt_row:
                attempt_row.outcome = "SUCCEEDED"
                attempt_row.completed_at = utcnow()
            session.add(
                SystemEvent(
                    event_type="task.succeeded",
                    batch_id=task.batch_id,
                    task_id=task.id,
                    worker_id=worker_id,
                    details={"attempt": attempt_number, "artifact_hash": digest},
                )
            )
            publish_event(
                "task.succeeded",
                {"batch_id": task.batch_id, "task_id": task.id, "worker_id": worker_id},
            )
            batch = session.get(Batch, task.batch_id)
            candidate = session.get(Candidate, task.candidate_id)
            if candidate and task.kind == "evaluation":
                candidate.status = "SUCCEEDED"
                candidate.result = result
            if (
                batch
                and candidate
                and batch.pruning_enabled
                and task.kind == "screen"
                and float(result.get("score", 0)) < batch.pruning_threshold
            ):
                candidate.status = "PRUNED"
                candidate.rejection_reason = (
                    f"Screening score {result.get('score')} below threshold "
                    f"{batch.pruning_threshold}"
                )
                downstream = session.scalars(
                    select(Task).where(
                        Task.candidate_id == candidate.id,
                        Task.id != task.id,
                        Task.state.in_(
                            [
                                TaskState.PENDING.value,
                                TaskState.READY.value,
                                TaskState.RETRYING.value,
                                TaskState.SCHEDULED.value,
                            ]
                        ),
                    )
                ).all()
                for later in downstream:
                    if later.state == TaskState.SCHEDULED.value:
                        release(session, later.id)
                        later.worker_id = None
                    later.state = TaskState.CANCELLED.value
                    later.error = candidate.rejection_reason
            refresh_ready(session)
            session.commit()
    except Exception as exc:
        logger.exception(
            "Task execution failed", extra={"task_id": task_id, "worker_id": worker_id}
        )
        with SessionLocal() as session:
            task = session.get(Task, task_id)
            attempt_row = session.scalar(
                select(ExecutionAttempt)
                .where(
                    ExecutionAttempt.task_id == task_id,
                    ExecutionAttempt.attempt == attempt_number,
                    ExecutionAttempt.outcome == "RUNNING",
                )
                .order_by(ExecutionAttempt.id.desc())
            )
            if (
                task is not None
                and task.state == TaskState.RUNNING.value
                and task.worker_id == worker_id
            ):
                task.error = str(exc)[:2000]
                task.worker_id = None
                release(session, task.id)
                now = utcnow()
                if attempt_row:
                    attempt_row.outcome = "FAILED"
                    attempt_row.error = task.error
                    attempt_row.completed_at = now
                if task.attempt < get_settings().max_task_attempts:
                    task.state = TaskState.RETRYING.value
                    task.available_at = now + timedelta(seconds=min(2**task.attempt, 60))
                    event_type = "task.retrying"
                else:
                    task.state = TaskState.FAILED.value
                    task.completed_at = now
                    event_type = "task.failed"
                    candidate = session.get(Candidate, task.candidate_id)
                    if candidate:
                        candidate.status = "FAILED"
                        candidate.rejection_reason = f"Task {task.kind} failed: {task.error}"
                session.add(
                    SystemEvent(
                        event_type=event_type,
                        batch_id=task.batch_id,
                        task_id=task.id,
                        worker_id=worker_id,
                        details={"attempt": attempt_number, "error": task.error},
                    )
                )
                publish_event(
                    event_type,
                    {
                        "batch_id": task.batch_id,
                        "task_id": task.id,
                        "worker_id": worker_id,
                        "attempt": str(attempt_number),
                        "error": task.error or "",
                    },
                )
                refresh_ready(session)
                session.commit()


def execute_task(task_id: str, worker_id: str) -> bool:
    """Run one pre-scheduled task, used by Kubernetes Jobs."""
    init_db()
    with SessionLocal() as session:
        task = session.get(Task, task_id)
        if task is None or task.state != TaskState.SCHEDULED.value or task.worker_id != worker_id:
            return False
        task.state = TaskState.RUNNING.value
        task.started_at = utcnow()
        task.attempt += 1
        worker = session.get(Worker, worker_id)
        if worker:
            worker.last_heartbeat = utcnow()
        session.commit()
    _execute(task_id, worker_id)
    return True


def run_worker(
    worker_id: str,
    stop: threading.Event,
    cpu: float = 2,
    memory_mb: int = 4096,
    concurrency: int = 2,
    tools: list[str] | None = None,
    poll_seconds: float = 0.25,
) -> None:
    init_db()
    _register(worker_id, cpu, memory_mb, concurrency, tools or ["synthetic"])
    futures: dict[Future[None], str] = {}
    with ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix=worker_id) as executor:
        while not stop.is_set():
            futures = {future: task_id for future, task_id in futures.items() if not future.done()}
            with SessionLocal() as session:
                worker = session.get(Worker, worker_id)
                if worker:
                    worker.last_heartbeat = utcnow()
                    worker.healthy = True
                    running = session.scalars(
                        select(Task).where(
                            Task.worker_id == worker_id, Task.state == TaskState.RUNNING.value
                        )
                    ).all()
                    for task in running:
                        heartbeat_license(session, task.id)
                    reserved = session.scalars(
                        select(Task).where(
                            Task.worker_id == worker_id,
                            Task.state == TaskState.SCHEDULED.value,
                        )
                    ).all()
                    for task in reserved:
                        heartbeat_license(session, task.id)
                    session.commit()
                recover_stale(session)
                dispatch(session)
                slots = concurrency - len(futures)
                if slots > 0:
                    scheduled = session.scalars(
                        select(Task)
                        .where(
                            Task.worker_id == worker_id,
                            Task.state == TaskState.SCHEDULED.value,
                        )
                        .order_by(Task.created_at, Task.id)
                        .limit(slots)
                    ).all()
                    launch_ids = []
                    for task in scheduled:
                        task.state = TaskState.RUNNING.value
                        task.started_at = utcnow()
                        task.attempt += 1
                        launch_ids.append(task.id)
                    session.commit()
                    for task_id in launch_ids:
                        future = executor.submit(_execute, task_id, worker_id)
                        futures[future] = task_id
            stop.wait(poll_seconds)


def start_worker_pool(
    count: int = 2, cpu: float = 2, memory_mb: int = 4096, concurrency: int = 2
) -> threading.Event:
    stop = threading.Event()
    host = socket.gethostname()
    threads = []
    for index in range(count):
        worker_id = f"{host}-{index + 1}"
        thread = threading.Thread(
            target=run_worker,
            kwargs={
                "worker_id": worker_id,
                "stop": stop,
                "cpu": cpu,
                "memory_mb": memory_mb,
                "concurrency": concurrency,
            },
            daemon=True,
            name=worker_id,
        )
        thread.start()
        threads.append(thread)
    return stop
