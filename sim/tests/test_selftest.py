"""Exercise the smoke-test script without running its suite or a simulator."""

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SIM_DIR = Path(__file__).resolve().parents[1]


class SelftestTests(unittest.TestCase):
    def run_selftest(self, *options, backend="batch", missing=None, non_executable=None,
                     override=None):
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp, "args")
            Path(tmp, "dirname").symlink_to(shutil.which("dirname"))
            python = Path(tmp, "python3")
            python.write_text(
                '#!/bin/sh\n'
                'case "$1" in\n'
                '  -m) exit 0 ;;\n'
                f'  -c) exec {shlex.quote(sys.executable)} "$@" ;;\n'
                'esac\n'
                'printf "%s\\n" "$@" >> "$TRACE"\n'
                'case "$2" in\n'
                '  --print-env) exit "$PDK_RC" ;;\n'
                '  --check-env) command -v ngspice >/dev/null && exit "$PDK_RC"; exit 3 ;;\n'
                'esac\n'
                'printf "override: %s\\n" "${KLT_NGSPICE_BINARY-}"\n'
            )
            python.chmod(0o755)
            for tool in ("klt", "ngspice"):
                if tool == non_executable:
                    Path(tmp, tool).touch(mode=0o644)
                elif tool != missing:
                    Path(tmp, tool).symlink_to("/bin/true")
            # Include a runnable override and a non-executable file.
            alternate = Path(tmp, "sim tools", "custom-ngspice")
            alternate.parent.mkdir()
            alternate.symlink_to("/bin/true")
            Path(tmp, "invalid-ngspice").touch()

            env = dict(os.environ, PATH=tmp,
                       TRACE=str(trace), KLT_SIM_BACKEND=backend,
                       PDK_RC="3" if missing == "PDK" else "0")
            env.pop("KLT_NGSPICE_BINARY", None)
            if override is not None:
                env["KLT_NGSPICE_BINARY"] = override.format(tmp=tmp)
            proc = subprocess.run([shutil.which("bash"), SIM_DIR / "selftest.sh", *options],
                                  cwd=tmp, env=env, text=True, capture_output=True)
            return proc, trace.read_text().splitlines(), alternate

    def smoke_args(self, *options, backend="batch"):
        proc, trace, _ = self.run_selftest(*options, backend=backend)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        entry = str(SIM_DIR / "run_corners.py")
        self.assertEqual(trace[:3], [entry, "--print-env", entry])
        return trace[3:]

    def test_full_smoke_uses_klt_and_only_records_on_request(self):
        args = ["smoke-inverter", "--backend", "klt"]
        self.assertEqual(self.smoke_args(), [*args, "--no-write"])
        self.assertEqual(self.smoke_args("--record", backend="remote"), args)

    def test_quick_smoke_is_one_point_and_justifies_a_recorded_subset(self):
        args = ["smoke-inverter", "--backend", "klt", "--corners", "tt",
                "--temps", "27", "--supply-tol", "0"]
        quick = self.smoke_args("--quick", backend="local")
        self.assertEqual(quick, [*args, "--no-write"])
        recorded = self.smoke_args("--quick", "--record", backend="local")
        self.assertEqual(recorded[:-1], [*args, "--subset-reason"])
        self.assertIn("single-point", recorded[-1])

    def test_missing_prerequisites_skip_or_fail_before_smoke(self):
        cases = (
            ("local", ("--quick",), {"missing": "ngspice"}),
            ("local-parallel", ("--quick",), {"missing": "ngspice"}),
            ("batch", (), {"missing": "ngspice"}),
            ("remote", (), {"missing": "ngspice"}),
            ("batch", (), {"missing": "klt"}),
            ("batch", (), {"missing": "PDK"}),
            ("batch", (), {"override": "{tmp}/invalid-ngspice"}),
            ("local", ("--quick",), {"non_executable": "klt"}),
            ("local", ("--quick",), {"non_executable": "ngspice"}),
            ("local", ("--quick",), {"override": "invalid-ngspice"}),
        )
        for backend, options, fixture in cases:
            for required in (False, True):
                with self.subTest(backend=backend, fixture=fixture, required=required):
                    flags = (*options, "--require-pdk") if required else options
                    proc, trace, _ = self.run_selftest(
                        *flags, backend=backend, **fixture
                    )
                    self.assertEqual(proc.returncode, int(required), proc.stdout + proc.stderr)
                    self.assertIn("FAIL: missing simulation prerequisites" if required else
                                  "SKIP: simulation prerequisites missing", proc.stdout)
                    expected = (fixture.get("missing") or fixture.get("non_executable")
                                or "KLT_NGSPICE_BINARY")
                    self.assertIn(expected, proc.stdout)
                    self.assertEqual(trace, [str(SIM_DIR / "run_corners.py"), "--print-env"])

    def test_runnable_ngspice_override_allows_smoke_without_ngspice_on_path(self):
        for backend, options, override in (
            ("local", ("--quick",), "{tmp}/sim tools/custom-ngspice"),
            ("local-parallel", ("--quick",), "./sim tools/custom-ngspice"),
            ("batch", (), "{tmp}/sim tools/custom-ngspice"),
            ("remote", (), "./sim tools/custom-ngspice"),
        ):
            with self.subTest(backend=backend, override=override):
                proc, trace, alternate = self.run_selftest(
                    *options, backend=backend, missing="ngspice", override=override
                )
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn("smoke-inverter", trace)
                self.assertIn(f"override: {alternate}\n", proc.stdout)
