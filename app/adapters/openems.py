import shutil
import subprocess
import sys
from pathlib import Path


def execute(script: Path | str) -> dict[str, str]:
    executable = shutil.which("openEMS")
    if executable is None:
        raise RuntimeError("openEMS executable not found; use the synthetic adapter for local runs")
    root = Path(__file__).resolve().parents[2] / "workloads" / "openems"
    requested = Path(script)
    script_path = (
        (root / requested).resolve() if not requested.is_absolute() else requested.resolve()
    )
    if not script_path.is_relative_to(root.resolve()) or not script_path.is_file():
        raise ValueError("openEMS script must be an existing file under workloads/openems")
    result = subprocess.run(
        [sys.executable, str(script_path), "--openems", executable],
        capture_output=True,
        text=True,
        timeout=1800,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr[-2000:] or f"openEMS exited with {result.returncode}")
    return {"stdout": result.stdout, "script": script_path.name}
