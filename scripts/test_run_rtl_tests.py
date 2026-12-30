#!/usr/bin/env python3
"""Self-test for ``scripts/run_rtl_tests.py`` (``npm run test``).

A stub klt records each invocation, so discovery, gate exclusion and
fail-fast are exercised without klt, a simulator or the PDK.

Usage:
    python3 scripts/test_run_rtl_tests.py
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import run_rtl_tests as runner  # noqa: E402

# Appends its arguments to the log named by argv[1]; exits 3 for a `*-fail.json`.
STUB = (
    "import sys\n"
    "open(sys.argv[1], 'a').write(' '.join(sys.argv[2:]) + '\\n')\n"
    "raise SystemExit(3 if any(a.endswith('-fail.json') for a in sys.argv) else 0)\n"
)


class RunRtlTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="run-rtl-selftest-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "verification").mkdir()
        (self.root / "rtl.v").write_text("")
        (self.root / "stub.py").write_text(STUB)
        self.log = self.root / "log"
        klt = [sys.executable, str(self.root / "stub.py"), str(self.log)]
        patcher = patch.object(runner, "resolve_gated_klt", return_value=klt)
        self.resolve = patcher.start()
        self.addCleanup(patcher.stop)

    def add(self, name: str, source: str = "../rtl.v"):
        module = "test_" + name.replace("-", "_")
        (self.root / "verification" / f"{module}.py").write_text("")
        request = {"sources": [source], "testbench": {"module": module}}
        path = self.root / "verification" / f"request-{name}.json"
        path.write_text(json.dumps(request))

    def invoked(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def expected(self, *names: str) -> list[str]:
        return [
            f"functional-verification verification/request-{n}.json --format json"
            for n in names
        ]

    def test_new_requests_are_discovered_in_order_and_gate_requests_skipped(self):
        self.add("b")
        self.add("a")
        self.add("a-gate", ".pdk-models/primitives.v")
        self.assertEqual(runner.main(self.root), 0)
        self.assertEqual(self.invoked(), self.expected("a", "b"))
        self.resolve.assert_called_once_with()

    def test_first_failure_stops_the_suite_with_its_status(self):
        for name in ("a", "b-fail", "c"):
            self.add(name)
        self.assertEqual(runner.main(self.root), 3)
        self.assertEqual(self.invoked(), self.expected("a", "b-fail"))

    def test_nothing_to_run_and_a_failed_audit_are_failures(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(runner.main(self.root), 1)
            self.add("a", "../missing.v")
            self.assertEqual(runner.main(self.root), 1)
        self.assertEqual(self.invoked(), [])

    def test_npm_test_is_this_runner(self):
        package = json.loads((SCRIPT_DIR.parent / "package.json").read_text())
        self.assertEqual(package["scripts"]["test"], "python3 scripts/run_rtl_tests.py")


if __name__ == "__main__":
    unittest.main(verbosity=2)
