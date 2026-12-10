import logging
import math
import threading
from datetime import timedelta
from typing import Any

from sqlalchemy import select

from app.core.config import get_settings
from app.database.session import SessionLocal, init_db
from app.licensing.manager import heartbeat as heartbeat_license
from app.models import Candidate, SystemEvent, Task, TaskState, Worker, utcnow
from app.scheduler.engine import dispatch, recover_stale

logger = logging.getLogger("cirrus.kubernetes")


def _quantity_cpu(value: str) -> float:
    return float(value[:-1]) / 1000 if value.endswith("m") else float(value)


def _quantity_memory_mb(value: str) -> int:
    units = {"Ki": 1 / 1024, "Mi": 1, "Gi": 1024, "Ti": 1024 * 1024}
    for suffix, multiplier in units.items():
        if value.endswith(suffix):
            return max(1, int(float(value[: -len(suffix)]) * multiplier))
    return max(1, math.ceil(int(value) / (1024 * 1024)))


def _load_client():
    try:
        from kubernetes import client, config
    except ImportError as exc:
        raise RuntimeError(
            "Install CIRRUS-K with the 'kubernetes' extra to run the controller"
        ) from exc
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    return client


def _sync_workers(core_api: Any, namespace: str) -> None:
    with SessionLocal() as session:
        nodes = core_api.list_node().items
        present = set()
        for node in nodes:
            node_name = node.metadata.name
            worker_id = f"k8s-{node_name}"
            present.add(worker_id)
            allocatable = node.status.allocatable or {}
            cpu = max(_quantity_cpu(allocatable.get("cpu", "1")), 0.25)
            memory = max(_quantity_memory_mb(allocatable.get("memory", "1024Mi")), 256)
            labels = node.metadata.labels or {}
            tools = [
                item.strip()
                for item in labels.get("cirrus-k.io/tools", "synthetic").split(",")
                if item.strip()
            ]
            worker = session.get(Worker, worker_id)
            if worker is None:
                worker = Worker(
                    id=worker_id,
                    cpu_capacity=cpu,
                    memory_mb=memory,
                    max_concurrency=max(1, int(cpu)),
                    tools=tools,
                )
                session.add(worker)
            worker.cpu_capacity = cpu
            worker.memory_mb = memory
            worker.max_concurrency = max(1, int(cpu))
            worker.tools = tools
            worker.healthy = True
            worker.last_heartbeat = utcnow()
            worker.metadata_json = {"node": node_name, "labels": labels}
        workers = session.scalars(select(Worker).where(Worker.id.like("k8s-%"))).all()
        for worker in workers:
            if worker.id not in present:
                worker.last_heartbeat = utcnow() - timedelta(
                    seconds=get_settings().worker_stale_seconds + 1
                )
        session.commit()


def _job_manifest(client: Any, task: Task, namespace: str, image: str) -> dict[str, Any]:
    worker = task.worker_id or ""
    node_name = worker.removeprefix("k8s-")
    attempt = task.attempt + 1
    job_name = f"cirrus-{task.id.replace('-', '')[:16]}-a{attempt}"
    return client.V1Job(
        metadata=client.V1ObjectMeta(
            name=job_name,
            namespace=namespace,
            labels={
                "app": "cirrus-task",
                "cirrus-k.io/task-id": task.id,
                "cirrus-k.io/attempt": str(attempt),
            },
        ),
        spec=client.V1JobSpec(
            backoff_limit=0,
            ttl_seconds_after_finished=3600,
            template=client.V1PodTemplateSpec(
                metadata=client.V1ObjectMeta(labels={"app": "cirrus-task"}),
                spec=client.V1PodSpec(
                    restart_policy="Never",
                    node_selector={"kubernetes.io/hostname": node_name},
                    security_context=client.V1PodSecurityContext(
                        run_as_non_root=True,
                        seccomp_profile=client.V1SeccompProfile(type="RuntimeDefault"),
                    ),
                    containers=[
                        client.V1Container(
                            name="task",
                            image=image,
                            image_pull_policy="IfNotPresent",
                            command=["cirrus", "execute-task"],
                            args=["--task-id", task.id, "--worker-id", worker],
                            env_from=[
                                client.V1EnvFromSource(
                                    config_map_ref=client.V1ConfigMapEnvSource(name="cirrus-config")
                                )
                            ],
                            env=[
                                client.V1EnvVar(
                                    name="CIRRUS_DATABASE_URL",
                                    value_from=client.V1EnvVarSource(
                                        secret_key_ref=client.V1SecretKeySelector(
                                            name="cirrus-secrets", key="database-url"
                                        )
                                    ),
                                ),
                                client.V1EnvVar(
                                    name="CIRRUS_OBJECT_ACCESS_KEY",
                                    value_from=client.V1EnvVarSource(
                                        secret_key_ref=client.V1SecretKeySelector(
                                            name="cirrus-secrets", key="object-access-key"
                                        )
                                    ),
                                ),
                                client.V1EnvVar(
                                    name="CIRRUS_OBJECT_SECRET_KEY",
                                    value_from=client.V1EnvVarSource(
                                        secret_key_ref=client.V1SecretKeySelector(
                                            name="cirrus-secrets", key="object-secret-key"
                                        )
                                    ),
                                ),
                            ],
                            resources=client.V1ResourceRequirements(
                                requests={"cpu": str(task.cpu), "memory": f"{task.memory_mb}Mi"},
                                limits={"cpu": str(task.cpu), "memory": f"{task.memory_mb}Mi"},
                            ),
                            security_context=client.V1SecurityContext(
                                allow_privilege_escalation=False,
                                read_only_root_filesystem=False,
                                capabilities=client.V1Capabilities(drop=["ALL"]),
                            ),
                        )
                    ],
                ),
            ),
        ),
    )


