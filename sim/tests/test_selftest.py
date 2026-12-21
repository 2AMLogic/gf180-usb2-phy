"""Exercise the smoke-test script without running its suite or a simulator."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path


SIM_DIR = Path(__file__).resolve().parents[1]


class SelftestTests(unittest.TestCase):
    def run_selftest(self, *options, backend="batch", ngspice_missing=False):
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp, "args")
            python = Path(tmp, "python3")
            python.write_text(
                '#!/bin/sh\n'
                'case "$1" in -m) exit 0 ;; esac\n'
                'printf "%s\\n" "$@" >> "$TRACE"\n'
                'case "$2" in --print-env) exit 0 ;; --check-env) exit "$CHECK_RC" ;; esac\n'
                'exit "$SMOKE_RC"\n'
            )
            python.chmod(0o755)
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"],
                       TRACE=str(trace), KLT_SIM_BACKEND=backend,
                       CHECK_RC="3" if ngspice_missing else "0",
                       SMOKE_RC="1" if ngspice_missing else "0")
            proc = subprocess.run(["bash", SIM_DIR / "selftest.sh", *options],
                                  env=env, text=True, capture_output=True)
            return proc, trace.read_text().splitlines()

    def smoke_args(self, *options, backend="batch", env_check="--print-env"):
        proc, trace = self.run_selftest(*options, backend=backend)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        entry = str(SIM_DIR / "run_corners.py")
        self.assertEqual(trace[:3], [entry, env_check, entry])
        return trace[3:]

    def test_full_smoke_uses_klt_and_only_records_on_request(self):
        args = ["smoke-inverter", "--backend", "klt"]
        self.assertEqual(self.smoke_args(), [*args, "--no-write"])
        self.assertEqual(self.smoke_args("--record", backend="remote"), args)

    def test_quick_smoke_is_one_point_and_justifies_a_recorded_subset(self):
        args = ["smoke-inverter", "--backend", "klt", "--corners", "tt",
                "--temps", "27", "--supply-tol", "0"]
        quick = self.smoke_args("--quick", backend="local", env_check="--check-env")
        self.assertEqual(quick, [*args, "--no-write"])
        recorded = self.smoke_args("--quick", "--record", backend="local", env_check="--check-env")
        self.assertEqual(recorded[:-1], [*args, "--subset-reason"])
        self.assertIn("single-point", recorded[-1])

    def test_local_quick_smoke_checks_ngspice_before_dispatch(self):
        for backend in ("local", "local-parallel"):
            for required in (False, True):
                with self.subTest(backend=backend, required=required):
                    flags = ("--quick", "--require-pdk") if required else ("--quick",)
                    proc, trace = self.run_selftest(*flags, backend=backend, ngspice_missing=True)
                    self.assertEqual(proc.returncode, int(required), proc.stdout + proc.stderr)
                    self.assertIn("FAIL: missing simulation prerequisites" if required else
                                  "SKIP: simulation prerequisites missing", proc.stdout)
                    self.assertEqual(trace, [str(SIM_DIR / "run_corners.py"), "--check-env"])
