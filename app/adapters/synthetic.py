import hashlib
import random
import time
from typing import Any


def execute(kind: str, payload: dict[str, Any], attempt: int) -> dict[str, Any]:
    delay = float(payload.get("duration_seconds", 0))
    if delay:
        time.sleep(delay)
    if attempt <= int(payload.get("fail_first_attempts", 0)):
        raise RuntimeError(f"Injected transient failure on attempt {attempt}")
    failure_probability = float(payload.get("failure_probability", 0))
    seed = int(
        hashlib.sha256(f"{payload.get('seed', '')}:{kind}:{attempt}".encode()).hexdigest()[:8], 16
    )
    if random.Random(seed).random() < failure_probability:
        raise RuntimeError("Synthetic deterministic failure")
    fingerprint = hashlib.sha256(f"{kind}:{payload.get('parameters', {})}".encode()).hexdigest()
    score = int(fingerprint[:8], 16) / 0xFFFFFFFF
    return {
        "kind": kind,
        "score": round(score, 6),
        "simulated": True,
        "duration_seconds": delay,
    }
