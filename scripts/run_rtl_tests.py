#!/usr/bin/env python3
"""`npm run test`: run every RTL functional-verification request (issue #599).

The request list is not written down anywhere. It is discovered by
``cocotb_requests`` in ``signoff/inventories.py`` -- the classification the
sign-off item 9 inventory records -- so what this runs and what that inventory
calls an RTL request cannot drift apart. Gate-level / SDF requests need the
PDK's cell models and keep their own entry points (``verification/README.md``).

klt is resolved and pin-checked once (``klt_run.resolve_gated_klt``), then run
once per request with inherited stdout/stderr. The first failing request stops
the suite and its exit status is this script's.

Usage:
    python3 scripts/run_rtl_tests.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(SCRIPTS_DIR.parent / "signoff"))

from inventories import REPO_ROOT, AuditError, cocotb_requests  # noqa: E402
from klt_run import resolve_gated_klt  # noqa: E402


def main(root: Path = REPO_ROOT) -> int:
    try:
        requests = cocotb_requests(root)
    except AuditError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    rtl = sorted(rel for rel, info in requests.items() if info["level"] == "rtl")
    if not rtl:
        print("error: no RTL request under verification/; nothing was tested", file=sys.stderr)
        return 1
    klt = resolve_gated_klt()
    for rel in rtl:
        argv = klt + ["functional-verification", rel, "--format", "json"]
        status = subprocess.run(argv, cwd=root).returncode
        if status != 0:
            return status
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
