#!/usr/bin/env python3
"""Synthesize and route the digital PHY with the repository's pinned klt."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

from klt_run import resolve_gated_klt

ROOT = Path(__file__).resolve().parent.parent
SYNTH_REQUEST = Path("flow/request-usb-utmi-phy-synth.json")
ROUTE_REQUEST = Path("flow/request-usb-utmi-phy-par.json")


def stage_netlist(root: Path, synthesis: dict) -> None:
    netlist = synthesis["netlist_path"]
    if netlist["scope"] != "repo" or not netlist["path"]:
        raise ValueError("synthesis did not produce a repository-relative netlist")
    source = (root / netlist["path"]).resolve()
    if not source.is_relative_to(root):
        raise ValueError("synthesis netlist is outside the repository")
    request = json.loads((root / ROUTE_REQUEST).read_text())
    target = root / ROUTE_REQUEST.parent / request["netlist"]
    shutil.copyfile(source, target)


def main() -> int:
    klt = resolve_gated_klt()
    synthesis = subprocess.run(
        klt + ["synthesize", str(SYNTH_REQUEST), "--format", "json"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        text=True,
    )
    if synthesis.returncode:
        print(synthesis.stdout, file=sys.stderr, end="")
        return synthesis.returncode
    try:
        stage_netlist(ROOT, json.loads(synthesis.stdout))
    except (KeyError, OSError, ValueError) as exc:
        print(f"error: cannot stage the synthesized netlist: {exc}", file=sys.stderr)
        return 1
    return subprocess.run(
        klt + ["place-and-route", str(ROUTE_REQUEST), "--format", "json"],
        cwd=ROOT,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
