from typing import Any

from app.adapters.synthetic import execute as execute_synthetic


def execute_adapter(
    adapter: str, kind: str, payload: dict[str, Any], attempt: int
) -> dict[str, Any]:
    if adapter == "synthetic":
        return execute_synthetic(kind, payload, attempt)
    if adapter == "ngspice":
        from app.adapters.ngspice import execute as execute_ngspice

        return execute_ngspice(payload.get("workdir", "."))
    if adapter == "openems":
        from app.adapters.openems import execute as execute_openems

        return execute_openems(payload["script"])
    raise ValueError(f"Unsupported adapter: {adapter}")
