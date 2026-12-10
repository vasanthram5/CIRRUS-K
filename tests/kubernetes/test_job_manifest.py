from app.models import Task
from app.orchestration.kubernetes import _job_manifest


def test_job_manifest_pins_task_resources_to_selected_worker_node():
    import kubernetes.client as client

    task = Task(
        id="a4d951cf-7e2c-4a2d-b233-16ebee98bb2c",
        worker_id="k8s-kind-worker",
        cpu=1.5,
        memory_mb=768,
        attempt=0,
    )
    manifest = _job_manifest(client, task, "cirrus-k", "cirrus-k:test")
    assert manifest.spec.template.spec.node_selector == {"kubernetes.io/hostname": "kind-worker"}
    container = manifest.spec.template.spec.containers[0]
    assert container.resources.requests == {"cpu": "1.5", "memory": "768Mi"}
    assert container.args == ["--task-id", task.id, "--worker-id", task.worker_id]
    assert manifest.spec.backoff_limit == 0
