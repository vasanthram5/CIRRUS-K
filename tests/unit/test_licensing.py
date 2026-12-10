from app.core.config import get_settings
from app.licensing.manager import acquire, available, release
from app.models import Batch, Candidate, Task, TaskState


def _task(session, name):
    batch = Batch(name=f"batch-{name}")
    session.add(batch)
    session.flush()
    candidate = Candidate(batch_id=batch.id, name=name)
    session.add(candidate)
    session.flush()
    task = Task(
        batch_id=batch.id,
        candidate_id=candidate.id,
        kind="em",
        state=TaskState.READY.value,
        license_name="test_license",
    )
    session.add(task)
    session.flush()
    return task


def test_license_pool_never_overallocates_and_releases(db, monkeypatch):
    monkeypatch.setitem(get_settings().license_pools, "test_license", 1)
    first = _task(db, "first")
    second = _task(db, "second")
    assert available(db, "test_license") == 1
    assert acquire(db, first)
    assert available(db, "test_license") == 0
    assert not acquire(db, second)
    release(db, first.id)
    assert available(db, "test_license") == 1
