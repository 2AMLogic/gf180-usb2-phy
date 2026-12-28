"""``sim/diff-receiver-mc/summarize.py``: the per-point summary and its gates (issue #579).

The gates decide whether a campaign may be cited, so each one is checked on a
synthetic workdir where exactly one thing is wrong at a time.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import math
import statistics
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "sim" / "diff-receiver-mc" / "summarize.py"

_spec = importlib.util.spec_from_file_location("diff_receiver_mc_summarize", SCRIPT)
summ = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(summ)

from harness import mc_requests, testbench

ROWS = ("vth_cm080_mv", "vth_cm165_mv", "vth_cm250_mv", "hi_cm080", "lo_cm080", "hi_cm165", "lo_cm165", "hi_cm250", "lo_cm250")
NON_VTH = ROWS[3:]
VTH_SIGMA = {"vth_cm080_mv": 0.006, "vth_cm165_mv": 0.007, "vth_cm250_mv": 0.011}
DUT = "layout/analog/extracted/differential_receiver_parasitic_reordered.spice"
POINT0, POINT44 = "tt/2.970V/-40C", "fs/3.630V/125C"
TARGETS = {
    "degraded": {r for r in ROWS if r.startswith(("vth_", "lo_"))},
    "degraded_neg": {r for r in ROWS if r.startswith("hi_")},
}
MODEL_SHA256 = hashlib.sha256(b"expected gf180 model library").hexdigest()
# Staging rewrites the top library's include paths, so shipped != source bytes.
STAGED_SHA256 = hashlib.sha256(b"staged gf180 model library").hexdigest()
CARDS_SHA256 = hashlib.sha256(b"expected gf180 device cards").hexdigest()
MODEL_FILES = {"sm141064.ngspice": MODEL_SHA256, "sm141064.spice": CARDS_SHA256}
SHIPPED = {"sm141064.ngspice": STAGED_SHA256, "sm141064.spice": CARDS_SHA256}


def expected_inputs(expected_n):
    """Stand in for the PDK and klt dry run, matching the synthetic decks and draws below."""
    schedule = {(pid, k): (1000 * i + k + 1, i + 1, k + 1)
                for i, pid in enumerate(points_45()) for k in range(expected_n)}
    return {
        "deck_sha256": {v: hashlib.sha256(f"deck {v}\n".encode()).hexdigest() for v in summ.VARIANTS},
        "seed_schedule_sha256": summ.seed_digest(schedule),
        "staged_model_files": {name: {"sha256": SHIPPED[name], "source_sha256": digest}
                               for name, digest in MODEL_FILES.items()},
    }


REAL_EXPECTED_INPUTS = summ.expected_inputs


# A complete schematic `klt yield` report, for runs that test some other gate.
SCHEMATIC = Path()


def schematic_report() -> str:
    return json.dumps({"measurements": [
        {"name": r, "n": 4500, "distribution": {"mean": -0.02, "stddev": 0.005}} for r in ROWS]})


def setUpModule():
    global SCHEMATIC
    tmp = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(tmp.cleanup)
    SCHEMATIC = Path(tmp.name) / "yield.json"
    SCHEMATIC.write_text(schematic_report())
    patcher = mock.patch.object(summ, "expected_inputs", side_effect=expected_inputs)
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)


def worker_environment(files=SHIPPED):
    return {"pdk": {"models_staged": True},
            "model_inputs": [{"name": name, "sha256": digest} for name, digest in files.items()]}
BENCH = REPO / "sim" / "diff-receiver-sensitivity"
REQUEST = mc_requests.build_request(
    testbench.load(BENCH), SimpleNamespace(variant="gf180mcuD"),
    json.loads((BENCH / "testbench" / "tb.json").read_bytes()), 100, 20261017,
)


def points_45():
    return [f"{p}/{v}V/{t}C" for p in ("tt", "ss", "ff", "sf", "fs")
            for v in ("2.970", "3.300", "3.630") for t in (-40, 27, 125)]


def draw(pid, i, k, status):
    process, volts, temp = pid.split("/")
    return {
        "corner_id": f"{pid}/mc{k}", "process": process, "supply_v": {"vsup": float(volts[:-1])},
        "temperature_c": float(temp[:-1]), "status": status, "runtime_s": 0.2,
        "measurements": [],
        "monte_carlo": {
            "sample_index": k, "seed": 1000 * i + k + 1, "process_seed": i + 1, "mismatch_seed": k + 1,
        },
    }


def report(n=100, sigma=None, point_ids=None, limits=None, status="pass", rows=ROWS, seed=20261017,
           vary="mismatch"):
    """A `klt sim --format json` MC report with ``sigma[name]`` (sample sigma) at every point."""
    sigma = sigma or {}
    point_ids = point_ids if point_ids is not None else points_45()
    limits = limits if limits is not None else {r: summ.EXPECTED_LIMITS[r] for r in rows}
    measurements = [{"name": r, "unit": None, "limits": limits[r], "status": "pass", "monte_carlo": {
        "n": n * len(point_ids), "errored": 0, "inconclusive": 0, "mean": -0.02, "stddev": sigma.get(r, 0.0),
        "min": -0.03, "max": -0.01,
        "by_corner": [{"corner_id": pid, "n": n, "errored": 0, "inconclusive": 0, "mean": -0.02,
                       "stddev": sigma.get(r, 0.0), "min": -0.03, "max": -0.01} for pid in point_ids]}}
        for r in rows]
    corners = [draw(pid, i, k, status) for i, pid in enumerate(point_ids) for k in range(n)]
    for corner in corners:
        index = corner["monte_carlo"]["sample_index"]
        for row in rows:
            center = -0.02 if row.startswith("vth_") else 0.975 if row.startswith("hi_") else 0.025
            spread = sigma.get(row, 0.0) * math.sqrt((n - 1) / n)
            value = center + (-spread if index % 2 == 0 else spread)
            corner["measurements"].append({
                "name": row, "value": value if status != "error" else None, "status": status,
            })
    return {
        "netlist": {"path": None, "scope": "external"},
        "status": status,
        "corner_count": len(corners), "passed": len(corners) if status == "pass" else 0,
        "failed": 0 if status == "pass" else len(corners), "errored": 0, "inconclusive": 0,
        "provenance": {"klt_version": "0.0"},
        "environment": {"engine_version": "47", "engine_host": "worker", "backend": {"resolved": "batch"},
                        "netlist_sha256": None, "monte_carlo": {"n": n, "seed": seed, "vary": vary},
                        "staged_model_inputs": [
                            {"name": name, "sha256": SHIPPED[name], "source_sha256": digest}
                            for name, digest in MODEL_FILES.items()
                        ],
                        "remote": {"fleet": [
                            {"provider": "aws-batch-fleet", "job_id": "klt-sim-0", "state": "done",
                             "instance_type": "m6i.4xlarge", "elapsed_seconds": 12,
                             "worker_environment": worker_environment()},
                        ]}},
        "measurements": measurements,
        "corners": corners,
    }


def write_worker_evidence(d: Path, job: dict, draws: list[dict], digest: str, *, explicit=False):
    path = d / "fleet" / job["job_id"]
    path.mkdir(parents=True, exist_ok=True)
    if explicit:
        req = {"_explicit_points": [{
            **{key: draw[key] for key in ("process", "supply_v", "temperature_c")},
            "process_sections": summ.EXPECTED_SECTIONS[draw["process"]],
            "process_section_libs": None,
            "sample_index": draw["monte_carlo"]["sample_index"],
        } for draw in draws]}
    else:
        req = {"corners": REQUEST["corners"]}
    req.update({key: REQUEST[key] for key in ("measurements", "models", "analysis")})
    (path / "request.json").write_text(json.dumps(req))
    (path / "report.json").write_text(json.dumps({
        "environment": {"netlist_sha256": digest, "models_lib_sha256": STAGED_SHA256},
        "corners": draws,
    }))
    return path


def write_variant(work: Path, variant: str, rep: dict, staged="match", dut=DUT) -> None:
    """Write ``<variant>/report.json``; with ``staged`` not None also a deck and its provenance.

    ``staged`` is the client digest: the deck's own (``"match"``) or a different
    value. Each identified job gets matching worker evidence by default.
    """
    d = work / variant
    d.mkdir(parents=True, exist_ok=True)
    if staged is not None:
        (d / "body.spice").write_text(f"deck {variant}\n")
        digest = hashlib.sha256((d / "body.spice").read_bytes()).hexdigest()
        (d / "deck-provenance.json").write_text(json.dumps({
            "variant": variant, "dut": dut, "dut_sha256": hashlib.sha256((REPO / dut).read_bytes()).hexdigest(),
            "dut_provenance_class": "extracted", "body_spice_sha256": digest,
        }))
        rep["environment"]["netlist_sha256"] = digest if staged == "match" else staged
        remote = rep["environment"].get("remote") or {}
        fleet = remote.get("fleet", [remote])
        for job in fleet:
            if job and job.get("job_id"):
                write_worker_evidence(d, job, rep["corners"], digest)
    (d / "report.json").write_text(json.dumps(rep))


def load(rep: dict, variant="mismatch", **kw):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        write_variant(work, variant, rep, **kw)
        return summ.load_variant(work, variant)


WRITE_KEYS = ("staged", "dut")


def campaign(work: Path, **overrides):
    """Four clean variants; ``overrides[name]`` are ``report()`` kwargs, plus ``dut`` / ``staged`` for the deck."""
    for v in summ.VARIANTS:
        kw = dict(overrides.get(v, {}))
        deck_kw = {k: kw.pop(k) for k in WRITE_KEYS if k in kw}
        kw.setdefault("sigma", {} if v == "control" else VTH_SIGMA)
        if v in TARGETS:
            kw.setdefault("status", "fail")
        write_variant(work, v, report(**kw), **deck_kw)


class LoadVariantTest(unittest.TestCase):
    def test_per_point_and_pooled_stats_come_from_draws(self):
        rep = report(n=4, sigma=VTH_SIGMA)
        rep["environment"]["remote"]["fleet"].append(None)
        v = load(rep, staged=None)
        self.assertEqual(points_45(), list(v["points"]))
        self.assertEqual(ROWS, tuple(v["pooled"]))
        self.assertAlmostEqual(0.006, v["points"][POINT0]["vth_cm080_mv"]["stddev"])
        self.assertEqual(0.0, v["points"][POINT0]["hi_cm080"]["stddev"])
        self.assertEqual(4, v["points"][POINT0]["vth_cm080_mv"]["n"])
        self.assertEqual(180, v["pooled"]["vth_cm080_mv"]["n"])
        values = [c["measurements"][0]["value"] for c in rep["corners"]]
        self.assertEqual(statistics.stdev(values), v["pooled"]["vth_cm080_mv"]["stddev"])
        self.assertEqual({"min": 0.2, "max": 0.2}, v["unit_runtime_s"])
        self.assertEqual([("klt-sim-0", "done", 12)], [(j["job_id"], j["state"], j["elapsed_seconds"]) for j in v["jobs"]])
        self.assertEqual(2, v["reported_shards"])
        self.assertEqual(180, v["units"]["passed"])
        self.assertFalse(summ.gate_deck_provenance("mismatch", v, expected_inputs(100))["ok"])
        mc = v["monte_carlo"]
        self.assertEqual((4, 20261017, "mismatch"), (mc["n"], mc["seed"], mc["vary"]))
        self.assertNotIn("mismatch_scale", mc)
        self.assertEqual(1, mc["effective_mismatch_scale"])

    def test_absent_variant_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual({}, summ.load_variant(Path(tmp), "control"))
            # a running `klt sim` client that redirects here has written nothing yet
            (Path(tmp) / "control").mkdir()
            (Path(tmp) / "control" / "report.json").write_text("")
            self.assertEqual({}, summ.load_variant(Path(tmp), "control"))

    def test_provenance_tied_when_worker_report_names_the_recorded_deck(self):
        v = load(report())
        gate = summ.gate_deck_provenance("mismatch", v, expected_inputs(100))
        self.assertTrue(gate["ok"])
        self.assertEqual({"klt-sim-0": hashlib.sha256(b"deck mismatch\n").hexdigest()},
                         gate["worker_deck_sha256_by_job"])
        self.assertEqual(DUT, v["deck_provenance"]["dut"])

    def test_client_deck_digest_must_match_provenance(self):
        variant = load(report(), staged="different-client-digest")
        gate = summ.gate_deck_provenance("mismatch", variant, expected_inputs(100))
        self.assertFalse(gate["ok"])
        self.assertEqual("different-client-digest", gate["client_deck_sha256"])
        self.assertEqual(45, len(variant["points"]))

    def test_digest_describes_the_parsed_report_even_if_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            write_variant(work, "mismatch", report(n=2))
            path = work / "mismatch" / "report.json"
            original = path.read_bytes()
            parse = json.loads

            def replace_after_parse(data):
                parsed = parse(data)
                if isinstance(parsed, dict) and "measurements" in parsed:
                    path.write_text(json.dumps(report(n=2, status="error")))
                return parsed

            with mock.patch.object(summ.json, "loads", side_effect=replace_after_parse):
                v = summ.load_variant(work, "mismatch")
            self.assertEqual("pass", v["status"])
            self.assertEqual(hashlib.sha256(original).hexdigest(), v["report_sha256"])


class ExpectedInputsTest(unittest.TestCase):
    """The real derivation, with the PDK and ``klt`` stubbed."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        design = Path(tmp.name) / "design.ngspice"
        design.write_text(".param sw_stat_mismatch = 0\n")
        self.pdk = SimpleNamespace(design_include=design, variant="gf180mcuD")
        patcher = mock.patch.object(summ, "find_pdk", return_value=self.pdk)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.dry = {
            "units": [{"corner_id": f"{pid}/mc0", "sample_index": 0, "rndseed": i, "process_seed": i,
                       "mismatch_seed": i} for i, pid in enumerate(points_45())],
            # klt ships one file when two source names alias it.
            "staged_files": [{"name": "sm141064.ngspice", "sha256": STAGED_SHA256,
                              "source_sha256": MODEL_SHA256}],
        }

    def test_decks_come_from_the_repository_and_model_files_from_klt(self):
        with mock.patch.object(summ.subprocess, "check_output",
                               return_value=json.dumps(self.dry).encode()) as klt:
            inputs = REAL_EXPECTED_INPUTS(1)
        self.assertIn("--dry-run", klt.call_args.args[0])
        tb = testbench.load(BENCH, dut=DUT)
        for variant in summ.VARIANTS:
            deck, _ = summ.builder.build_inputs(tb, self.pdk, variant, 1, mc_requests.DEFAULT_SEED, 300)
            self.assertEqual(hashlib.sha256(deck.encode()).hexdigest(), inputs["deck_sha256"][variant])
        self.assertEqual(4, len(set(inputs["deck_sha256"].values())))
        self.assertEqual({"sm141064.ngspice"}, inputs["staged_model_files"].keys())

    def test_klt_failure_is_reported_not_raised(self):
        error = summ.subprocess.CalledProcessError(1, "klt", stderr=b"boom")
        with mock.patch.object(summ.subprocess, "check_output", side_effect=error):
            self.assertEqual({"error": "boom"}, REAL_EXPECTED_INPUTS(1))


