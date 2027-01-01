#!/usr/bin/env python3
"""Unit tests for the klt sim backend (sim/harness/klt_backend.py) and its CLI dispatch.

These tests use a fixture PDK. Most simulations use canned JSON reports.
With klt installed, a dry-run checks model-library resolution. With ngspice
as well, a single-point probe checks the differential receiver's thresholds.

    python3 -m unittest discover -s sim/tests -v

Split out of test_harness.py along that file's own section seam (issue #515).
The core PVT harness tests stay there; ``fake_pdk`` is imported from it, which
is why this file's own directory is put on ``sys.path`` next to ``sim/``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(SIM_DIR))

from harness import cli, corners, klt_backend, mc_requests, report, runner, testbench  # noqa: E402
from harness.pdk import Pdk, find_pdk  # noqa: E402
from test_harness import fake_pdk  # noqa: E402
from test_fixed_trim import load_script as load_fixed_trim  # noqa: E402


KLT_MEASURE = {
    "vth_mv": {"spice": ".meas dc vth_mv WHEN v(out)=v(mid) CROSS=1", "scale": 1000.0},
    "vhi": {"spice": ".meas dc vhi FIND v(out) AT=0.2"},
    "vlo": "v(out)[0]",
}


class _KltFixture(unittest.TestCase):
    """A two-measurement-family testbench + a 2x2x2 grid (tt/ff, -40/27 C, 2.97/3.3 V)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.pdk = fake_pdk(self.root / "pdk" / "gf180mcuD")
        self.manifest = {
            "name": "kltx",
            "netlist": "x.spice",
            "measure": {"vth_mv": "1000*vth", "vhi": "v(out)", "vlo": "v(out)"},
            "analyses": ["dc vsw -0.5 0.5 0.001"],
            "corners": ["tt", "ff"],
            "temperatures_c": [-40, 27],
            "supply_tolerance": 0.1,
            "klt_supply_source": "vsup",
            "klt_measure": KLT_MEASURE,
            "checks": {
                "vth_mv": {"min": -200.0, "max": 200.0},
                "vhi": {"min": 2.9},
                "vlo": {"max": 0.1},
            },
        }
        self.tb_dir = self.root / "kltx-exp" / "testbench"
        self.tb_dir.mkdir(parents=True)
        (self.tb_dir / "x.spice").write_text("vsup vdd 0 dc {vdd_val}\n")
        self._write_manifest()
        self.points = corners.build_grid(
            corners.resolve_corners(["tt", "ff"]), (-40, 27), [2.97, 3.3]
        )
        self.workdir = self.root / "work"
        # Host-independent: the dispatch workers export KLT_SIM_BACKEND=batch.
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ["KLT_SIM_BACKEND"] = "batch"  # the dispatch-worker default
        os.environ.pop("KLT_SIM_REMOTE_CONFIG", None)

    def set_fleet_env(self, value="batch"):
        os.environ["KLT_SIM_BACKEND"] = value

    def clear_fleet_env(self):
        os.environ.pop("KLT_SIM_BACKEND", None)

    def configure_remote(self):
        key = self.root / "fixture.pem"
        key.write_text("fixture key; never used for SSH\n")
        settings = {
            "ssh_key_path": str(key),
            "key_name": "fixture-key",
            "region": "us-west-2",
            "ssh_user": "fixture-user",
            "launcher_cidr": "192.0.2.4/32",
            "max_hourly_cost_usd": 1.0,
        }
        config = self.root / "remote.json"
        config.write_text(json.dumps(settings))
        os.environ["KLT_SIM_REMOTE_CONFIG"] = str(config)
        return settings

    def _write_manifest(self, **overrides):
        manifest = dict(self.manifest, **overrides)
        manifest = {k: v for k, v in manifest.items() if v is not None}
        (self.tb_dir / "tb.json").write_text(json.dumps(manifest))
        self.tb = testbench.load(self.tb_dir)
        return manifest

    def _request(self, manifest=None, points=None, backend=None, rvc=None) -> dict:
        path = klt_backend.build_request(
            self.tb, self.pdk, self.points if points is None else points, self.workdir,
            123, backend, self.manifest if manifest is None else manifest, rvc,
        )
        return json.loads(path.read_text())

    @staticmethod
    def corner(process, temp, vdd, values, status="ok", **extra):
        c = {
            "corner_id": f"{process}/{temp}/{vdd}",
            "process": process,
            "temperature_c": temp,
            "supply_v": {"vsup": vdd},
            "status": status,
            "runtime_s": 0.5,
            "measurements": [{"name": n, "value": v} for n, v in values.items()],
        }
        c.update(extra)
        return c

    def full_report(self, values=None) -> dict:
        """A passing report with every grid corner, deliberately in reverse order."""
        corners_out = []
        for i, p in enumerate(reversed(self.points)):
            vals = values(p) if values else {"vth_mv": 0.001 * (i + 1), "vhi": 3.0, "vlo": 0.1}
            corners_out.append(self.corner(p.corner.name, p.temp_c, p.vdd, vals))
        return {
            "status": "pass",
            "corners": corners_out,
            "provenance": {"klt_version": "9.9.9"},
            "environment": {"engine_version": "45", "remote": {"job_id": "job-1"}},
        }

    def run_stubbed(self, stdout, returncode=0, stderr="", **kwargs):
        """Run run_grid_klt with `klt sim` replaced by a canned CompletedProcess."""
        if not isinstance(stdout, str):
            stdout = json.dumps(stdout)
        completed = subprocess.CompletedProcess([], returncode, stdout=stdout, stderr=stderr)
        with mock.patch.object(klt_backend.subprocess, "run", return_value=completed) as run:
            out = klt_backend.run_grid_klt(
                self.tb, self.pdk, self.points, self.workdir, self.manifest, **kwargs
            )
        self.last_cmd = run.call_args.args[0]
        return out


