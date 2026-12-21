"""Exercise the smoke-test script without running its suite or a simulator."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path


SIM_DIR = Path(__file__).resolve().parents[1]


class SelftestTests(unittest.TestCase):
    def smoke_args(self, *options, backend="batch", env_check="--print-env"):
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp, "args")
            python = Path(tmp, "python3")
            python.write_text(
                '#!/bin/sh\n'
                'case "$1" in -m) exit 0 ;; esac\n'
                'case "$2" in --print-env|--check-env) test "$2" = "$ENV_CHECK"; exit $? ;; esac\n'
                'printf "%s\\n" "$@" > "$TRACE"\n'
            )
            python.chmod(0o755)
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"],
                       TRACE=str(trace), KLT_SIM_BACKEND=backend, ENV_CHECK=env_check)
            proc = subprocess.run(["bash", SIM_DIR / "selftest.sh", *options],
                                  env=env, text=True, capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            entry, *args = trace.read_text().splitlines()
            self.assertEqual(Path(entry), SIM_DIR / "run_corners.py")
            return args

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