class YieldSourceTest(unittest.TestCase):
    def test_replaced_source_rejected_before_grading(self):
        hashes = {"nominal": "a" * 64, "negative_control": "b" * 64}
        for replaced in hashes:
            with self.subTest(replaced=replaced):
                sources = {role: {"content_hash": f"sha256:{digest}"} for role, digest in hashes.items()}
                sources[replaced]["content_hash"] = "sha256:" + "c" * 64
                samples = json.dumps({"derivation": sources}).encode()
                with mock.patch.object(summ.subprocess, "check_output", return_value=samples) as klt:
                    with self.assertRaisesRegex(ValueError, "source digest"):
                        summ.run_yield(Path("nominal"), Path("control"), ROWS, hashes)
                self.assertEqual(1, klt.call_count)


class GateCompleteTest(unittest.TestCase):
    def test_full_campaign_passes(self):
        g = summ.gate_complete(load(report(n=100)), 100)
        self.assertTrue(g["ok"], g)
        self.assertEqual([100], g["n_per_point"])
        self.assertTrue(g["limits_match_ratified_spec"])
        self.assertTrue(g["all_ratified_measurements_present"])
        self.assertEqual(4500, g["units"]["passed"])

    def test_pilot_is_not_complete_at_n_100(self):
        self.assertFalse(summ.gate_complete(load(report(n=4)), 100)["ok"])

    def test_expected_n_is_required_and_decides(self):
        self.assertTrue(summ.gate_complete(load(report(n=4)), 4)["ok"])
        self.assertFalse(summ.gate_complete(load(report(n=4)), 100)["ok"])

    def test_missing_point_fails(self):
        g = summ.gate_complete(load(report(point_ids=points_45()[:-1])), 100)
        self.assertFalse(g["ok"])
        self.assertEqual(44, g["points_present"])
        self.assertEqual([POINT44], g["missing_points"])

    def test_limit_failures_are_measured_only_for_injected_controls(self):
        v = load(report(status="fail"), "degraded")
        self.assertFalse(summ.gate_complete(v, 100)["ok"])
        self.assertTrue(summ.gate_complete(v, 100, injected=True)["ok"])
        for field in ("errored", "inconclusive", "failed"):
            with self.subTest(field=field):
                v["units"][field] += 1
                self.assertFalse(summ.gate_complete(v, 100, injected=True)["ok"])
                v["units"][field] -= 1

    def test_errored_unit_fails_and_names_the_point(self):
        rep = report()
        rep["corners"][-1]["status"] = "error"
        rep["corners"][-1]["measurements"][0].update(status="error", value=None)
        g = summ.gate_complete(load(rep), 100)
        self.assertFalse(g["ok"])
        self.assertEqual(1, g["units"]["errored"])
        self.assertEqual([POINT44], g["points_incomplete_or_errored"])

    def test_widened_limit_fails(self):
        limits = summ.EXPECTED_LIMITS.copy()
        limits["vth_cm080_mv"] = {"min": -0.25, "max": 0.25}
        g = summ.gate_complete(load(report(limits=limits)), 100)
        self.assertFalse(g["ok"])
        self.assertFalse(g["limits_match_ratified_spec"])

    def test_fewer_than_nine_measurements_is_not_complete(self):
        g = summ.gate_complete(load(report(rows=ROWS[:1])), 100)
        self.assertFalse(g["ok"])
        self.assertEqual(["vth_cm080_mv"], g["measurements_present"])
        self.assertFalse(g["all_ratified_measurements_present"])
        self.assertFalse(g["limits_match_ratified_spec"])
        self.assertEqual(set(points_45()), set(g["points_incomplete_or_errored"]))

    def test_unexpected_row_is_reported_as_incomplete(self):
        rep = report()
        rep["measurements"][-1]["name"] = "unknown"
        g = summ.gate_complete(load(rep), 100)
        self.assertFalse(g["ok"])
        self.assertFalse(g["limits_match_ratified_spec"])
        self.assertIn("unknown", g["measurements_present"])

    def test_reported_n_must_match_the_number_of_draws(self):
        rep = report(n=4)
        rep["environment"]["monte_carlo"]["n"] = 100
        self.assertFalse(summ.gate_complete(load(rep), 4)["ok"])

    def test_ratified_limits_are_tb_checks_divided_by_scale(self):
        self.assertEqual({"min": -0.2, "max": 0.2}, summ.EXPECTED_LIMITS["vth_cm080_mv"])
        self.assertEqual({"min": 0.9, "max": 1.05}, summ.EXPECTED_LIMITS["hi_cm080"])
        self.assertEqual({"min": -0.05, "max": 0.1}, summ.EXPECTED_LIMITS["lo_cm250"])


