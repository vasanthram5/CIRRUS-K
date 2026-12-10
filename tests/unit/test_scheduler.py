from app.models import Batch, Candidate, SchedulingDecision, Task, TaskState, Worker
from app.scheduler.engine import dispatch


def test_cars_skips_resource_incompatible_worker_and_persists_reason(db):
    batch = Batch(name="scheduler", scheduler="cars")
    db.add(batch)
    db.flush()
    candidate = Candidate(batch_id=batch.id, name="candidate")
    db.add(candidate)
    db.flush()
    task = Task(
        batch_id=batch.id,
        candidate_id=candidate.id,
        kind="em",
        adapter="synthetic",
        cpu=2,
        memory_mb=1024,
        required_tools=["synthetic"],
    )
    db.add(task)
    db.add_all(
        [
            Worker(
                id="small", cpu_capacity=1, memory_mb=512, max_concurrency=1, tools=["synthetic"]
            ),
            Worker(
                id="large", cpu_capacity=4, memory_mb=4096, max_concurrency=2, tools=["synthetic"]
            ),
        ]
    )
    db.commit()

    assert dispatch(db) == 1
    db.refresh(task)
    assert task.worker_id == "large"
    assert task.state == TaskState.SCHEDULED.value
    decision = db.query(SchedulingDecision).filter_by(task_id=task.id).one()
    assert "small" in decision.rejected
    assert decision.score is not None