class KltRequestTests(_KltFixture):
    def test_request_carries_grid_axes_measurements_and_analysis(self):
        req = self._request()
        self.assertEqual(req["netlist"], "body.spice")
        self.assertEqual(req["engine"], "ngspice")
        self.assertEqual(req["models"]["pdk"], "gf180mcuD")
        self.assertEqual([c["name"] for c in req["corners"]["process"]], ["tt", "ff"])
        self.assertEqual(
            req["corners"]["process"][0]["sections"], list(corners.CORNERS["tt"].sections)
        )
        self.assertEqual(req["corners"]["supply_v"], {"vsup": [2.97, 3.3]})
        self.assertEqual(req["corners"]["temperature_c"], [-40.0, 27.0])
        self.assertEqual(req["corners"]["params"], {"vdd_val": [2.97, 3.3]})
        self.assertEqual(req["corners"]["temperature_param"], "temp_c")
        self.assertEqual(req["exclude"], [
            {"supply_v": {"vsup": 2.97}, "params": {"vdd_val": 3.3}},
            {"supply_v": {"vsup": 3.3}, "params": {"vdd_val": 2.97}},
        ])
        self.assertEqual(req["analysis"], {"kind": "dc", "args": "vsw -0.5 0.5 0.001"})
        self.assertEqual(
            req["measurements"],
            [
                # limits ride along in klt's units: the spec bound / scale
                {"name": "vth_mv", "spice": KLT_MEASURE["vth_mv"]["spice"],
                 "limits": {"min": -0.2, "max": 0.2}},
                {"name": "vhi", "spice": KLT_MEASURE["vhi"]["spice"],
                 "limits": {"min": 2.9}},
                {"name": "vlo", "expr": "v(out)[0]", "limits": {"max": 0.1}},
            ],
        )
        self.assertEqual(req["options"], {"timeout_s": 123, "keep_artifacts": True})

    def test_body_includes_pdk_design_file_and_testbench(self):
        self._request()
        body = (self.workdir / "body.spice").read_text()
        self.assertIn(f'.include "{self.pdk.design_include.name}"', body)
        self.assertTrue((self.workdir / self.pdk.design_include.name).is_file())
        self.assertIn(f'.include "{self.tb.netlist}"', body)
        self.assertIn(".param vdd_nom=3.3", body)

    def test_request_body_carries_fixed_pvt_parameters_and_options(self):
        manifest = self._write_manifest(options=["rshunt=1000", "method=gear"])
        points = corners.build_grid(corners.resolve_corners(["tt", "ff"]), [125], [2.97])
        req = self._request(manifest=manifest, points=points, backend="batch")
        self.assertNotIn("params", req["corners"])
        self.assertNotIn("temperature_param", req["corners"])
        self.assertNotIn("exclude", req)
        body = (self.workdir / "body.spice").read_text()
        self.assertIn(".param vdd_nom=3.3\n", body)
        self.assertIn(".param vdd_val=2.97\n", body)
        self.assertIn(".param temp_c=125.0\n", body)
        self.assertIn(".options rshunt=1000\n.options method=gear\n", body)

    @unittest.skipUnless(shutil.which("ngspice") and shutil.which("klt"),
                         "requires ngspice and klt for offline request planning")
    def test_varying_pvt_axes_bind_parameters_at_each_planned_corner(self):
        dut = self.root / "receiver.spice"
        dut.write_text(".subckt se_receiver_dp vdd vss in out\n"
                       "Blevel out vss V=v(vdd)*(v(in) > (0.5*{vdd_val} + 0.006*({temp_c} - 27)))\n"
                       ".ends\n")
        tb = testbench.load(SIM_DIR / "se-receiver-dp-thresholds", dut=str(dut))
        manifest = json.loads((tb.directory / "tb.json").read_text())
        points = corners.build_grid(corners.resolve_corners(["tt"]), [27, 125], [3.3, 2.97])
        self.pdk.model_lib.write_text("".join(
            f".lib {section}\n.endl {section}\n" for section in corners.CORNERS["tt"].sections
        ))
        path = klt_backend.build_request(tb, self.pdk, points, self.workdir, 123, "local", manifest)
        env = {**os.environ, "KLT_NGSPICE_BINARY": shutil.which("ngspice")}
        dry_run = subprocess.run(
            ["klt", "sim", str(path), "--dry-run", "--format", "json"],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(dry_run.returncode, 0, dry_run.stderr or dry_run.stdout)
        plan = json.loads(dry_run.stdout)
        self.assertEqual(plan["unit_count"], len(points))
        self.assertEqual({unit["corner_id"] for unit in plan["units"]}, {
            f"tt/{point.vdd:.3f}V/{point.temp_c:g}C/params:temp_c={point.temp_c:g},vdd_val={point.vdd:g}"
            for point in points
        })

        # Execute only one member of the planned grid on the shared host. It
        # differs from both body defaults, so a successful alterparam/reset is
        # required for the threshold to fail the same limit as the deck probe.
        request = json.loads(path.read_text())
        request["exclude"] += [{"supply_v": {"vsup": 3.3}}, {"temperature_c": 27}]
        path.write_text(json.dumps(request))
        result = subprocess.run(
            ["klt", "sim", str(path), "--format", "json", "-o", str(self.workdir / "out")],
            capture_output=True, text=True, env=env,
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "fail", result.stderr or result.stdout)
        corner, = report["corners"]
        self.assertEqual(corner["params"], {"temp_c": 125, "vdd_val": 2.97})
        by_name = {m["name"]: m["value"] for m in corner["measurements"]}
        self.assertAlmostEqual(by_name["vth_v"], 2.0735, places=4)

    def test_no_backend_and_no_version_check_leave_klt_defaults(self):
        req = self._request()
        self.assertNotIn("backend", req)
        self.assertNotIn("batch", req)

    def test_backend_and_runner_version_check_are_propagated(self):
        req = self._request(backend="batch", rvc="warn")
        self.assertEqual(req["backend"], "batch")
        self.assertEqual(
            req["batch"],
            {"runner_version_check": "warn", "capacity_wait_s": klt_backend.BATCH_CAPACITY_WAIT_S},
        )

    def test_fleet_backend_gets_capacity_wait_without_version_check(self):
        req = self._request(backend="batch")
        self.assertEqual(req["backend"], "batch")
        self.assertEqual(req["batch"], {"capacity_wait_s": klt_backend.BATCH_CAPACITY_WAIT_S})

    def test_local_backend_gets_no_batch_block(self):
        req = self._request(backend="local")
        self.assertEqual(req["backend"], "local")
        self.assertNotIn("batch", req)

    def test_only_local_measurement_requests_pin_the_discovered_pdk_root(self):
        self.configure_remote()
        for backend in (None, "local", "local-parallel", "batch", "remote"):
            with self.subTest(backend=backend):
                models = self._request(backend=backend, points=self.points[:1])["models"]
                if backend in ("batch", "remote"):
                    self.assertNotIn("pdk_root", models)
                else:
                    self.assertEqual(Path(models["pdk_root"]), self.pdk.path.parent.resolve())

    @unittest.skipUnless(shutil.which("klt"), "requires klt for offline model resolution")
    def test_klt_resolves_local_models_from_the_recorded_pdk(self):
        other = fake_pdk(self.root / "other" / self.pdk.variant)
        os.environ.update(GF180_PDK_PATH=str(self.pdk.path), PDK_ROOT=str(other.path.parent))
        self.set_fleet_env("local")
        self.pdk = find_pdk()
        recorded = report.environment(self.pdk, "fixture", self.root, git={})["pdk"]
        self.assertEqual(recorded["discovered_via"], "GF180_PDK_PATH")
        self._request(points=self.points[:1], backend="local")

        # klt resolves the simulator executable even for a dry-run.
        ngspice = self.root / "ngspice"
        ngspice.write_text('#!/bin/sh\n[ "$1" = "--version" ] || exit 1\necho ngspice-44\n')
        ngspice.chmod(0o755)
        dry_run = subprocess.run(
            ["klt", "sim", str(self.workdir / "request.json"), "--dry-run", "--format", "json"],
            env={**os.environ, "KLT_NGSPICE_BINARY": str(ngspice)},
            capture_output=True, text=True,
        )
        self.assertEqual(dry_run.returncode, 0, dry_run.stderr or dry_run.stdout)
        self.assertEqual(
            Path(json.loads(dry_run.stdout)["models_lib"]).resolve(),
            (Path(recorded["path"]) / klt_backend.MODELS_LIB).resolve(),
        )

    def test_supply_source_name_comes_from_the_manifest(self):
        manifest = self._write_manifest(klt_supply_source="vdd_src")
        req = self._request(manifest=manifest)
        self.assertEqual(list(req["corners"]["supply_v"]), ["vdd_src"])

    def test_missing_klt_measure_is_refused(self):
        manifest = self._write_manifest(klt_measure=None)
        with self.assertRaisesRegex(klt_backend.KltError, "klt_measure"):
            self._request(manifest=manifest)

    def test_mismatched_measurement_keys_are_refused(self):
        for bad in (
            {"vth_mv": "x", "vhi": "x"},                       # one missing
            dict(KLT_MEASURE, extra="v(out)"),                 # one extra
            {"vth_mv": "x", "vhi": "x", "vlow": "x"},          # one misspelt
        ):
            with self.subTest(keys=sorted(bad)):
                with self.assertRaisesRegex(klt_backend.KltError, "differ from measure keys"):
                    self._request(manifest=dict(self.manifest, klt_measure=bad))

    def test_malformed_klt_measure_entry_is_refused(self):
        for bad in ({"scale": 2.0}, {"spice": 3}, 42):
            with self.subTest(entry=bad):
                manifest = dict(self.manifest, klt_measure=dict(KLT_MEASURE, vhi=bad))
                with self.assertRaisesRegex(klt_backend.KltError, "klt_measure"):
                    self._request(manifest=manifest)

    def test_shared_card_may_use_m_prefix_until_it_collides_with_an_alias(self):
        cards = {"m_edge": {"spice": ".meas dc m_edge FIND v(out) AT=0.2"}}
        self._write_manifest(measure=None, klt_measure=cards, checks={})
        self.assertEqual(self.tb.measure, {"m_edge": "m_edge"})

        # ngspice treats the alias for Edge and the existing m_edge as one name.
        cards["Edge"] = {"spice": ".meas dc Edge FIND v(out) AT=0.1"}
        with self.assertRaisesRegex(ValueError, "collides with an m_ output"):
            self._write_manifest(measure=None, klt_measure=cards, checks={})

    def test_more_than_one_analysis_is_refused(self):
        manifest = self._write_manifest(analyses=["op", "dc vsw 0 1 0.1"])
        with self.assertRaisesRegex(klt_backend.KltError, "exactly one analysis"):
            self._request(manifest=manifest)

    def test_non_factorial_grid_is_refused(self):
        dropped = self.points[:-1]
        with self.assertRaisesRegex(klt_backend.KltError, "full factorial"):
            self._request(points=dropped)

    def test_duplicate_cannot_mask_a_missing_point(self):
        # Same length as the full grid, same axis values -- but one point is
        # duplicated and another is absent. A count-only check would pass this.
        tampered = self.points[:-1] + [self.points[0]]
        self.assertEqual(len(tampered), len(self.points))
        with self.assertRaisesRegex(klt_backend.KltError, "full factorial"):
            self._request(points=tampered)


class MonteCarloRequestSharesHarnessLimitsTests(_KltFixture):
    """`sim/harness/mc_requests.py` must not re-derive `limits`.

    Both Monte Carlo campaigns (`diff-receiver-mc` and `se-receiver-mc`, which
    both call this same `build_request`) grade their samples against the `limits`
    carried in the request. A second copy of that scaling drifted once already
    (commit `3a6e489`): limits in the check's unit, mV, were shipped unscaled
    and graded against volts, so no `vth` row could fail and the 2026-11-05
    campaign had to be re-run. These tests fail if the copy comes back.
    """

    def setUp(self):
        super().setUp()
        self.mc = mc_requests

    def mc_request(self, manifest=None) -> dict:
        return self.mc.build_request(
            self.tb, self.pdk, self.manifest if manifest is None else manifest, 10, 7
        )

    def test_measurements_are_the_harness_measurement_entries(self):
        measurements = self.mc_request()["measurements"]
        self.assertEqual(
            measurements,
            [
                klt_backend.measurement(name, entry, self.manifest["checks"].get(name))
                for name, entry in KLT_MEASURE.items()
            ],
        )

    def test_diff_receiver_mc_keeps_interpolated_crossings(self):
        tb = testbench.load(SIM_DIR / "diff-receiver-sensitivity")
        manifest = json.loads((tb.directory / "tb.json").read_text())
        request = mc_requests.build_request(tb, self.pdk, manifest, 10, 7)
        measures = {m["name"]: m for m in request["measurements"]}
        for i, cm in enumerate(("080", "165", "250"), start=1):
            name = f"vth_cm{cm}_mv"
            self.assertEqual(measures[name]["spice"],
                             f".meas dc {name} WHEN v(rxd{i})=v(mid) CROSS=1")
            self.assertEqual(measures[name]["limits"], {"min": -0.2, "max": 0.2})

    def test_limits_are_divided_by_scale_not_shipped_in_the_check_unit(self):
        by_name = {m["name"]: m for m in self.mc_request()["measurements"]}
        # vth_mv's checks are +/-200 mV and its scale is 1000, so klt -- which
        # reports the raw `.meas` volts -- must be handed +/-0.2.
        self.assertEqual(by_name["vth_mv"]["limits"], {"min": -0.2, "max": 0.2})
        self.assertEqual(by_name["vhi"]["limits"], {"min": 2.9})   # no scale, unchanged
        self.assertEqual(by_name["vlo"]["limits"], {"max": 0.1})

    def test_models_lib_is_the_harness_constant(self):
        self.assertEqual(
            self.mc_request()["models"],
            {"pdk": self.pdk.variant, "lib": klt_backend.MODELS_LIB},
        )

    def test_bare_expression_entries_are_accepted_like_the_harness(self):
        by_name = {m["name"]: m for m in self.mc_request()["measurements"]}
        self.assertEqual(by_name["vlo"], {"name": "vlo", "expr": "v(out)[0]",
                                          "limits": {"max": 0.1}})

    def test_a_non_positive_scale_is_refused_rather_than_silently_inverting_limits(self):
        manifest = dict(self.manifest, klt_measure=dict(
            KLT_MEASURE, vth_mv={"spice": ".meas dc vth_mv x", "scale": 0.0}))
        with self.assertRaisesRegex(klt_backend.KltError, "scale must be positive"):
            self.mc_request(manifest=manifest)


class KltRunGridTests(_KltFixture):
    def test_command_line_and_backend_info(self):
        _, info = self.run_stubbed(self.full_report(), backend="batch", runner_version_check="warn")
        self.assertEqual(self.last_cmd[:2], ["klt", "sim"])
        self.assertEqual(self.last_cmd[2], str(self.workdir / "request.json"))
        self.assertIn("--format", self.last_cmd)
        self.assertEqual(self.last_cmd[-2:], ["--backend", "batch"])
        req = json.loads((self.workdir / "request.json").read_text())
        self.assertEqual(
            req["batch"],
            {"runner_version_check": "warn", "capacity_wait_s": klt_backend.BATCH_CAPACITY_WAIT_S},
        )
        self.assertEqual(info["backend"], "batch")
        self.assertEqual(info["klt_exit_code"], 0)
        self.assertEqual(info["klt_status"], "pass")
        self.assertEqual(info["klt_version"], "9.9.9")
        self.assertEqual(info["engine_version"], "45")
        self.assertEqual(info["remote"], {"job_id": "job-1"})
        self.assertTrue((self.workdir / "klt-report.json").is_file())

    def test_env_backend_is_pinned_onto_the_command_line(self):
        self.set_fleet_env("batch")
        _, info = self.run_stubbed(self.full_report())
        self.assertEqual(self.last_cmd[-2:], ["--backend", "batch"])
        self.assertEqual(info["backend"], "batch")

    def test_multi_unit_grid_with_no_backend_is_refused_not_run_locally(self):
        self.clear_fleet_env()
        with mock.patch.object(klt_backend.subprocess, "run") as run:
            with self.assertRaisesRegex(klt_backend.KltError, "must go to the fleet"):
                klt_backend.run_grid_klt(
                    self.tb, self.pdk, self.points, self.workdir, self.manifest
                )
        run.assert_not_called()

    def test_explicit_local_backend_is_refused_for_a_multi_unit_grid(self):
        for name in ("local", "local-parallel"):
            with self.subTest(backend=name), mock.patch.object(klt_backend.subprocess, "run") as run:
                with self.assertRaises(klt_backend.KltError):
                    klt_backend.run_grid_klt(
                        self.tb, self.pdk, self.points, self.workdir, self.manifest, backend=name
                    )
                run.assert_not_called()

    def test_single_unit_may_stay_local(self):
        self.clear_fleet_env()
        self.assertIsNone(klt_backend.effective_klt_backend(None, 1))
        self.assertEqual(klt_backend.effective_klt_backend("local", 1), "local")

    def test_results_come_back_in_grid_order_with_scaling(self):
        def values(p):
            # Encode the point in the value so a mis-mapping is visible.
            tag = {"tt": 0, "ff": 1}[p.corner.name] * 100 + (p.temp_c + 40) + p.vdd
            return {"vth_mv": tag / 1000.0, "vhi": tag, "vlo": -tag}

        seen = []
        results, _ = self.run_stubbed(self.full_report(values), on_result=seen.append)
        self.assertEqual([r.point for r in results], self.points)
        self.assertEqual(seen, results)
        for r in results:
            tag = {"tt": 0, "ff": 1}[r.point.corner.name] * 100 + (r.point.temp_c + 40) + r.point.vdd
            with self.subTest(point=r.point.corner_id):
                self.assertEqual(r.status, "ok")
                self.assertAlmostEqual(r.measurements["vth_mv"], tag)   # x1000 scale
                self.assertAlmostEqual(r.measurements["vhi"], tag)      # dict, no scale
                self.assertAlmostEqual(r.measurements["vlo"], -tag)     # expr string
                self.assertEqual(r.missing, [])

    def test_float_noise_in_reported_axes_still_maps(self):
        report_ = self.full_report()
        for c in report_["corners"]:
            c["supply_v"]["vsup"] += 1e-9
            c["temperature_c"] = c["temperature_c"] + 1e-9
        results, _ = self.run_stubbed(report_)
        self.assertTrue(all(r.status == "ok" for r in results))

    def test_corner_missing_from_report_is_an_error_point(self):
        report_ = self.full_report()
        report_["corners"] = report_["corners"][1:]   # drops the last grid point
        results, _ = self.run_stubbed(report_)
        self.assertEqual([r.status for r in results[:-1]], ["ok"] * (len(self.points) - 1))
        self.assertEqual(results[-1].status, "error")
        self.assertIn("corner missing", results[-1].message)
        self.assertEqual(results[-1].missing, list(self.tb.measure))

    def test_missing_measurement_fails_the_point(self):
        report_ = self.full_report()
        target = self.points[0]
        for c in report_["corners"]:
            if (c["process"], c["temperature_c"], c["supply_v"]["vsup"]) == (
                target.corner.name, target.temp_c, target.vdd
            ):
                c["measurements"] = [m for m in c["measurements"] if m["name"] != "vhi"]
        results, _ = self.run_stubbed(report_)
        self.assertEqual(results[0].status, "failed")
        self.assertEqual(results[0].missing, ["vhi"])
        self.assertIn("vth_mv", results[0].measurements)

    def test_corner_with_no_usable_measurements_is_an_error(self):
        report_ = self.full_report()
        report_["corners"][-1]["measurements"] = [
            {"name": "vth_mv", "value": None},          # failed .meas
            {"name": "vhi", "value": "nan-ish"},        # non-numeric
            {"value": 1.0},                             # no name
            "garbage",                                  # not an object
        ]
        results, _ = self.run_stubbed(report_)
        # reversed order: the report's last corner is the grid's first point
        self.assertEqual(results[0].status, "error")
        self.assertEqual(sorted(results[0].missing), ["vhi", "vlo", "vth_mv"])

    def test_corner_error_status_carries_diagnostics(self):
        report_ = self.full_report()
        report_["corners"][-1].update(
            status="error",
            measurements=[],
            diagnostics=[{"code": "E_CONV", "message": "timestep too small"}, "junk"],
        )
        results, _ = self.run_stubbed(report_)
        self.assertEqual(results[0].status, "error")
        self.assertIn("E_CONV: timestep too small", results[0].message)

    def test_measurements_not_in_the_testbench_are_ignored(self):
        report_ = self.full_report()
        for c in report_["corners"]:
            c["measurements"].append({"name": "stray", "value": 1.0})
        results, _ = self.run_stubbed(report_)
        self.assertTrue(all("stray" not in r.measurements for r in results))
        self.assertTrue(all(r.status == "ok" for r in results))

    def test_malformed_corner_entries_become_missing_points(self):
        report_ = self.full_report()
        report_["corners"][-1]["supply_v"] = "3.3"            # not a map
        report_["corners"][-2]["temperature_c"] = "hot"       # not a number
        report_["corners"].append("not-a-corner")
        results, _ = self.run_stubbed(report_)
        self.assertEqual(results[0].status, "error")
        self.assertEqual(results[1].status, "error")
        self.assertTrue(all(r.status == "ok" for r in results[2:]))

    def test_non_json_output_raises_and_keeps_stdout(self):
        with self.assertRaisesRegex(klt_backend.KltError, r"no JSON report \(exit 2\)"):
            self.run_stubbed("Traceback: boom", returncode=2, stderr="fleet down")
        self.assertEqual((self.workdir / "klt-stdout.txt").read_text(), "Traceback: boom")
        self.assertEqual((self.workdir / "klt-stderr.txt").read_text(), "fleet down")

    def test_json_that_is_not_a_report_object_raises(self):
        for bad in ([], "\"pass\"", {"corners": "none"}):
            with self.subTest(stdout=bad):
                with self.assertRaisesRegex(klt_backend.KltError, "not a report object"):
                    self.run_stubbed(bad if isinstance(bad, str) else json.dumps(bad))

    def test_failed_klt_run_with_report_marks_every_point_error(self):
        report_ = {"status": "error", "corners": [], "diagnostics": [{"code": "E_SKEW"}]}
        results, info = self.run_stubbed(report_, returncode=1)
        self.assertEqual({r.status for r in results}, {"error"})
        self.assertIn("klt status error", results[0].message)
        self.assertEqual(info["klt_exit_code"], 1)
        self.assertEqual(info["klt_status"], "error")

    def test_klt_not_on_path_is_a_klt_error(self):
        with mock.patch.object(klt_backend.subprocess, "run", side_effect=FileNotFoundError("klt")):
            with self.assertRaisesRegex(klt_backend.KltError, "not found"):
                klt_backend.run_grid_klt(
                    self.tb, self.pdk, self.points, self.workdir, self.manifest
                )

    def test_logs_are_copied_from_artifacts_or_synthesised(self):
        report_ = self.full_report()
        art = self.root / "corner0.log"
        art.write_text("real ngspice log\n")
        report_["corners"][-1]["artifacts"] = {"log": str(art)}   # grid point 0
        log_dir = self.root / "logs"
        results, _ = self.run_stubbed(report_, log_dir=log_dir)
        self.assertEqual(results[0].log, f"{self.points[0].corner_id}.log")
        self.assertEqual((log_dir / results[0].log).read_text(), "real ngspice log\n")
        synthesized = (log_dir / results[1].log).read_text()
        self.assertIn("klt sim corner", synthesized)
        self.assertIn('"status": "ok"', synthesized)


class KltCliTests(_KltFixture):
    def setUp(self):
        super().setUp()
        self.calls = []
        patches = [
            mock.patch.object(cli, "find_pdk", return_value=self.pdk),
            mock.patch.object(cli, "WORK_DIR", self.root / ".work"),
            mock.patch.object(
                cli.report, "git_provenance",
                return_value={"commit": "a" * 40, "short": "aaaaaaa", "branch": "t", "dirty": False},
            ),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def fake_run_grid_klt(self, tb, pdk, points, workdir, manifest, **kwargs):
        self.calls.append({"manifest": manifest, **kwargs})
        results = [
            runner.PointResult(point=p, status="ok",
                               measurements={"vth_mv": 1.0, "vhi": 3.0, "vlo": 0.0})
            for p in points
        ]
        return results, {"backend": kwargs.get("backend") or "request-default",
                         "engine_version": "45", "klt_version": "9.9.9",
                         "klt_status": "pass", "remote": None, "klt_exit_code": 0,
                         "wall_seconds": 0.0}

    def main(self, *extra, ngspice="ngspice-44"):
        argv = [str(self.tb_dir), "--no-write", "--quiet", *extra]
        ng = (mock.patch.object(cli.runner, "ngspice_version", return_value=ngspice)
              if ngspice else
              mock.patch.object(cli.runner, "ngspice_version",
                                side_effect=runner.NgspiceMissing("no ngspice")))
        out, err = io.StringIO(), io.StringIO()
        with ng, redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_default_and_explicit_klt_use_the_fleet_backend(self):
        self.configure_remote()
        cases = (
            ((), "batch", "batch"),
            ((), "remote", "remote"),
            (("--backend", "klt"), "remote", "remote"),
            (("--backend", "klt:batch"), "local", "batch"),
            (("--backend", "klt:remote"), "batch", "remote"),
        )
        for args, env, expected in cases:
            with self.subTest(args=args, env=env):
                self.set_fleet_env(env)
                with mock.patch.object(cli.klt_backend, "run_grid_klt",
                                       side_effect=self.fake_run_grid_klt) as request:
                    code, out, err = self.main(*args, "--klt-runner-version-check", "warn")
                self.assertEqual(code, cli.EXIT_OK, err)
                request.assert_called_once()
                self.assertEqual(self.calls[-1]["backend"], expected)
                self.assertEqual(self.calls[-1]["runner_version_check"], "warn")
                self.assertEqual(self.calls[-1]["manifest"]["klt_measure"], KLT_MEASURE)
                self.assertIn("klt sim", out)

    def test_remote_config_reaches_both_transports(self):
        settings = self.configure_remote()
        for env, args in (("remote", ()), ("batch", ("--backend", "klt:remote"))):
            self.set_fleet_env(env)
            for transport in ("request", "decks"):
                with self.subTest(env=env, args=args, transport=transport):
                    with mock.patch.object(klt_backend, "_invoke_klt",
                                           side_effect=klt_backend.KltError("offline")) as invoke:
                        code, _, err = self.main(*args, "--klt-transport", transport)
                    self.assertEqual(code, cli.EXIT_ENVIRONMENT, err)
                    invoke.assert_called_once()
                    path, _, backend, *_ = invoke.call_args.args
                    request = json.loads(path.read_text())
                    self.assertEqual(backend, "remote")
                    self.assertEqual(request["backend"], "remote")
                    self.assertEqual(request["remote"], settings)
                    self.assertIn("corners" if transport == "request" else "decks", request)

    def test_remote_config_errors_stop_before_klt(self):
        config = self.root / "remote.json"
        for contents, diagnostic in (
            (None, "KLT_SIM_REMOTE_CONFIG"),
            ("{", "KLT_SIM_REMOTE_CONFIG"),
            ("[]", "JSON object"),
            ('{"key_name": "fixture"}', "ssh_key_path"),
            ('{"ssh_key_path": "fixture.pem"}', "key_name"),
        ):
            if contents is None:
                os.environ.pop("KLT_SIM_REMOTE_CONFIG", None)
            else:
                config.write_text(contents)
                os.environ["KLT_SIM_REMOTE_CONFIG"] = str(config)
            self.set_fleet_env("remote")
            for transport in ("request", "decks"):
                with self.subTest(contents=contents, transport=transport):
                    with mock.patch.object(klt_backend, "_invoke_klt") as invoke:
                        code, _, err = self.main("--klt-transport", transport)
                    self.assertEqual(code, cli.EXIT_ENVIRONMENT, err)
                    self.assertIn(diagnostic, err)
                    invoke.assert_not_called()

    def test_nonremote_requests_ignore_remote_config(self):
        os.environ["KLT_SIM_REMOTE_CONFIG"] = str(self.root / "missing.json")
        for backend in ("batch", "local", "local-parallel"):
            for transport in ("request", "decks"):
                with self.subTest(backend=backend, transport=transport):
                    with mock.patch.object(klt_backend, "_invoke_klt",
                                           side_effect=klt_backend.KltError("offline")) as invoke:
                        code, _, err = self.main("--backend", "klt:" + backend,
                                                 "--klt-transport", transport, "--corners", "tt",
                                                 "--temps", "27", "--supply-tol", "0")
                    self.assertEqual(code, cli.EXIT_ENVIRONMENT, err)
                    invoke.assert_called_once()
                    self.assertNotIn("remote", json.loads(invoke.call_args.args[0].read_text()))

    @unittest.skipUnless(importlib.util.find_spec("klayout_tools"),
                         "requires klt in this interpreter for offline remote validation")
    def test_klt_remote_validation_reaches_launcher(self):
        from klayout_tools import sim, sim_decks

        settings = self.configure_remote()
        # The deck transport resolves a simulator binary during planning. No
        # simulator or cloud process should run in this test.
        ngspice = self.root / "ngspice"
        ngspice.write_text('#!/bin/sh\n[ "$1" = "--version" ] || exit 1\necho ngspice-44\n')
        ngspice.chmod(0o755)
        os.environ.update(PDK_ROOT=str(self.pdk.path.parent),
                          KLT_NGSPICE_BINARY=str(ngspice), KLT_SIM_BACKEND="remote")
        for transport in ("request", "decks"):
            with self.subTest(transport=transport):
                with mock.patch.object(klt_backend, "_invoke_klt",
                                       side_effect=klt_backend.KltError("offline")) as invoke:
                    code, _, err = self.main("--klt-transport", transport)
                self.assertEqual(code, cli.EXIT_ENVIRONMENT, err)
                invoke.assert_called_once()
                path, outdir, backend, *_ = invoke.call_args.args
                # Intercept both klt launcher constructors. Reaching this seam
                # proves the request passed the actual remote validation.
                stop = RuntimeError("offline launcher boundary")
                with mock.patch.object(sim, "RemoteLauncher", side_effect=stop) as request_launcher, \
                     mock.patch.object(sim_decks, "RemoteLauncher", side_effect=stop) as deck_launcher:
                    with self.assertRaisesRegex(RuntimeError, "offline launcher boundary"):
                        sim.run_sim(str(path), artifacts_dir=str(outdir), backend=backend)
                launcher = request_launcher if transport == "request" else deck_launcher
                launcher.assert_called_once()
                self.assertEqual(launcher.call_args.kwargs["key_name"], settings["key_name"])
                self.assertEqual(launcher.call_args.kwargs["region"], settings["region"])
                self.assertEqual(launcher.call_args.kwargs["launcher_cidr"], settings["launcher_cidr"])

    def test_multi_unit_grid_requires_a_fleet_backend_before_launch(self):
        for env, args in ((None, ()), ("local", ()), ("unknown", ()),
                          ("batch", ("--backend", "klt:local")),
                          ("batch", ("--backend", "klt:unknown"))):
            with self.subTest(env=env, args=args):
                if env is None:
                    self.clear_fleet_env()
                else:
                    self.set_fleet_env(env)
                with mock.patch.object(cli.klt_backend, "run_grid_klt") as request, \
                     mock.patch.object(cli.klt_backend, "run_decks_klt") as decks, \
                     mock.patch.object(cli.runner, "run_point") as local:
                    code, _, err = self.main(*args)
                self.assertEqual(code, cli.EXIT_ENVIRONMENT, err)
                self.assertIn("must go to the fleet", err)
                request.assert_not_called()
                decks.assert_not_called()
                local.assert_not_called()

    def test_single_point_may_use_klt_local(self):
        with mock.patch.object(cli.klt_backend, "run_grid_klt", side_effect=self.fake_run_grid_klt):
            code, _, err = self.main("--backend", "klt:local", "--corners", "tt",
                                     "--temps", "27", "--supply-tol", "0")
        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertEqual(self.calls[0]["backend"], "local")

    @unittest.skipUnless(shutil.which("ngspice") and shutil.which("klt"),
                         "requires ngspice and klt for an offline receiver probe")
    def test_diff_receiver_default_preserves_thresholds_without_a_crossing(self):
        # This ideal receiver is always low at CM 0.8 V, crosses between
        # sweep samples at CM 1.65 V, and is always high at CM 2.5 V.
        dut = self.root / "receiver.spice"
        dut.write_text(".subckt differential_receiver vdd vss dp dm out\n"
                       "bout out vss v=v(vdd)*(v(dp) > 1.7117)\n.ends\n")
        self.pdk.model_lib.write_text("".join(
            f".lib {section}\n.endl {section}\n" for section in corners.CORNERS["tt"].sections
        ))
        self.set_fleet_env("local")
        os.environ["KLT_NGSPICE_BINARY"] = shutil.which("ngspice")
        args = ["diff-receiver-sensitivity", "--dut", str(dut), "--corners", "tt",
                "--temps", "27", "--supply", "2.97", "--supply-tol", "0", "--no-write"]
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(report, "build_record",
                                                     wraps=report.build_record) as build_record:
            code = cli.main(args)
        self.assertEqual(code, cli.EXIT_CHECK_FAILED, out.getvalue())
        point, = build_record.call_args.kwargs["results"]
        self.assertEqual(point.measurements, {
            "vth_cm080_mv": 500, "vth_cm165_mv": 124, "vth_cm250_mv": -500,
            "hi_cm080": 0, "lo_cm080": 0, "hi_cm165": 1, "lo_cm165": 0,
            "hi_cm250": 1, "lo_cm250": 1,
        })

    @unittest.skipUnless(shutil.which("ngspice") and shutil.which("klt"),
                         "requires ngspice and klt for offline receiver probes")
    def test_receiver_default_preserves_pvt_parameters_and_simulator_options(self):
        bench = self.root / "se-receiver-dp-thresholds" / "testbench"
        shutil.copytree(SIM_DIR / "se-receiver-dp-thresholds" / "testbench", bench)
        manifest_path = bench / "tb.json"
        manifest = json.loads(manifest_path.read_text())
        dut = self.root / "receiver.spice"
        self.pdk.model_lib.write_text("".join(
            f".lib {section}\n.endl {section}\n" for section in corners.CORNERS["tt"].sections
        ))
        self.set_fleet_env("local")
        os.environ["KLT_NGSPICE_BINARY"] = shutil.which("ngspice")

        cases = (
            ("point parameters", "125", "2.97", [],
             "Blevel out vss V=v(vdd)*(v(in) > (0.5*{vdd_val} + 0.006*({temp_c} - 27)))\n",
             "vth_v", 2.0735),
            ("simulator options", "27", "3.3", ["rshunt=1000"],
             "Blevel level vss V=v(vdd)*(v(in)>1.5)\nrout level out 1k\n",
             "out_at_vih", 0.5),
        )
        for label, temp, supply, options, circuit, measure, expected in cases:
            with self.subTest(case=label):
                manifest_path.write_text(json.dumps(dict(manifest, options=options)))
                dut.write_text(".subckt se_receiver_dp vdd vss in out\n" + circuit + ".ends\n")
                args = [str(bench), "--dut", str(dut), "--corners", "tt", "--temps", temp,
                        "--supply", supply, "--supply-tol", "0", "--no-write"]
                values = []
                for transport in ("decks", "auto", "request"):
                    with self.subTest(transport=transport):
                        out = io.StringIO()
                        with redirect_stdout(out), mock.patch.object(
                            report, "build_record", wraps=report.build_record,
                        ) as build_record:
                            code = cli.main([*args, "--klt-transport", transport])
                        self.assertEqual(code, cli.EXIT_CHECK_FAILED, out.getvalue())
                        point, = build_record.call_args.kwargs["results"]
                        self.assertEqual(point.status, "ok", out.getvalue())
                        self.assertAlmostEqual(point.measurements[measure], expected, places=4)
                        values.append(point.measurements)
                for actual in values[1:]:
                    self.assertEqual(actual.keys(), values[0].keys())
                    for name, value in actual.items():
                        self.assertAlmostEqual(value, values[0][name], places=4)

    @unittest.skipUnless(shutil.which("ngspice") and shutil.which("klt"),
                         "requires ngspice and klt for an offline pull-up probe")
    def test_pullup_default_preserves_all_trim_codes_in_corner_log(self):
        experiment = self.root / "dplus-pullup-tolerance"
        bench = experiment / "testbench"
        shutil.copytree(SIM_DIR / experiment.name / "testbench", bench)
        # A model-independent DUT with a distinct, known resistance at every code.
        dut = self.root / "pullup.spice"
        dut.write_text(
            ".subckt dplus_pullup dp vpu vss en t0 t1 t2 t3 t4\n"
            "bpu vpu dp i=v(vpu,dp)/(2200-30*"
            "(v(t0)+2*v(t1)+4*v(t2)+8*v(t3)+16*v(t4))/v(vpu))\n"
            ".ends\n"
        )
        self.pdk.model_lib.write_text("".join(
            f".lib {section}\n.endl {section}\n" for section in corners.CORNERS["tt"].sections
        ))
        self.set_fleet_env("local")
        os.environ["KLT_NGSPICE_BINARY"] = shutil.which("ngspice")
        # Exercise the real recording path up to the store boundary, using
        # scratch files only. No network call or historical evidence write.
        args = [str(bench), "--dut", str(dut), "--corners", "tt", "--temps", "125",
                "--supply", "2.97", "--supply-tol", "0", "--subset-reason", "unit test"]
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(cli, "REPO_ROOT", self.root), \
             mock.patch.object(cli.evidence_store, "preflight"), \
             mock.patch.object(cli.evidence_store, "refuse_tracked_stage"), \
             mock.patch.object(cli.evidence_store, "store_files",
                               return_value=self.root / "fixture.manifest.json"), \
             mock.patch.object(report, "build_record", wraps=report.build_record) as build_record:
            code = cli.main(args)
        # A one-point probe cannot satisfy the manifest's spread check.
        self.assertEqual(code, cli.EXIT_CHECK_FAILED, out.getvalue())
        point, = build_record.call_args.kwargs["results"]
        self.assertEqual(point.status, "ok", out.getvalue())
        self.assertEqual(set(point.measurements), set(testbench.load(bench, dut=dut).measure))
        log, = (self.root / ".work" / ".stage" / experiment.name).rglob("*.log")
        analyzer = load_fixed_trim(experiment)
        values, problems = analyzer.inspect_code_table(log)
        self.assertEqual(problems, [])
        self.assertEqual(len(values), analyzer.CODE_COUNT)
        for index, value in enumerate(values):
            self.assertAlmostEqual(value, 2200 - 30 * index, delta=0.5)
        self.assertAlmostEqual(point.measurements["r_code0_ohm"], values[0], places=1)
        self.assertAlmostEqual(point.measurements["r_code31_ohm"], values[-1], places=1)

    def test_explicit_request_refuses_printed_derived_output(self):
        self._write_manifest(derive=["let rvec = v(vdd)", "  PRINT rvec"])
        with mock.patch.object(klt_backend, "_invoke_klt") as invoke:
            code, _, err = self.main("--klt-transport", "request", "--corners", "tt",
                                     "--temps", "27", "--supply-tol", "0")
        self.assertEqual(code, cli.EXIT_ENVIRONMENT, err)
        self.assertIn("print", err.lower())
        self.assertIn("decks", err)
        invoke.assert_not_called()

    def test_job_flags_are_rejected(self):
        for flag in ("-j", "--jobs"):
            with self.subTest(flag=flag):
                with self.assertRaises(SystemExit) as cm:
                    self.main(flag, "1")
                self.assertEqual(cm.exception.code, 2)

    def test_auto_transport_picks_decks_when_no_klt_measure(self):
        self.set_fleet_env("batch")
        self._write_manifest(klt_measure=None)

        def fake_decks(tb, pdk, points, workdir, **kwargs):
            results, info = self.fake_run_grid_klt(tb, pdk, points, workdir, {}, **kwargs)
            return results, dict(info, transport="decks")

        with mock.patch.object(cli.klt_backend, "run_decks_klt", side_effect=fake_decks) as decks, \
             mock.patch.object(cli.klt_backend, "run_grid_klt") as req:
            code, _, err = self.main()
        self.assertEqual(code, cli.EXIT_OK, err)
        decks.assert_called_once()
        self.assertEqual(decks.call_args.kwargs["backend"], "batch")
        req.assert_not_called()
        self.assertIsNone(decks.call_args.kwargs["pdk_root"])

    def test_local_deck_probe_can_use_the_pdk_discovered_by_the_harness(self):
        self.clear_fleet_env()
        self._write_manifest(klt_measure=None)
        args = ("--corners", "tt", "--temps", "27", "--supply-tol", "0")
        discovered_root = str(self.pdk.path.parent.resolve())
        for flags in ((), ("--backend", "klt:local-parallel")):
            with self.subTest(flags=flags):
                with mock.patch.object(cli.klt_backend, "run_decks_klt",
                                       side_effect=klt_backend.KltError("stub")) as decks:
                    self.main(*args, *flags)
                self.assertEqual(decks.call_args.kwargs["pdk_root"], discovered_root)

    def test_local_deck_override_records_the_executor_pdk(self):
        other = fake_pdk(self.root / "other" / self.pdk.variant)
        (other.path / "SOURCES").write_text("open_pdks f6eeac7\n")
        expected_root = other.path.parent.resolve()
        expected_pdk = expected_root / other.variant
        os.environ.update(GF180_PDK_PATH=str(self.pdk.path), PDK_ROOT=str(other.path.parent))
        args = ("--corners", "tt", "--temps", "27", "--supply-tol", "0",
                "--klt-pdk-root", str(other.path.parent))
        records = []
        build_record = report.build_record

        def capture_record(**kwargs):
            record = build_record(**kwargs)
            records.append(record)
            return record

        def fake_invoke(request, outdir, backend, workdir, list_key, hosts):
            (deck,) = json.loads(request.read_text())["decks"]
            stdout = outdir / "stdout.bin"
            outdir.mkdir(parents=True, exist_ok=True)
            stdout.write_text("m_vth_mv = 1\nm_vhi = 3\nm_vlo = 0\n")
            result = {"mode": "decks", "status": "pass", "units": [
                {"id": deck["id"], "exit_code": 0, "stdout": stdout.name}
            ]}
            return subprocess.CompletedProcess([], 0), result, 0.0

        for backend in (None, "local", "local-parallel"):
            if backend is None:
                self.clear_fleet_env()
            else:
                self.set_fleet_env(backend)
            for transport in ("auto", "decks"):
                self._write_manifest(klt_measure=None if transport == "auto" else KLT_MEASURE)
                with self.subTest(backend=backend, transport=transport):
                    with mock.patch.object(cli, "find_pdk", side_effect=find_pdk), \
                         mock.patch.object(klt_backend, "_invoke_klt", side_effect=fake_invoke) as invoke, \
                         mock.patch.object(report, "build_record", side_effect=capture_record):
                        code, _, err = self.main(*args, "--klt-transport", transport)
                    self.assertEqual(code, cli.EXIT_OK, err)
                    self.assertEqual(find_pdk().path, self.pdk.path)
                    request = invoke.call_args.args[0]
                    spec = json.loads(request.read_text())
                    self.assertEqual(Path(spec["models"]["pdk_root"]), expected_root)
                    deck = (request.parent / spec["decks"][0]["deck"]).read_text()
                    self.assertIn(f'.include "{expected_pdk / "libs.tech/ngspice/design.ngspice"}"', deck)
                    self.assertIn(f'.lib "{expected_pdk / klt_backend.MODELS_LIB}"', deck)
                    recorded = records[-1]["environment"]["pdk"]
                    self.assertEqual(Path(recorded["path"]), expected_pdk)
                    self.assertEqual(recorded["open_pdks_version"], "f6eeac7")
                    rendered = report.render_record(records[-1], self.tb.experiment)
                    self.assertIn(f"open_pdks `f6eeac7` ({expected_pdk},", rendered)

    def test_request_transport_refuses_klt_pdk_root_before_launch(self):
        other = fake_pdk(self.root / "other" / self.pdk.variant)
        single = ("--corners", "tt", "--temps", "27", "--supply-tol", "0")
        for transport in ("request", "auto"):
            with self.subTest(transport=transport, override=True):
                stop = AssertionError("dispatched")
                with mock.patch.object(cli.klt_backend, "run_grid_klt", side_effect=stop) as request, \
                     mock.patch.object(cli.klt_backend, "run_decks_klt", side_effect=stop) as decks:
                    code, _, err = self.main(*single, "--klt-transport", transport,
                                             "--klt-pdk-root", str(other.path.parent))
                self.assertEqual(code, cli.EXIT_ENVIRONMENT, err)
                self.assertIn("--klt-pdk-root", err)
                self.assertIn("decks transport", err)
                self.assertIn("'request'", err)
                self.assertIn("Remove --klt-pdk-root", err)
                self.assertIn("--klt-transport decks", err)
                request.assert_not_called()
                decks.assert_not_called()
            with self.subTest(transport=transport, override=False):
                with mock.patch.object(cli.klt_backend, "run_grid_klt",
                                       side_effect=self.fake_run_grid_klt) as request:
                    code, _, err = self.main(*single, "--klt-transport", transport)
                self.assertEqual(code, cli.EXIT_OK, err)
                request.assert_called_once()

    def test_invalid_local_deck_override_is_refused_before_launch(self):
        self.set_fleet_env("local")
        self._write_manifest(klt_measure=None)
        with mock.patch.object(klt_backend, "run_decks_klt", side_effect=AssertionError("launched")) as decks:
            code, _, err = self.main("--corners", "tt", "--temps", "27", "--supply-tol", "0",
                                     "--klt-pdk-root", str(self.root / "missing"))
        self.assertEqual(code, cli.EXIT_ENVIRONMENT)
        self.assertIn("--klt-pdk-root", err)
        decks.assert_not_called()

    def test_klt_error_stops_without_local_fallback(self):
        boom = klt_backend.KltError("klt sim produced no JSON report")
        with mock.patch.object(cli.klt_backend, "run_grid_klt", side_effect=boom) as req, \
             mock.patch.object(cli.runner, "run_point") as local:
            code, _, err = self.main()
        self.assertEqual(code, cli.EXIT_ENVIRONMENT)
        self.assertIn("no JSON report", err)
        req.assert_called_once()
        local.assert_not_called()

    def test_unknown_backend_is_refused_before_running(self):
        with mock.patch.object(cli.klt_backend, "run_grid_klt") as req:
            code, _, err = self.main("--backend", "klt-batch")
        self.assertEqual(code, cli.EXIT_ENVIRONMENT)
        self.assertIn("unknown --backend", err)
        req.assert_not_called()

    # --- stored evidence (issue #237): bytes go to the artifact store, not git

    def main_write(self, *extra):
        """A recording run (no --no-write) against the temp tree as the repo."""
        argv = [str(self.tb_dir), "--quiet", "--subset-reason", "unit test",
                "--backend", "klt:batch", *extra]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "REPO_ROOT", self.root), \
             mock.patch.object(cli.runner, "ngspice_version", return_value="ngspice-44"), \
             redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv)
        return code, out.getvalue(), err.getvalue()

    def grid_with_log(self, tb, pdk, points, workdir, manifest, **kwargs):
        results, info = self.fake_run_grid_klt(tb, pdk, points, workdir, manifest, **kwargs)
        log_dir = kwargs["log_dir"]
        log_dir.mkdir(parents=True)
        (log_dir / "tt_27c_3.30v.log").write_text("log\n")
        return results, info

    @staticmethod
    def fake_put(files, repo_root):
        entries = [
            {"name": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
             "size": path.stat().st_size}
            for path, name in files
        ]
        return {"schema_version": 1, "entries": sorted(entries, key=lambda e: e["name"])}, []

    def test_recording_run_is_refused_before_simulating_when_store_unavailable(self):
        exp = self.root / "kltx-exp"
        with mock.patch.object(cli.evidence_store, "preflight",
                               side_effect=cli.evidence_store.StoreError("no broker")), \
             mock.patch.object(cli.klt_backend, "run_grid_klt") as klt:
            code, _, err = self.main_write()
        self.assertEqual(code, cli.EXIT_STORE)
        self.assertIn("no broker", err)
        klt.assert_not_called()
        self.assertFalse((exp / "records").exists())
        self.assertFalse((self.root / "manifests").exists())

    def test_put_failure_after_the_grid_commits_nothing_and_keeps_staged_bytes(self):
        exp = self.root / "kltx-exp"
        with mock.patch.object(cli.evidence_store, "preflight"), \
             mock.patch.object(cli.evidence_store, "refuse_tracked_stage"), \
             mock.patch.object(cli.klt_backend, "run_grid_klt", side_effect=self.grid_with_log), \
             mock.patch.object(cli.evidence_store, "put_files",
                               side_effect=cli.evidence_store.StoreError("broker_unreachable")):
            code, _, err = self.main_write()
        self.assertEqual(code, cli.EXIT_STORE)
        self.assertIn("broker_unreachable", err)
        self.assertFalse((exp / "records").exists())
        self.assertFalse((exp / "corners").exists())
        self.assertFalse((exp / "netlist-snapshots").exists())
        self.assertFalse((self.root / "manifests").exists())
        staged = list((self.root / ".work" / ".stage" / "kltx-exp").rglob("*.log"))
        self.assertEqual(len(staged), 1)

    def test_stored_run_commits_only_the_manifest_and_record(self):
        exp = self.root / "kltx-exp"
        with mock.patch.object(cli.evidence_store, "preflight"), \
             mock.patch.object(cli.evidence_store, "refuse_tracked_stage"), \
             mock.patch.object(cli.klt_backend, "run_grid_klt", side_effect=self.grid_with_log), \
             mock.patch.object(cli.evidence_store, "put_files", side_effect=self.fake_put):
            code, _, err = self.main_write()
        self.assertEqual(code, cli.EXIT_OK, err)
        (record,) = (exp / "records").glob("*.md")
        rid = record.stem
        self.assertFalse((exp / "corners").exists())
        self.assertFalse((exp / "netlist-snapshots").exists())
        manifest = json.loads(
            (self.root / "manifests" / "artifacts" / f"kltx-exp-{rid}.manifest.json").read_text()
        )
        self.assertEqual(
            [e["name"] for e in manifest["entries"]],
            [f"sim/kltx-exp/corners/{rid}/tt_27c_3.30v.log",
             f"sim/kltx-exp/netlist-snapshots/{rid}.spice"],
        )
        text = record.read_text()
        self.assertIn("## Stored evidence", text)
        self.assertIn(manifest["entries"][0]["sha256"], text)

    def test_manifest_edited_during_a_run_reaches_neither_request_nor_record(self):
        """The CLI reads tb.json once per run (issue #618).

        The validated bench, the transport choice, the request and the digest
        in the record used to come from separate reads, so an edit made while
        a run was in flight could be mixed into one record.
        """
        path = self.tb_dir / "tb.json"
        loaded = path.read_bytes()
        edited = json.dumps(dict(
            self.manifest,
            klt_supply_source="vedited",
            derive=["print v(out)"],  # a reread would move `auto` to the decks transport
            checks={"vhi": {"min": 0.5}},
        )).encode()
        real_load = testbench.load
        requests = []

        def load_then_edit(*args, **kwargs):
            tb = real_load(*args, **kwargs)
            path.write_bytes(edited)
            return tb

        def fake_klt(request, *_args, **_kwargs):
            requests.append(json.loads(request.read_text()))
            axes = requests[-1]["corners"]
            (supplies,) = axes["supply_v"].values()
            report_ = {
                "status": "pass",
                "corners": [
                    self.corner(p["name"], t, v, {"vth_mv": 0.001, "vhi": 3.0, "vlo": 0.0})
                    for p in axes["process"] for t in axes["temperature_c"] for v in supplies
                ],
                "provenance": {"klt_version": "9.9.9"},
                "environment": {"engine_version": "45"},
            }
            return subprocess.CompletedProcess([], 0, "", ""), report_, 0.0

        with mock.patch.object(cli.tb_mod, "load", side_effect=load_then_edit), \
             mock.patch.object(cli.evidence_store, "preflight"), \
             mock.patch.object(cli.evidence_store, "refuse_tracked_stage"), \
             mock.patch.object(cli.evidence_store, "put_files", side_effect=self.fake_put), \
             mock.patch.object(klt_backend, "_invoke_klt", side_effect=fake_klt):
            code, _, err = self.main_write()
        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertEqual(path.read_bytes(), edited)  # the edit did land mid-run

        (request,) = requests  # the request transport, as the loaded bench selects
        self.assertEqual(list(request["corners"]["supply_v"]), ["vsup"])
        self.assertEqual(request["measurements"], [
            klt_backend.measurement(name, KLT_MEASURE[name], self.manifest["checks"][name])
            for name in self.manifest["measure"]
        ])
        (record,) = (self.root / "kltx-exp" / "records").glob("*.md")
        self.assertIn(f"- Manifest sha256: `{hashlib.sha256(loaded).hexdigest()}`",
                      record.read_text())

        fresh = testbench.load(self.tb_dir)
        self.assertEqual(fresh.manifest_sha256, hashlib.sha256(edited).hexdigest())
        self.assertEqual(klt_backend.select_transport("auto", fresh.manifest), "decks")

    def test_klt_backend_does_not_need_local_ngspice(self):
        with mock.patch.object(cli.klt_backend, "run_grid_klt", side_effect=self.fake_run_grid_klt):
            code, _, _ = self.main(ngspice=None)
        self.assertEqual(code, cli.EXIT_OK)