class GateSigmaTest(unittest.TestCase):
    def test_control_zero_sigma_passes(self):
        g = summ.gate_sigma(load(report(), "control", staged=None), summ.EXPECTED_ROWS, True)
        self.assertTrue(g["ok"], g)
        self.assertEqual({}, g["violations"])

    def test_control_gate_covers_all_nine_ratified_rows_whatever_the_report_holds(self):
        g = summ.gate_sigma(load(report(rows=ROWS[:1], sigma={"vth_cm080_mv": 0.0}), "control", staged=None),
                            summ.EXPECTED_ROWS, True)
        self.assertEqual(ROWS, tuple(g["rows"]))
        self.assertFalse(g["ok"])
        self.assertEqual(ROWS[1:], tuple(g["violations"][POINT0]))

    def test_control_any_spread_fails_and_names_every_point(self):
        g = summ.gate_sigma(load(report(sigma={"lo_cm250": 1e-13}), "control", staged=None), summ.EXPECTED_ROWS, True)
        self.assertFalse(g["ok"])
        self.assertEqual(points_45(), list(g["violations"]))
        self.assertEqual(["lo_cm250"], g["violations"][POINT0])
        self.assertGreater(g["max_sigma_over_points"]["lo_cm250"], 0.0)

    def test_mismatch_requires_positive_sigma_on_vth_rows_only(self):
        v = load(report(sigma=VTH_SIGMA))
        self.assertTrue(summ.gate_sigma(v, summ.VTH_ROWS, False)["ok"])
        g = summ.gate_sigma(v, ROWS, False)
        self.assertFalse(g["ok"])
        self.assertEqual(NON_VTH, tuple(g["violations"][POINT0]))

    def test_mismatch_zero_vth_sigma_fails(self):
        g = summ.gate_sigma(load(report(sigma={"vth_cm080_mv": 0.006})), summ.VTH_ROWS, False)
        self.assertFalse(g["ok"])
        self.assertEqual(["vth_cm165_mv", "vth_cm250_mv"], g["violations"][POINT0])
        self.assertEqual(45, len(g["violations"]))

    def test_missing_row_counts_as_violation(self):
        v = load(report(sigma=VTH_SIGMA))
        del v["points"][POINT0]["vth_cm080_mv"]
        self.assertEqual(["vth_cm080_mv"], summ.gate_sigma(v, summ.VTH_ROWS, False)["violations"][POINT0])


