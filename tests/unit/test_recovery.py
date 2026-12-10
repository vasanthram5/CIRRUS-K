from datetime import timedelta

from app.licensing.manager import acquire
from app.models import Batch, Candidate, LicenseLease, Task, TaskState, Worker, utcnow
from app.scheduler.engine import recover_stale


def test_stale_worker_releases_lease_and_retries_uncertain_task(db):
    batch = Batch(name="recovery")
    db.add(batch)
    db.flush()
    candidate = Candidate(batch_id=batch.id, name="candidate")
    worker = Worker(
        id="stale-worker",
        cpu_capacity=2,
        memory_mb=1024,
        max_concurrency=1,
        tools=["synthetic"],
        last_heartbeat=utcnow() - timedelta(seconds=90),
    )
    db.add_all([candidate, worker])
    db.flush()
    task = Task(
        batch_id=batch.id,
        candidate_id=candidate.id,
        kind="circuit",
        state=TaskState.RUNNING.value,
        worker_id=worker.id,
        attempt=1,
        license_name="ngspice",
    )
    db.add(task)
    db.flush()
    assert acquire(db, task)
    db.commit()

    assert recover_stale(db) == 1
    db.refresh(task)
    db.refresh(worker)
    assert task.state == TaskState.RETRYING.value
    assert task.worker_id is None
    assert task.attempt == 1
    assert worker.healthy is False
    assert db.query(LicenseLease).filter_by(task_id=task.id).count() == 0
