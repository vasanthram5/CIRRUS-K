import argparse
import logging
import threading

import uvicorn

from app.core.config import get_settings
from app.database.session import init_db
from app.workers.runtime import execute_task, run_worker


def main() -> None:
    parser = argparse.ArgumentParser(prog="cirrus", description="CIRRUS-K control plane and worker")
    subparsers = parser.add_subparsers(dest="command", required=True)
    api = subparsers.add_parser("api", help="Run the FastAPI control plane")
    api.add_argument("--host", default="127.0.0.1")
    api.add_argument("--port", type=int, default=8000)
    worker = subparsers.add_parser("worker", help="Run one or more local worker agents")
    worker.add_argument("--count", type=int, default=1)
    worker.add_argument("--cpu", type=float, default=2)
    worker.add_argument("--memory-mb", type=int, default=4096)
    worker.add_argument("--concurrency", type=int, default=2)
    worker.add_argument("--tools", default="synthetic", help="Comma-separated worker capabilities")
    worker.add_argument("--id", default="", help="Stable worker ID (for a single worker process)")
    task = subparsers.add_parser("execute-task", help="Execute one scheduler-reserved task")
    task.add_argument("--task-id", required=True)
    task.add_argument("--worker-id", required=True)
    controller = subparsers.add_parser("k8s-controller", help="Schedule tasks as Kubernetes Jobs")
    controller.add_argument("--namespace", default="cirrus-k")
    controller.add_argument("--image", required=True)
    controller.add_argument("--poll-seconds", type=float, default=2)
    args = parser.parse_args()
    logging.basicConfig(level=getattr(logging, get_settings().log_level.upper(), logging.INFO))
    if args.command == "api":
        uvicorn.run("app.main:app", host=args.host, port=args.port)
    elif args.command == "worker":
        init_db()
        stop = threading.Event()
        import socket

        host = socket.gethostname()
        threads = []
        for index in range(args.count):
            worker_id = args.id if args.id and args.count == 1 else f"{host}-{index + 1}"
            thread = threading.Thread(
                target=run_worker,
                kwargs={
                    "worker_id": worker_id,
                    "stop": stop,
                    "cpu": args.cpu,
                    "memory_mb": args.memory_mb,
                    "concurrency": args.concurrency,
                    "tools": [tool.strip() for tool in args.tools.split(",") if tool.strip()],
                },
                daemon=True,
            )
            thread.start()
            threads.append(thread)
        try:
            for thread in threads:
                thread.join()
        except KeyboardInterrupt:
            stop.set()
            for thread in threads:
                thread.join(timeout=5)
    elif args.command == "execute-task":
        success = execute_task(args.task_id, args.worker_id)
        if not success:
            raise SystemExit("Task was not scheduled to this worker")
    elif args.command == "k8s-controller":
        from app.orchestration.kubernetes import run_controller

        stop = threading.Event()
        try:
            run_controller(stop, args.image, args.namespace, args.poll_seconds)
        except KeyboardInterrupt:
            stop.set()


if __name__ == "__main__":
    main()