def _recover_failed_jobs(batch_api: Any, namespace: str) -> None:
    jobs = batch_api.list_namespaced_job(namespace, label_selector="app=cirrus-task").items
    for job in jobs:
        if not (job.status and job.status.failed):
            continue
        task_id = (job.metadata.labels or {}).get("cirrus-k.io/task-id")
        if not task_id:
            continue
        with SessionLocal() as session:
            task = session.get(Task, task_id)
            if task is None or task.state not in {
                TaskState.SCHEDULED.value,
                TaskState.RUNNING.value,
            }:
                continue
            now = utcnow()
            task.error = "Kubernetes Job terminated before reporting a terminal task result"
            was_scheduled = task.state == TaskState.SCHEDULED.value
            task.worker_id = None
            if task.attempt < get_settings().max_task_attempts:
                if was_scheduled:
                    task.attempt += 1
                task.state = TaskState.RETRYING.value
                task.available_at = now
                event_type = "worker.task_recovered"
            else:
                task.state = TaskState.FAILED.value
                task.completed_at = now
                event_type = "task.failed"
                candidate = session.get(Candidate, task.candidate_id)
                if candidate:
                    candidate.status = "FAILED"
                    candidate.rejection_reason = task.error
            from app.licensing.manager import release

            release(session, task.id)
            session.add(
                SystemEvent(
                    event_type=event_type,
                    batch_id=task.batch_id,
                    task_id=task.id,
                    details={"job": job.metadata.name, "reason": task.error},
                )
            )
            session.commit()


def run_controller(
    stop: threading.Event,
    image: str,
    namespace: str = "cirrus-k",
    poll_seconds: float = 2,
) -> None:
    init_db()
    client = _load_client()
    core_api = client.CoreV1Api()
    batch_api = client.BatchV1Api()
    logger.info("Starting Kubernetes Job controller", extra={"namespace": namespace})
    while not stop.is_set():
        _sync_workers(core_api, namespace)
        _recover_failed_jobs(batch_api, namespace)
        with SessionLocal() as session:
            recover_stale(session)
            dispatch(session)
            for task in session.scalars(
                select(Task).where(
                    Task.state.in_([TaskState.SCHEDULED.value, TaskState.RUNNING.value])
                )
            ).all():
                heartbeat_license(session, task.id)
            session.commit()
            scheduled = session.scalars(
                select(Task)
                .where(Task.state == TaskState.SCHEDULED.value)
                .order_by(Task.created_at)
            ).all()
            jobs = [(task, _job_manifest(client, task, namespace, image)) for task in scheduled]
        for task, manifest in jobs:
            try:
                batch_api.create_namespaced_job(namespace, manifest)
            except client.ApiException as exc:
                if exc.status != 409:
                    logger.exception(
                        "Could not create Kubernetes Job",
                        extra={"task_id": task.id, "worker_id": task.worker_id},
                    )
        stop.wait(poll_seconds)
