from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.main import app
from app.models import Task, TaskState
from app.scheduler.engine import dispatch
from app.workers.runtime import _execute


def _body(fail_first_attempts=0):
    return {
        "name": "integration",
        "scheduler": "cars",
        "synthetic_duration_seconds": 0,
        "fail_first_attempts": fail_first_attempts,
        "candidates": [
            {"name": "same-a", "parameters": {"resistance": 1200}},
            {"name": "same-b", "parameters": {"resistance": 1200}},
        ],
    }


def test_batch_executes_dag_and_reuses_identical_artifacts():
    client = TestClient(app)
    created = client.post("/api/v1/batches", json=_body())
    assert created.status_code == 201
    batch_id = created.json()["id"]
    worker_response = client.post(
        "/api/v1/workers",
        json={
            "id": "integration-worker",
            "cpu_capacity": 8,
            "memory_mb": 8192,
            "max_concurrency": 1,
            "tools": ["synthetic"],
        },
    )
    assert worker_response.status_code == 200

    for _ in range(60):
        with SessionLocal() as session:
            dispatch(session)
            task = session.scalar(
                select(Task)
                .where(Task.batch_id == batch_id, Task.state == TaskState.SCHEDULED.value)
                .order_by(Task.created_at, Task.id)
                .limit(1)
            )
            if task:
                task.state = TaskState.RUNNING.value
                task.started_at = task.created_at
                task.attempt += 1
                task_id = task.id
                session.commit()
            else:
                task_id = None
        if task_id:
            _execute(task_id, "integration-worker")
        status_response = client.get(f"/api/v1/batches/{batch_id}")
        tasks = [
            task
            for candidate in status_response.json()["candidates"]
            for task in candidate["tasks"]
        ]
        if tasks and all(task["state"] in {"SUCCEEDED", "FAILED", "CANCELLED"} for task in tasks):
            break
    assert tasks
    assert all(task["state"] == "SUCCEEDED" for task in tasks)
    assert any(task["result"].get("cache_hit") for task in tasks)
    assert client.get("/api/v1/metrics").json()["artifact_cache_hits"] > 0
    assert client.get("/api/v1/events").status_code == 200
    prometheus = client.get("/metrics")
    assert prometheus.status_code == 200
    assert "cirrus_license_wait_seconds_total" in prometheus.text


def test_retry_failure_is_bounded_and_transient_failures_recover():
    client = TestClient(app)
    retry_body = _body(fail_first_attempts=1)
    retry_body["candidates"] = retry_body["candidates"][:1]
    response = client.post("/api/v1/batches", json=retry_body)
    batch_id = response.json()["id"]
    client.post(
        "/api/v1/workers",
        json={
            "id": "retry-worker",
            "cpu_capacity": 4,
            "memory_mb": 4096,
            "max_concurrency": 1,
            "tools": ["synthetic"],
        },
    )
    with SessionLocal() as session:
        dispatch(session)
        task = session.scalar(
            select(Task).where(Task.batch_id == batch_id, Task.state == TaskState.SCHEDULED.value)
        )
        task.state = TaskState.RUNNING.value
        task.worker_id = "retry-worker"
        task.attempt = 1
        task_id = task.id
        session.commit()
    _execute(task_id, "retry-worker")
    with SessionLocal() as session:
        task = session.get(Task, task_id)
        assert task.state == TaskState.RETRYING.value
        task.available_at = task.created_at
        session.commit()
        dispatch(session)
        task = session.get(Task, task_id)
        assert task.state == TaskState.SCHEDULED.value
        task.state = TaskState.RUNNING.value
        task.attempt = 2
        session.commit()
    _execute(task_id, "retry-worker")
    with SessionLocal() as session:
        assert session.get(Task, task_id).state == TaskState.SUCCEEDED.value


def test_pruning_preserves_screen_result_and_records_candidate_reason():
    client = TestClient(app)
    body = _body()
    body["candidates"] = body["candidates"][:1]
    body["pruning_enabled"] = True
    body["pruning_threshold"] = 1.0
    batch = client.post("/api/v1/batches", json=body).json()
    client.post(
        "/api/v1/workers",
        json={
            "id": "pruning-worker",
            "cpu_capacity": 4,
            "memory_mb": 4096,
            "max_concurrency": 1,
            "tools": ["synthetic"],
        },
    )
    with SessionLocal() as session:
        dispatch(session)
        task = session.scalar(
            select(Task)
            .where(Task.batch_id == batch["id"], Task.state == TaskState.SCHEDULED.value)
            .order_by(Task.created_at, Task.id)
        )
        task.state = TaskState.RUNNING.value
        task.worker_id = "pruning-worker"
        task.attempt = 1
        task_id = task.id
        session.commit()
    _execute(task_id, "pruning-worker")
    result = client.get(f"/api/v1/batches/{batch['id']}").json()["candidates"][0]
    assert result["status"] == "PRUNED"
    assert result["rejection_reason"]
    screen = next(task for task in result["tasks"] if task["kind"] == "screen")
    downstream = [task for task in result["tasks"] if task["kind"] != "screen"]
    assert screen["state"] == "SUCCEEDED"
    assert all(task["state"] == "CANCELLED" for task in downstream)


def test_api_token_protects_control_plane(monkeypatch):
    monkeypatch.setattr(get_settings(), "api_token", "test-token")
    client = TestClient(app)
    assert client.get("/api/v1/workers").status_code == 401
    assert (
        client.get("/api/v1/workers", headers={"Authorization": "Bearer test-token"}).status_code
        == 200
    )
    monkeypatch.setattr(get_settings(), "api_token", "")