class BuildTest(unittest.TestCase):
    def setUp(self):
        # The CI environment ships klt without the native yield extension.
        self.yields = {
            v: {"measurements": [
                {"name": row, "n": 4500, "negative_control": {"n": 4500, "verdict": "detected"}}
                for row in rows
            ]}
            for v, rows in TARGETS.items()
        }
        patcher = mock.patch.object(summ, "run_yield", side_effect=self.run_yield)
        self.addCleanup(patcher.stop)
        patcher.start()

    def run_yield(self, nominal, control, rows, hashes):
        self.assertEqual("mismatch", nominal.parent.name)
        variant = control.parent.name
        self.assertEqual(TARGETS[variant], set(rows))
        self.assertEqual(hashlib.sha256(nominal.read_bytes()).hexdigest(), hashes["nominal"])
        self.assertEqual(hashlib.sha256(control.read_bytes()).hexdigest(), hashes["negative_control"])
        return self.yields[variant]

    def schematic(self, tmp: Path) -> Path:
        path = tmp / "yield.json"
        path.write_text(schematic_report())
        return path

    def test_full_campaign_passes_every_gate_and_compares_pooled(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            doc = summ.build(work, self.schematic(work), 100)
            self.assertTrue(doc["all_gates_pass"], json.dumps(doc["gates"])[:1200])
            for k in summ.INPUT_GATES:
                for v in summ.VARIANTS:
                    self.assertTrue(doc["gates"][k][v]["ok"], (k, v))
            for k in summ.CAMPAIGN_GATES:
                self.assertTrue(doc["gates"][k]["ok"], k)
            self.assertEqual(DUT, doc["dut_by_variant"]["mismatch"]["dut"])
            self.assertEqual(20261017, doc["gates"]["same_seed_all_variants"]["by_variant"]["control"])
            self.assertEqual(100, doc["gates"]["same_n_all_variants"]["by_variant"]["degraded"])
            for v in summ.VARIANTS:
                self.assertEqual(45, len(doc["variants"][v]["points"]))
                self.assertEqual(4500, doc["variants"][v]["draw_seeds"]["recorded_draws"])
            for v, rows in TARGETS.items():
                self.assertEqual(4500, doc["variants"][v]["units"]["failed"])
                self.assertTrue(doc["gates"]["negative_control"][v]["ok"])
                self.assertEqual({r: "detected" for r in rows}, doc["gates"]["negative_control"][v]["verdicts"])
            c = doc["pooled_vs_schematic"]["mismatch"]["vth_cm080_mv"]
            self.assertAlmostEqual(0.0, c["mean_shift"])
            self.assertAlmostEqual(1.2 * math.sqrt(45 * 99 / 4499), c["sigma_ratio"])
            self.assertEqual((4500, 4500), (c["schematic_n"], c["extracted_n"]))
            self.assertEqual(hashlib.sha256((work / "yield.json").read_bytes()).hexdigest(),
                             doc["pooled_vs_schematic"]["schematic_report_sha256"])

    def test_partial_schematic_comparison_lists_missing_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            write_variant(work, "mismatch", report(n=2, sigma=VTH_SIGMA))
            schematic = self.schematic(work)
            baseline = json.loads(schematic.read_bytes())
            baseline["measurements"] = baseline["measurements"][:1]
            schematic.write_text(json.dumps(baseline))

            comparison = summ.build(work, schematic)["pooled_vs_schematic"]
            self.assertEqual({ROWS[0]}, comparison["mismatch"].keys())
            self.assertEqual(sorted(ROWS[1:]), comparison["missing_rows"])

    def test_one_bad_variant_fails_the_whole(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            write_variant(work, "mismatch", report(sigma=VTH_SIGMA))
            write_variant(work, "control", report(sigma={"hi_cm080": 1e-7}))
            doc = summ.build(work, SCHEMATIC, 100)
            self.assertFalse(doc["all_gates_pass"])
            self.assertTrue(doc["gates"]["complete"]["control"]["ok"])
            self.assertFalse(doc["gates"]["control_sigma_zero"]["ok"])

    def test_both_injections_must_be_detected_on_every_target_row(self):
        for variant in TARGETS:
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                campaign(work)
                rows = self.yields[variant]["measurements"]
                row = rows.pop()
                doc = summ.build(work, SCHEMATIC)
                self.assertFalse(doc["all_gates_pass"])
                self.assertIsNone(doc["gates"]["negative_control"][variant]["verdicts"][row["name"]])
                row["negative_control"]["verdict"] = "not_detected"
                rows.append(row)
                doc = summ.build(work, SCHEMATIC)
                self.assertFalse(doc["all_gates_pass"])
                self.assertFalse(doc["gates"]["negative_control"][variant]["ok"])

    def test_detection_on_only_part_of_the_draws_is_insufficient(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            row = self.yields["degraded"]["measurements"][0]
            row["negative_control"]["n"] = 4499
            doc = summ.build(work, SCHEMATIC)
            self.assertFalse(doc["all_gates_pass"])
            self.assertEqual([row["name"]], doc["gates"]["negative_control"]["degraded"]["incomplete_rows"])

    def test_passing_injections_do_not_prove_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, degraded={"status": "pass"}, degraded_neg={"status": "pass"})
            self.assertFalse(summ.build(work, SCHEMATIC)["all_gates_pass"])

    def test_same_size_wrong_grid_rejects_the_campaign(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            wrong = [p.replace("/125C", "/25C") for p in points_45()]
            campaign(work, control={"point_ids": wrong})
            doc = summ.build(work, SCHEMATIC)
            self.assertFalse(doc["all_gates_pass"])
            self.assertFalse(doc["gates"]["control_sigma_zero"]["ok"])
            gate = doc["gates"]["complete"]["control"]
            self.assertEqual(sorted(set(points_45()) - set(wrong)), gate["missing_points"])
            self.assertEqual(sorted(set(wrong) - set(points_45())), gate["unexpected_points"])

    def test_copied_mismatch_bundles_do_not_identify_the_injections(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            for v in TARGETS:
                for name in ("body.spice", "deck-provenance.json", "report.json"):
                    (work / v / name).write_bytes((work / "mismatch" / name).read_bytes())
            doc = summ.build(work, SCHEMATIC)
            self.assertFalse(doc["all_gates_pass"])
            for v in TARGETS:
                self.assertFalse(doc["gates"]["deck_provenance_tied"][v]["ok"])

    def test_mixed_dut_fails_even_when_each_variant_is_self_consistently_tied(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, control={"dut": "design/netlist/differential_receiver.spice"})
            doc = summ.build(work, SCHEMATIC, 100)
            self.assertFalse(doc["all_gates_pass"])
            g = doc["gates"]["same_dut_all_variants"]
            self.assertFalse(g["ok"])
            self.assertEqual(2, len(g["distinct_duts"]))
            for v in summ.VARIANTS:
                self.assertEqual(v != "control", doc["gates"]["deck_provenance_tied"][v]["ok"])
                self.assertTrue(doc["gates"]["complete"][v]["ok"])
            self.assertTrue(doc["gates"]["control_sigma_zero"]["ok"])

    def test_variant_without_provenance_is_not_the_same_dut(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            for name in ("body.spice", "deck-provenance.json"):
                (work / "control" / name).unlink()
            doc = summ.build(work, SCHEMATIC, 100)
            self.assertFalse(doc["gates"]["same_dut_all_variants"]["ok"])

    def test_agreeing_on_a_missing_dut_digest_does_not_identify_a_netlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            for v in summ.VARIANTS:
                path = work / v / "deck-provenance.json"
                provenance = json.loads(path.read_text())
                del provenance["dut_sha256"]
                path.write_text(json.dumps(provenance))
            doc = summ.build(work, SCHEMATIC)
            self.assertFalse(doc["all_gates_pass"])
            self.assertFalse(doc["gates"]["same_dut_all_variants"]["ok"])
            self.assertTrue(all(not g["ok"] for g in doc["gates"]["deck_provenance_tied"].values()))

    def test_control_truncated_to_one_measurement_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, control={"rows": ROWS[:1]})
            doc = summ.build(work, SCHEMATIC, 100)
            self.assertFalse(doc["all_gates_pass"])
            self.assertFalse(doc["gates"]["complete"]["control"]["ok"])
            self.assertFalse(doc["gates"]["control_sigma_zero"]["ok"])

    def test_n_and_seed_must_match_across_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, control={"n": 4})
            doc = summ.build(work, SCHEMATIC, 100)
            self.assertFalse(doc["gates"]["same_n_all_variants"]["ok"])
            self.assertFalse(doc["gates"]["complete"]["control"]["ok"])
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, degraded={"seed": 7})
            doc = summ.build(work, SCHEMATIC, 100)
            self.assertFalse(doc["all_gates_pass"])
            self.assertFalse(doc["gates"]["same_seed_all_variants"]["ok"])
            self.assertTrue(doc["gates"]["same_n_all_variants"]["ok"])
            for v in summ.VARIANTS:
                self.assertTrue(doc["gates"]["complete"][v]["ok"])

    def test_equal_seeds_must_be_recorded_integers(self):
        for seed, expected in [(None, False), (0, True)]:
            with self.subTest(seed=seed), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                campaign(work, **{v: {"seed": seed} for v in summ.VARIANTS})
                doc = summ.build(work, SCHEMATIC)
                self.assertEqual(expected, doc["gates"]["same_seed_all_variants"]["ok"])
                self.assertEqual(expected, doc["all_gates_pass"])

    def test_draw_seed_comparison_uses_point_and_index_regardless_of_report_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            degraded = report(status="fail")
            degraded["corners"].reverse()
            write_variant(work, "degraded", degraded)
            self.assertTrue(summ.build(work, SCHEMATIC)["all_gates_pass"])

            for field in ("seed", "process_seed", "mismatch_seed"):
                with self.subTest(field=field):
                    draw = degraded["corners"][-1]["monte_carlo"]
                    draw[field] += 10
                    write_variant(work, "degraded", degraded)
                    doc = summ.build(work, SCHEMATIC)
                    self.assertFalse(doc["all_gates_pass"])
                    self.assertTrue(doc["gates"]["same_seed_all_variants"]["ok"])
                    self.assertTrue(doc["variants"]["degraded"]["draw_seeds"]["complete"])
                    gate = doc["gates"]["same_draw_seeds_all_variants"]
                    self.assertFalse(gate["ok"])
                    self.assertNotEqual(gate["sha256_by_variant"]["mismatch"], gate["sha256_by_variant"]["degraded"])
                    draw[field] -= 10

    def test_agreement_cannot_make_incomplete_draw_records_pass(self):
        for defect in ("missing seed", "duplicate draw", "inconsistent index"):
            with self.subTest(defect=defect), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                for variant in summ.VARIANTS:
                    rep = report(sigma={} if variant == "control" else VTH_SIGMA,
                                 status="fail" if variant in TARGETS else "pass")
                    if defect == "missing seed":
                        del rep["corners"][0]["monte_carlo"]["seed"]
                    elif defect == "duplicate draw":
                        rep["corners"][0] = rep["corners"][1]
                    else:
                        rep["corners"][0]["monte_carlo"]["sample_index"] = 1
                    write_variant(work, variant, rep)
                doc = summ.build(work, SCHEMATIC)
                self.assertFalse(doc["all_gates_pass"])
                self.assertEqual(1, doc["variants"]["mismatch"]["draw_seeds"]["invalid_or_duplicate_draws"])
                gate = doc["gates"]["same_draw_seeds_all_variants"]
                self.assertEqual(1, len(set(gate["sha256_by_variant"].values())))
                self.assertFalse(gate["ok"])

    def test_builder_mismatch_variation_mode_is_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, degraded={"vary": "process"})
            doc = summ.build(work, SCHEMATIC)
            self.assertTrue(doc["gates"]["same_draw_seeds_all_variants"]["ok"])
            self.assertFalse(doc["gates"]["complete"]["degraded"]["variation_mode_matches"])
            self.assertFalse(doc["all_gates_pass"])

    def test_reduced_mismatch_fails_despite_positive_sigma_and_identical_seeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            rep = report(sigma={row: sigma * 0.01 for row, sigma in VTH_SIGMA.items()})
            rep["environment"]["monte_carlo"].update(mismatch_param="sw_stat_mismatch", mismatch_scale=0.01)
            for draw in rep["corners"]:
                draw["monte_carlo"]["mismatch_scale"] = 0.01
            write_variant(work, "mismatch", rep)
            doc = summ.build(work, SCHEMATIC)
            self.assertTrue(doc["gates"]["mismatch_vth_sigma_positive"]["ok"])
            self.assertTrue(doc["gates"]["same_draw_seeds_all_variants"]["ok"])
            self.assertFalse(doc["all_gates_pass"])
            self.assertFalse(doc["gates"]["complete"]["mismatch"]["mismatch_strength_matches"])
            self.assertEqual(0.01, doc["variants"]["mismatch"]["monte_carlo"]["effective_mismatch_scale"])

    def test_default_and_explicit_mismatch_strength_for_each_variant(self):
        for variant, expected in (("control", 0), ("mismatch", 1), ("degraded", 1), ("degraded_neg", 1)):
            rep = report(n=2)
            with self.subTest(variant=variant):
                self.assertEqual(expected, load(rep, variant)["monte_carlo"]["effective_mismatch_scale"])
                for scale in (expected, 1 - expected):
                    rep["environment"]["monte_carlo"].update(mismatch_param="sw_stat_mismatch", mismatch_scale=scale)
                    for draw in rep["corners"]:
                        draw["monte_carlo"]["mismatch_scale"] = scale
                    summary = load(rep, variant)
                    self.assertEqual(scale, summary["monte_carlo"]["effective_mismatch_scale"])
                    self.assertEqual(scale == expected, summ.gate_complete(summary, 2)["ok"])

    def test_malformed_or_contradictory_mismatch_override_is_incomplete(self):
        for settings, draw_scales in (
            ({"mismatch_scale": 1}, [1]),
            ({"mismatch_scale": 1, "mismatch_param": "mc_mm_switch"}, [1]),
            ({"mismatch_scale": True, "mismatch_param": "sw_stat_mismatch"}, [True]),
            ({"mismatch_param": "sw_stat_mismatch"}, []),
            ({"mismatch_scale": 1, "mismatch_param": "sw_stat_mismatch"}, []),
            ({"mismatch_scale": 1, "mismatch_param": "sw_stat_mismatch"}, [1, 0.01]),
            ({}, [0.01]),
        ):
            with self.subTest(settings=settings, draw_scales=draw_scales):
                rep = report(n=2)
                rep["environment"]["monte_carlo"].update(settings)
                if draw_scales:
                    for i, draw in enumerate(rep["corners"]):
                        draw["monte_carlo"]["mismatch_scale"] = draw_scales[i % len(draw_scales)]
                self.assertFalse(summ.gate_complete(load(rep), 2)["ok"])

    def test_batch_resume_cannot_vouch_for_checkpointed_draws(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            control = report()
            # klt echoes the current job even when the other 4,499 draws
            # came from a local run using the same request fingerprint.
            for resumed in (4499, 0):
                control["environment"]["resume"] = {"resumed_corners": resumed, "checkpoint_retained": False}
                write_variant(work, "control", control)
                doc = summ.build(work, SCHEMATIC)
                gate = doc["gates"]["fleet_provenance"]["control"]
                self.assertEqual(resumed, gate["resumed_corners"])
                self.assertEqual(["klt-sim-0"], gate["batch_job_ids"])
                self.assertEqual(resumed == 0, gate["ok"])
                self.assertEqual(resumed == 0, doc["all_gates_pass"])
                self.assertEqual(100, doc["variants"]["control"]["points"][POINT0]["hi_cm080"]["n"])

    def test_resume_requires_an_explicit_integer_draw_count(self):
        for resume in (None, {}, {"resumed_corners": False}, {"resumed_corners": "0"}, {"resumed_corners": -1}):
            with self.subTest(resume=resume):
                rep = report(n=2)
                rep["environment"]["resume"] = resume
                self.assertFalse(summ.gate_fleet_provenance(load(rep))["ok"])

    def test_every_variant_requires_batch_worker_and_job_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            control = report()
            fleet_job = control["environment"]["remote"]["fleet"][0]
            for overrides in (
                {"engine_host": "local", "backend": {"resolved": "local"}, "remote": None},
                {"engine_host": "local"},
                {"backend": {"resolved": "remote"}},
                {"remote": None},
                {"remote": {"fleet": [fleet_job, None]}},
                {"remote": {"fleet": [fleet_job, fleet_job]}},
                {"remote": {"fleet": [{**fleet_job, "provider": None}]}},
                {"remote": {"fleet": [{**fleet_job, "job_id": ""}]}},
            ):
                with self.subTest(overrides=overrides):
                    rep = {**control, "environment": {**control["environment"], **overrides}}
                    write_variant(work, "control", rep)
                    doc = summ.build(work, SCHEMATIC)
                    self.assertFalse(doc["all_gates_pass"])
                    self.assertFalse(doc["gates"]["fleet_provenance"]["control"]["ok"])
                    self.assertTrue(doc["gates"]["complete"]["control"]["ok"])
                    self.assertEqual(100, doc["variants"]["control"]["points"][POINT0]["hi_cm080"]["n"])

            # Unsharded batch reports put the job directly under remote.
            control["environment"]["remote"] = fleet_job
            write_variant(work, "control", control)
            self.assertTrue(summ.build(work, SCHEMATIC)["all_gates_pass"])

    def test_matching_client_digest_cannot_certify_a_schematic_worker_deck(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            path = work / "control/fleet/klt-sim-0/report.json"
            worker = json.loads(path.read_bytes())
            schematic_digest = hashlib.sha256(b"schematic control deck").hexdigest()
            worker["environment"]["netlist_sha256"] = schematic_digest
            path.write_text(json.dumps(worker))

            out = work / "summary.json"
            self.assertEqual(1, summ.main([str(work), "-o", str(out)]))
            doc = json.loads(out.read_bytes())
            self.assertTrue(doc["gates"]["fleet_provenance"]["control"]["ok"])
            self.assertTrue(doc["gates"]["process_sections"]["control"]["ok"])
            gate = doc["gates"]["deck_provenance_tied"]["control"]
            self.assertEqual(gate["expected_deck_sha256"], gate["client_deck_sha256"])
            self.assertEqual({"klt-sim-0": schematic_digest}, gate["worker_deck_sha256_by_job"])
            self.assertFalse(gate["ok"])
            self.assertEqual(100, doc["variants"]["control"]["points"][POINT0]["hi_cm080"]["n"])

    def test_worker_requests_must_use_the_expected_process_sections(self):
        for explicit in (False, True):
            with self.subTest(explicit=explicit), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                campaign(work)
                variant_dir = work / "control"
                rep = json.loads((variant_dir / "report.json").read_bytes())
                job = rep["environment"]["remote"]["fleet"][0]
                digest = rep["environment"]["netlist_sha256"]
                path = write_worker_evidence(variant_dir, job, rep["corners"], digest, explicit=explicit)
                self.assertTrue(summ.build(work, SCHEMATIC)["all_gates_pass"])

                req_path = path / "request.json"
                req = json.loads(req_path.read_bytes())
                if explicit:
                    for point in req["_explicit_points"]:
                        point["process_sections"] = summ.EXPECTED_SECTIONS["tt"]
                else:
                    for process in req["corners"]["process"]:
                        process["sections"] = summ.EXPECTED_SECTIONS["tt"]
                req_path.write_text(json.dumps(req))

                doc = summ.build(work, SCHEMATIC)
                self.assertTrue(doc["gates"]["same_draw_seeds_all_variants"]["ok"])
                self.assertTrue(doc["gates"]["deck_provenance_tied"]["control"]["ok"])
                self.assertTrue(doc["gates"]["complete"]["control"]["ok"])
                self.assertFalse(doc["all_gates_pass"])
                gate = doc["gates"]["process_sections"]["control"]
                self.assertEqual(["klt-sim-0"], gate["unverified_job_ids"])
                self.assertFalse(gate["ok"])

                req_path.unlink()
                doc = summ.build(work, SCHEMATIC)
                self.assertFalse(doc["all_gates_pass"])
                self.assertFalse(doc["gates"]["process_sections"]["control"]["ok"])
                self.assertEqual(100, doc["variants"]["control"]["points"][POINT0]["hi_cm080"]["n"])

    def test_worker_measurement_cards_must_probe_the_expected_receiver(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            for row, correct, wrong in (
                ("vth_cm165_mv", "v(rxd2)", "v(rxd1)"),
                ("hi_cm250", "v(n3)", "v(n1)"),
                ("lo_cm165", "v(n2)", "v(n1)"),
            ):
                with self.subTest(row=row):
                    req_path = work / "control/fleet/klt-sim-0/request.json"
                    original = req_path.read_bytes()
                    req = json.loads(original)
                    measurement = next(m for m in req["measurements"] if m["name"] == row)
                    self.assertIn(correct, measurement["spice"])
                    measurement["spice"] = measurement["spice"].replace(correct, wrong)
                    req_path.write_text(json.dumps(req))

                    doc = summ.build(work, SCHEMATIC)
                    self.assertFalse(doc["all_gates_pass"])
                    self.assertFalse(doc["gates"]["measurement_definitions"]["control"]["ok"])
                    self.assertTrue(doc["gates"]["process_sections"]["control"]["ok"])
                    self.assertTrue(doc["gates"]["complete"]["control"]["ok"])
                    req_path.write_bytes(original)

    def test_one_shard_with_a_different_model_library_fails_the_campaign(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            variant_dir = work / "control"
            report_path = variant_dir / "report.json"
            rep = json.loads(report_path.read_bytes())
            fleet = rep["environment"]["remote"]["fleet"]
            fleet.append({**fleet[0], "job_id": "klt-sim-1"})
            rep["environment"]["models_lib_sha256"] = MODEL_SHA256  # the client's own file
            report_path.write_text(json.dumps(rep))
            digest = rep["environment"]["netlist_sha256"]
            first = write_worker_evidence(variant_dir, fleet[0], rep["corners"][:-900], digest, explicit=True)
            second = write_worker_evidence(variant_dir, fleet[1], rep["corners"][-900:], digest, explicit=True)
            self.assertTrue(summ.build(work, SCHEMATIC)["all_gates_pass"])

            worker_path = second / "report.json"
            worker = json.loads(worker_path.read_bytes())
            wrong_model = hashlib.sha256(b"altered FF model card").hexdigest()
            worker["environment"]["models_lib_sha256"] = wrong_model
            worker_path.write_text(json.dumps(worker))

            doc = summ.build(work, SCHEMATIC)
            self.assertFalse(doc["all_gates_pass"])
            self.assertTrue(doc["gates"]["fleet_provenance"]["control"]["ok"])
            self.assertTrue(doc["gates"]["process_sections"]["control"]["ok"])
            gate = doc["gates"]["model_library"]["control"]
            self.assertFalse(gate["ok"])
            self.assertEqual(MODEL_SHA256, gate["expected_models_lib_sha256"])
            self.assertEqual({"klt-sim-0": STAGED_SHA256, "klt-sim-1": wrong_model},
                             gate["worker_models_lib_sha256_by_job"])

    def test_model_files_loaded_by_the_library_are_bound_to_worker_evidence(self):
        changed = hashlib.sha256(b"scaled mismatch coefficients").hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            path = work / "control" / "report.json"
            clean = path.read_bytes()
            for defect in ("changed cards", "no worker digests", "not staged", "image models"):
                with self.subTest(defect=defect):
                    rep = json.loads(clean)
                    job = rep["environment"]["remote"]["fleet"][0]
                    if defect == "changed cards":
                        # The top library is byte-identical; only the file it loads differs.
                        job["worker_environment"] = worker_environment({**SHIPPED, "sm141064.spice": changed})
                    elif defect == "no worker digests":
                        del job["worker_environment"]
                    elif defect == "not staged":
                        del rep["environment"]["staged_model_inputs"]
                    else:
                        job["worker_environment"]["pdk"]["models_staged"] = False
                    path.write_text(json.dumps(rep))
                    doc = summ.build(work, SCHEMATIC)
                    self.assertFalse(doc["all_gates_pass"])
                    self.assertEqual(["klt-sim-0"], doc["gates"]["model_library"]["control"]["unverified_job_ids"])
                    self.assertTrue(doc["gates"]["complete"]["control"]["ok"])

    def test_superseded_extraction_at_the_selected_path_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            old = hashlib.sha256(b"earlier extraction").hexdigest()
            for v in summ.VARIANTS:
                path = work / v / "deck-provenance.json"
                provenance = json.loads(path.read_bytes())
                provenance["dut_sha256"] = old
                path.write_text(json.dumps(provenance))
            doc = summ.build(work, SCHEMATIC)
            self.assertFalse(doc["all_gates_pass"])
            self.assertTrue(doc["gates"]["same_dut_all_variants"]["ok"])
            self.assertTrue(all(not g["ok"] for g in doc["gates"]["deck_provenance_tied"].values()))

    def test_worker_requests_must_run_the_testbench_analysis(self):
        for explicit in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                campaign(work)
                variant_dir = work / "control"
                rep = json.loads((variant_dir / "report.json").read_bytes())
                path = write_worker_evidence(
                    variant_dir, rep["environment"]["remote"]["fleet"][0], rep["corners"],
                    rep["environment"]["netlist_sha256"], explicit=explicit,
                ) / "request.json"
                clean = path.read_bytes()
                self.assertTrue(summ.build(work, SCHEMATIC)["all_gates_pass"])

                def sweep(req):
                    req["analysis"]["args"] += " vsup 3.3 3.3 0.1"

                def stimulus(req):
                    req["stimulus"] = {}

                def override(req):
                    if explicit:
                        req["_explicit_points"][0]["analysis_args"] = "vsw -0.5 0.5 0.001 vsup 3.3 3.3 0.1"
                    else:
                        req["corners"]["params"] = [{"vdd_val": 3.3}]

                def supply(req):
                    if explicit:
                        req["_explicit_points"][0]["supply_v"] = {"vsup": 3.0}
                    else:
                        req["corners"]["supply_v"] = {"vsup": [3.3]}

                for change in (sweep, stimulus, override, supply):
                    with self.subTest(explicit=explicit, change=change.__name__):
                        req = json.loads(clean)
                        change(req)
                        path.write_text(json.dumps(req))
                        doc = summ.build(work, SCHEMATIC)
                        self.assertFalse(doc["all_gates_pass"])
                        self.assertFalse(doc["gates"]["analysis"]["control"]["ok"])

    def test_truncated_input_replaces_a_stale_passing_summary(self):
        for name in ("report.json", "deck-provenance.json"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                campaign(work)
                out = work / "summary.json"
                self.assertEqual(0, summ.main([str(work), "-o", str(out)]))
                path = work / "control" / name
                path.write_bytes(path.read_bytes()[:80])
                self.assertEqual(1, summ.main([str(work), "-o", str(out)]))
                doc = json.loads(out.read_bytes())
                self.assertFalse(doc["all_gates_pass"])
                self.assertEqual(["control"], list(doc["gates"]["reports_readable"]["unreadable"]))
                self.assertTrue(doc["gates"]["complete"]["mismatch"]["ok"])
                self.assertEqual([], list(work.glob(".summary.json.*")))

    def test_unavailable_expected_inputs_keep_statistics_and_leave_gates_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            write_variant(work, "control", report(n=2, point_ids=[POINT0]))
            with mock.patch.object(summ, "expected_inputs", return_value={"error": "no PDK"}):
                doc = summ.build(work, SCHEMATIC, 2)
            for gate in ("deck_provenance_tied", "model_library", "seed_schedule"):
                self.assertFalse(doc["gates"][gate]["control"]["ok"], gate)
                self.assertEqual("no PDK", doc["gates"][gate]["control"]["expected_inputs_error"])
            self.assertFalse(doc["all_gates_pass"])
            self.assertEqual(2, doc["variants"]["control"]["points"][POINT0]["hi_cm080"]["n"])

    def test_sidecar_and_worker_agreeing_on_another_deck_is_not_enough(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)

            def other_deck(expected_n):
                inputs = expected_inputs(expected_n)
                inputs["deck_sha256"]["mismatch"] = hashlib.sha256(b"deck from the reviewed bench").hexdigest()
                return inputs

            with mock.patch.object(summ, "expected_inputs", side_effect=other_deck):
                doc = summ.build(work, SCHEMATIC)
            self.assertFalse(doc["gates"]["deck_provenance_tied"]["mismatch"]["ok"])
            self.assertTrue(doc["gates"]["deck_provenance_tied"]["control"]["ok"])
            self.assertFalse(doc["all_gates_pass"])

    def test_seeds_replayed_in_every_variant_fail_the_schedule(self):
        def cycled(**kw):
            rep = report(**kw)
            for corner in rep["corners"]:
                sample = corner["monte_carlo"]
                first = rep["corners"][sample["process_seed"] * 100 - 100 + sample["sample_index"] % 2]
                sample["seed"] = first["monte_carlo"]["seed"]
                sample["mismatch_seed"] = first["monte_carlo"]["mismatch_seed"]
            return rep

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for v in summ.VARIANTS:
                write_variant(work, v, cycled(sigma={} if v == "control" else VTH_SIGMA,
                                              status="fail" if v in TARGETS else "pass"))
            doc = summ.build(work, SCHEMATIC)
            self.assertTrue(doc["gates"]["same_draw_seeds_all_variants"]["ok"])
            for v in summ.VARIANTS:
                self.assertFalse(doc["gates"]["seed_schedule"][v]["ok"], v)
            self.assertFalse(doc["all_gates_pass"])

    def test_schematic_comparison_failures_are_recorded_and_fail_the_campaign(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            schematic, out = work / "yield.json", work / "summary.json"
            argv = [str(work), "--schematic-yield", str(schematic), "-o", str(out)]
            complete = schematic_report()
            schematic.write_text(complete)
            self.assertEqual(0, summ.main(argv))
            for text in ('{"measurements": []}', complete[:80], None):
                with self.subTest(text=text):
                    if text is None:
                        schematic.unlink()
                    else:
                        schematic.write_text(text)
                    self.assertEqual(1, summ.main(argv))
                    doc = json.loads(out.read_bytes())
                    self.assertFalse(doc["gates"]["schematic_comparison"]["ok"])
                    self.assertFalse(doc["all_gates_pass"])
                    self.assertTrue(doc["gates"]["complete"]["mismatch"]["ok"])

    def test_zeroed_rollup_cannot_hide_spread_in_verified_control_draws(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            row = "hi_cm080"
            campaign(work, control={"sigma": {row: 0.004}})
            path = work / "control" / "report.json"
            control = json.loads(path.read_bytes())
            rollup = next(m["monte_carlo"] for m in control["measurements"] if m["name"] == row)
            rollup.update(mean=0.99, stddev=0.0)
            for point in rollup["by_corner"]:
                point.update(mean=0.99, stddev=0.0)
            path.write_text(json.dumps(control))

            out = work / "summary.json"
            self.assertEqual(1, summ.main([str(work), "-o", str(out)]))
            doc = json.loads(out.read_bytes())
            self.assertTrue(doc["gates"]["fleet_provenance"]["control"]["worker_draws_cover_report"])
            self.assertEqual([row], doc["gates"]["control_sigma_zero"]["violations"][POINT0])
            stats = doc["variants"]["control"]
            self.assertAlmostEqual(0.004, stats["points"][POINT0][row]["stddev"])
            self.assertAlmostEqual(0.975, stats["pooled"][row]["mean"])

    def test_all_shards_must_account_for_the_collected_draws(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            variant_dir = work / "control"
            report_path = variant_dir / "report.json"
            rep = json.loads(report_path.read_bytes())
            fleet = rep["environment"]["remote"]["fleet"]
            fleet.append({**fleet[0], "job_id": "klt-sim-1"})
            report_path.write_text(json.dumps(rep))
            digest = rep["environment"]["netlist_sha256"]
            write_worker_evidence(variant_dir, fleet[0], rep["corners"][:2000], digest, explicit=True)
            second_draws = rep["corners"][2000:]
            second = write_worker_evidence(variant_dir, fleet[1], second_draws, digest, explicit=True)
            self.assertTrue(summ.build(work, SCHEMATIC)["all_gates_pass"])
            wrong_draw = {**second_draws[0], "measurements": {"vth_cm080_mv": {"value": -0.03}}}
            for defect, worker_draws in (
                ("invalid report", None),
                ("empty shard", []),
                ("duplicate and omitted draw", second_draws[1:] + rep["corners"][:1]),
                ("replaced measurement", [wrong_draw] + second_draws[1:]),
            ):
                with self.subTest(defect=defect):
                    raw = b"{bad JSON" if worker_draws is None else json.dumps({
                        "environment": {"netlist_sha256": digest}, "corners": worker_draws,
                    }).encode()
                    (second / "report.json").write_bytes(raw)
                    doc = summ.build(work, SCHEMATIC)
                    self.assertFalse(doc["all_gates_pass"])
                    self.assertFalse(doc["gates"]["fleet_provenance"]["control"]["ok"])
                    self.assertFalse(doc["gates"]["deck_provenance_tied"]["control"]["ok"])
                    self.assertEqual(100, doc["variants"]["control"]["points"][POINT0]["hi_cm080"]["n"])

    def test_schematic_dut_is_not_tied_as_extracted(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            write_variant(work, "control", report())
            prov = work / "control" / "deck-provenance.json"
            record = json.loads(prov.read_text())
            record["dut_provenance_class"] = "schematic"
            prov.write_text(json.dumps(record))
            doc = summ.build(work, SCHEMATIC, 100)
            self.assertFalse(doc["all_gates_pass"])
            self.assertFalse(doc["gates"]["deck_provenance_tied"]["control"]["ok"])

    def test_absent_variants_are_not_evaluated_and_fail_the_overall_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            write_variant(work, "control", report())
            doc = summ.build(work, SCHEMATIC, 100)
            self.assertFalse(doc["all_gates_pass"])
            self.assertNotIn("mismatch_vth_sigma_positive", doc["gates"])
            self.assertNotIn("pooled_vs_schematic", doc)
            self.assertTrue(doc["gates"]["control_sigma_zero"]["ok"])
            self.assertTrue(doc["gates"]["complete"]["control"]["ok"])

    def test_expected_n_defaults_to_the_campaign(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            self.assertTrue(summ.build(work, SCHEMATIC)["all_gates_pass"])
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, **{v: {"n": 4} for v in summ.VARIANTS})
            self.assertFalse(summ.build(work, SCHEMATIC)["all_gates_pass"])
            for report in self.yields.values():
                for row in report["measurements"]:
                    row["n"] = row["negative_control"]["n"] = 180
            out = work / "summary.json"
            self.assertEqual(1, summ.main([str(work), "--expected-n", "4", "-o", str(out)]))
            doc = json.loads(out.read_text())
            self.assertFalse(doc["all_gates_pass"])
            self.assertTrue(all(g["ok"] for g in doc["gates"]["complete"].values()))
            self.assertTrue(all(g["ok"] for g in doc["gates"]["negative_control"].values()))

    def test_all_errored_mismatch_still_writes_comparison_and_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            rep = report(n=2, status="error")
            write_variant(work, "mismatch", rep)
            out = work / "summary.json"
            self.assertEqual(1, summ.main([str(work), "-o", str(out)]))
            doc = json.loads(out.read_text())
            self.assertFalse(doc["gates"]["complete"]["mismatch"]["ok"])
            self.assertFalse(doc["gates"]["mismatch_vth_sigma_positive"]["ok"])
            comparison = doc["pooled_vs_schematic"]["mismatch"][ROWS[0]]
            self.assertIsNone(comparison["mean_shift"])
            self.assertIsNone(comparison["sigma_ratio"])

    def test_main_exit_status_follows_the_gates(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, control={"sigma": {"hi_cm080": 1e-7}})
            out = work / "summary.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(1, summ.main([str(work), "-o", str(out)]))
            written = json.loads(out.read_text())
            self.assertEqual(points_45(), list(written["gates"]["control_sigma_zero"]["violations"]))
            self.assertEqual(["hi_cm080"], written["gates"]["control_sigma_zero"]["violations"][POINT0])
            self.assertEqual(64, len(written["variants"]["control"]["report_sha256"]))
            self.assertEqual(100, written["expected_n"])
            write_variant(work, "control", report())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(0, summ.main([str(work)]))


if __name__ == "__main__":
    unittest.main()
