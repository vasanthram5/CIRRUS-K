"""Optional openEMS microstrip geometry smoke example; requires openEMS Python modules."""

import argparse
from pathlib import Path

from CSXCAD import ContinuousStructure
from openEMS import openEMS


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--openems", help="Detected openEMS binary (the Python API invokes its solver)")
    args = parser.parse_args()
    output = Path("openems-microstrip-run")
    fdtd = openEMS(EndCriteria=1e-4)
    fdtd.SetGaussExcitation(2.4e9, 1.0e9)
    fdtd.SetBoundaryCond(["PML_8"] * 6)
    geometry = ContinuousStructure()
    fdtd.SetCSX(geometry)
    grid = geometry.GetGrid()
    grid.SetDeltaUnit(1e-3)
    grid.AddLine("x", [-5, 0, 5, 20])
    grid.AddLine("y", [-5, 0, 1.6, 10])
    grid.AddLine("z", [-2, 0, 1.6, 5])
    geometry.AddMetal("PEC")
    geometry.AddBox("PEC", priority=10, start=[0, 0, 0], stop=[15, 1.6, 0.035])
    fdtd.Run(str(output), cleanup=True)
    print(f"openEMS run complete: {output.resolve()}")


if __name__ == "__main__":
    main()

