import shutil
import subprocess
from pathlib import Path

RC_NETLIST = """RC transient demo
V1 in 0 PULSE(0 1 0 1n 1n 1u 2u)
R1 in out 1k
C1 out 0 1u
.tran 10n 5u
.control
run
print v(out)
.endc
.end
"""


def execute(workdir: Path | str) -> dict[str, str]:
    executable = shutil.which("ngspice")
    if executable is None:
        raise RuntimeError(
            "ngspice executable not found; install ngspice or use the synthetic adapter"
        )
    workdir = Path(workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    netlist = workdir / "rc_demo.cir"
    netlist.write_text(RC_NETLIST, encoding="utf-8")
    result = subprocess.run(
        [executable, "-b", str(netlist)], capture_output=True, text=True, timeout=300, check=False
    )
    if result.returncode:
        raise RuntimeError(result.stderr[-2000:] or f"ngspice exited with {result.returncode}")
    return {"stdout": result.stdout, "netlist": netlist.name}