# A bench in the shape of the six unmapped manifests: `.control`-only derived
# vectors (no klt_measure), a DUT fragment, a params block, an option.
DECK_DERIVE = ["let rvec = (v(a) - v(b))*2", "print rvec"]
DECK_MEASURE = {"r0": "rvec[0]", "rmax": "maximum(rvec)"}


class KltDeckTests(_KltFixture):
    """The deck-list transport must ship the harness's own deck, unchanged."""

    def setUp(self):
        super().setUp()
        self.manifest = {
            "name": "deckx", "netlist": "x.spice", "dut": "dut.spice",
            "measure": DECK_MEASURE, "derive": DECK_DERIVE,
            "analyses": ["dc vsw 0 1 0.1"], "corners": ["tt", "ff"],
            "temperatures_c": [-40, 27], "supply_tolerance": 0.1,
            "params": {"tbit": "83.33n"}, "options": ["reltol=1e-5"],
        }
        (self.tb_dir / "dut.spice").write_text(".subckt d a b\nr1 a b 1k\n.ends\n")
        self._write_manifest()
        self.tb = testbench.load(self.tb_dir, dut=self.tb_dir / "dut.spice")

    def build(self, points=None, **kw):
        path = klt_backend.build_deck_request(
            self.tb, self.pdk, points or self.points, self.workdir, 123, kw.pop("backend", "batch"), **kw
        )
        return json.loads(path.read_text())

    def deck_text(self, point):
        return (self.workdir / f"{point.corner_id}.spice").read_text()

    @staticmethod
    def normalize(text, pairs):
        for old, new in pairs:
            text = text.replace(old, new)
        return text

    def test_request_is_a_deck_list_without_corner_fields(self):
        req = self.build()
        self.assertEqual(req["engine"], "ngspice")
        self.assertEqual(req["backend"], "batch")
        self.assertEqual(req["options"], {"timeout_s": 123})
        for forbidden in ("netlist", "corners", "analysis", "measurements", "monte_carlo"):
            self.assertNotIn(forbidden, req)
        self.assertEqual([d["id"] for d in req["decks"]], [p.corner_id for p in self.points])
        self.assertEqual(len({d["id"] for d in req["decks"]}), len(self.points))

    def test_every_grid_point_gets_a_deck_in_seed_and_corner_order(self):
        req = self.build()
        self.assertEqual(len(req["decks"]), len(self.points))  # none silently dropped
        for deck, point in zip(req["decks"], self.points):
            self.assertEqual(deck["deck"], f"{point.corner_id}.spice")
            text = self.deck_text(point)
            self.assertIn(f".temp {point.temp_c!r}", text)
            self.assertIn(f".param vdd_val={point.vdd!r}", text)
            for section in point.corner.sections:
                self.assertIn(f"typical" if section == "typical" else section, text)

    def test_deck_equals_the_local_deck_except_file_references(self):
        self.build()
        refs_pairs = lambda: [
            (str(self.pdk.design_include), "$PDK_ROOT/gf180mcuD/libs.tech/ngspice/design.ngspice"),
            (str(self.pdk.model_lib), "$PDK_ROOT/gf180mcuD/libs.tech/ngspice/sm141064.ngspice"),
            (str(self.tb.dut), klt_backend.DECK_DUT_NAME),
            (str(self.tb.netlist), klt_backend.DECK_NETLIST_NAME),
        ]
        for point in self.points:
            with self.subTest(point=point.corner_id):
                local = runner.compose_deck(self.tb, self.pdk, point)
                self.assertEqual(self.normalize(local, refs_pairs()), self.deck_text(point))

    def test_control_block_derive_and_measure_are_preserved_verbatim(self):
        self.build()
        text = self.deck_text(self.points[0])
        for statement in DECK_DERIVE:
            self.assertIn(f"  {statement}\n", text)
        for name, expr in DECK_MEASURE.items():
            self.assertIn(f"  let m_{name} = {expr}\n", text)
            self.assertIn(f"  print m_{name}\n", text)
        self.assertIn(".options reltol=1e-5", text)
        self.assertIn(".param tbit=83.33n", text)

    def test_fragments_are_staged_byte_for_byte(self):
        self.build()
        for src, name in ((self.tb.netlist, klt_backend.DECK_NETLIST_NAME),
                          (self.tb.dut, klt_backend.DECK_DUT_NAME)):
            self.assertEqual((self.workdir / name).read_bytes(), src.read_bytes())

    def test_default_compose_deck_is_unchanged_by_the_refs_hook(self):
        text = runner.compose_deck(self.tb, self.pdk, self.points[0])
        self.assertIn(f'.include "{self.pdk.design_include}"', text)
        self.assertIn(f'.include "{self.tb.dut}"', text)
        self.assertIn(f'.include "{self.tb.netlist}"', text)

    def test_nested_includes_in_a_fragment_are_rejected_explicitly(self):
        (self.tb_dir / "dut.spice").write_text(".include other.spice\n.subckt d a b\n.ends\n")
        self.tb = testbench.load(self.tb_dir, dut=self.tb_dir / "dut.spice")
        with self.assertRaisesRegex(klt_backend.KltError, "unsupported, not dropped"):
            self.build()

    def test_pdk_outside_its_root_is_rejected(self):
        other = fake_pdk(self.root / "elsewhere" / "gf180mcuD")
        pdk = Pdk(path=self.pdk.path, variant="gf180mcuD", source="t")
        with mock.patch.object(Pdk, "model_lib", new_callable=mock.PropertyMock,
                               return_value=other.model_lib):
            with self.assertRaisesRegex(klt_backend.KltError, "not under the PDK root"):
                klt_backend.build_deck_request(self.tb, pdk, self.points, self.workdir, 5, "batch")

    def test_default_pdk_reference_is_the_pdk_root_literal(self):
        req = self.build()
        self.assertEqual(req["models"], {"pdk": "gf180mcuD"})
        text = self.deck_text(self.points[0])
        self.assertIn('.include "$PDK_ROOT/gf180mcuD/libs.tech/ngspice/design.ngspice"', text)
        self.assertIn('.lib "$PDK_ROOT/gf180mcuD/libs.tech/ngspice/sm141064.ngspice" ', text)

    def test_explicit_executor_pdk_root_is_named_verbatim(self):
        req = self.build(pdk_root="/opt/pdk/")
        self.assertEqual(req["models"]["pdk_root"], "/opt/pdk/")
        text = self.deck_text(self.points[0])
        self.assertIn('.include "/opt/pdk/gf180mcuD/libs.tech/ngspice/design.ngspice"', text)
        self.assertNotIn("$PDK_ROOT", text)

    def test_runner_version_check_is_forwarded(self):
        self.assertEqual(
            self.build(runner_version_check="warn")["batch"],
            {"runner_version_check": "warn", "capacity_wait_s": klt_backend.BATCH_CAPACITY_WAIT_S},
        )

    # ---- result mapping ------------------------------------------------

    def unit(self, point, out, err="", *, status="pass", exit_code=0, timed_out=False, write=True):
        rel = f"{point.corner_id}/stdout.bin"
        if write:
            d = self.workdir / "klt-out" / point.corner_id
            d.mkdir(parents=True, exist_ok=True)
            (d / "stdout.bin").write_bytes(out.encode())
            (d / "stderr.bin").write_bytes(err.encode())
        return {"id": point.corner_id, "status": status, "exit_code": exit_code,
                "timed_out": timed_out, "duration_s": 0.25, "deck_sha256": "ab" * 32,
                "stdout": rel, "stderr": f"{point.corner_id}/stderr.bin", "diagnostics": []}

    GOOD = "r0 = 1.0e+03\nm_r0 = 1.5e+03\nm_rmax = 2.5e+03\n"

    def report(self, units):
        return {"mode": "decks", "status": "pass", "units": units,
                "environment": {"klt_version": "9.9.9", "engine_version": "45",
                                "remote": {"job_id": "job-7"}}}

    def run_decks(self, build_report, log_dir=None, **kw):
        def fake_run(cmd, **kwargs):
            self.last_cmd = cmd
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(build_report()), stderr="")
        with mock.patch.object(klt_backend.subprocess, "run", side_effect=fake_run):
            return klt_backend.run_decks_klt(
                self.tb, self.pdk, self.points, self.workdir, backend="batch", log_dir=log_dir, **kw
            )

    def test_results_parse_like_the_local_runner_and_keep_grid_order(self):
        results, info = self.run_decks(
            lambda: self.report([self.unit(p, self.GOOD) for p in reversed(self.points)]))
        self.assertEqual([r.point for r in results], self.points)
        for r in results:
            self.assertEqual(r.status, "ok")
            self.assertEqual(r.measurements, {"r0": 1500.0, "rmax": 2500.0})  # no re-scaling
        self.assertEqual(self.last_cmd[-2:], ["--backend", "batch"])
        self.assertEqual(info["transport"], "decks")
        self.assertEqual(info["remote"], {"job_id": "job-7"})
        self.assertEqual(info["units"], len(self.points))
        self.assertEqual(len(info["decks_sha256"]), 64)

    def test_same_output_classifies_identically_to_run_point(self):
        for out in (self.GOOD, "m_r0 = 1.0e+00\n", "Error: no such vector rvec\n", ""):
            with self.subTest(out=out[:20]):
                results, _ = self.run_decks(
                    lambda: self.report([self.unit(p, out) for p in self.points]))
                ngspice = subprocess.CompletedProcess([], 0, stdout=out, stderr="")
                with mock.patch.object(runner.subprocess, "run", return_value=ngspice):
                    expect = runner.run_point(self.tb, self.pdk, self.points[0], self.root / "probe")
                got = results[0]
                self.assertEqual((got.status, got.measurements, got.missing, got.message),
                                 (expect.status, expect.measurements, expect.missing, expect.message))

    def test_partial_measurements_are_failed_with_the_missing_names(self):
        results, _ = self.run_decks(
            lambda: self.report([self.unit(p, "m_r0 = 1.0\n") for p in self.points]))
        self.assertEqual(results[0].status, "failed")
        self.assertEqual(results[0].missing, ["rmax"])

    def test_missing_unit_is_an_error_not_dropped(self):
        results, _ = self.run_decks(
            lambda: self.report([self.unit(p, self.GOOD) for p in self.points[1:]]))
        self.assertEqual(len(results), len(self.points))
        self.assertEqual(results[0].status, "error")
        self.assertEqual(results[0].missing, list(DECK_MEASURE))
        self.assertIn("missing from klt deck report", results[0].message)

    def test_timeout_is_an_error_with_all_measurements_missing(self):
        results, _ = self.run_decks(lambda: self.report(
            [self.unit(p, "", status="timeout", exit_code=None, timed_out=True) for p in self.points]),
            timeout_s=77)
        self.assertEqual(results[0].status, "error")
        self.assertEqual(results[0].missing, list(DECK_MEASURE))
        self.assertIn("timed out after 77s", results[0].message)

    def test_process_failure_without_streams_is_an_error(self):
        results, _ = self.run_decks(lambda: self.report(
            [self.unit(p, "", status="error", exit_code=None, write=False) for p in self.points]))
        self.assertEqual(results[0].status, "error")
        self.assertIn("no captured streams", results[0].message)

    def test_exit_zero_with_no_measurements_is_not_a_pass(self):
        results, _ = self.run_decks(
            lambda: self.report([self.unit(p, "ngspice finished\n") for p in self.points]))
        self.assertEqual(results[0].status, "failed")

    def test_raw_logs_use_the_local_log_layout(self):
        log_dir = self.root / "logs"
        results, _ = self.run_decks(
            lambda: self.report([self.unit(p, self.GOOD, "warn\n") for p in self.points]),
            log_dir=log_dir)
        self.assertEqual(results[0].log, f"{self.points[0].corner_id}.log")
        self.assertEqual((log_dir / results[0].log).read_text(), self.GOOD + "\nwarn\n")
        self.assertEqual(results[0].deck, f"{self.points[0].corner_id}.spice")

    def test_a_corner_report_is_not_accepted_as_a_deck_report(self):
        with self.assertRaisesRegex(klt_backend.KltError, "deck-list report"):
            self.run_decks(lambda: {"status": "pass", "units": [], "corners": []})

    def test_deck_transport_refuses_local_fanout_before_launch(self):
        with mock.patch.object(klt_backend.subprocess, "run") as run:
            with self.assertRaisesRegex(klt_backend.KltError, "must go to the fleet"):
                klt_backend.run_decks_klt(self.tb, self.pdk, self.points, self.workdir,
                                          backend="local")
        run.assert_not_called()

    def test_transport_selection(self):
        with_measure = {"klt_measure": {"a": "x"}}
        self.assertEqual(klt_backend.select_transport("auto", with_measure), "request")
        self.assertEqual(klt_backend.select_transport("auto", {}), "decks")
        self.assertEqual(klt_backend.select_transport("decks", with_measure), "decks")
        printed = dict(with_measure, derive=["let vec = v(out)", "  PRINT vec"])
        self.assertEqual(klt_backend.select_transport("auto", printed), "decks")
        self.assertEqual(klt_backend.select_transport("decks", printed), "decks")
        with self.assertRaisesRegex(klt_backend.KltError, "print"):
            klt_backend.select_transport("request", printed)
        with self.assertRaises(klt_backend.KltError):
            klt_backend.select_transport("bogus", {})


class RepoManifestContractTests(unittest.TestCase):
    """Audit of the repo's real benches: every one must have a supported klt route."""

    SIM = Path(__file__).resolve().parents[1]

    def manifests(self):
        return sorted(self.SIM.glob("*/testbench/tb.json"))

    def test_all_ten_benches_are_audited(self):
        self.assertEqual(len(self.manifests()), 10)

    def test_every_bench_has_exactly_one_resolved_transport(self):
        # Scalar-only mapped benches use requests. The pull-up needs its
        # printed trim-code table and therefore uses decks despite its mapping.
        expected = {
            "diff-receiver-sensitivity": "request",
            "se-receiver-dp-thresholds": "request",
            "se-receiver-dm-thresholds": "request",
            "dplus-pullup-tolerance": "decks",
            "driver-jitter": "request",
        }
        for path in self.manifests():
            manifest = json.loads(path.read_text())
            slug = path.parent.parent.name
            with self.subTest(bench=slug):
                self.assertEqual(klt_backend.select_transport("auto", manifest),
                                 expected.get(slug, "decks"))

    def test_klt_measure_keys_match_measure_keys_where_declared(self):
        for path in self.manifests():
            manifest = json.loads(path.read_text())
            if "klt_measure" in manifest:
                self.assertEqual(set(manifest["klt_measure"]), set(testbench.load(path).measure))

    def test_decks_transport_covers_every_bench_without_nested_includes(self):
        for path in self.manifests():
            tb = testbench.load(path.parent)
            with self.subTest(bench=tb.experiment):
                klt_backend._check_fragment("netlist", tb.netlist)
                if tb.dut is not None:
                    klt_backend._check_fragment("dut", tb.dut)

    def test_decks_transport_leaves_measure_derive_checks_untouched(self):
        pdk = Pdk(path=Path("/pdk/gf180mcuD"), variant="gf180mcuD", source="t")
        refs = runner.DeckRefs("$PDK_ROOT/a", "$PDK_ROOT/b", "dut.spice", "tb.spice")
        point = corners.build_grid(corners.resolve_corners(["tt"]), (27,), [3.3])[0]
        for path in self.manifests():
            tb = testbench.load(path.parent)
            with self.subTest(bench=tb.experiment):
                text = runner.compose_deck(tb, pdk, point, refs)
                if tb.measure_cards:
                    for card in tb.measure_cards:
                        self.assertIn(f"\n{card}\n", text)
                    continue
                for statement in tb.derive:
                    self.assertIn(f"  {statement}\n", text)
                for name, expr in tb.measure.items():
                    self.assertIn(f"  let m_{name} = {expr}\n", text)
                for analysis in tb.analyses:
                    self.assertIn(f"  {analysis}\n", text)


if __name__ == "__main__":
    unittest.main()
