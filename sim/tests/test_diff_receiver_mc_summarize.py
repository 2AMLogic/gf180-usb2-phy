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
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "sim" / "diff-receiver-mc" / "summarize.py"

_spec = importlib.util.spec_from_file_location("diff_receiver_mc_summarize", SCRIPT)
summ = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(summ)

ROWS = ("vth_cm080_mv", "vth_cm165_mv", "vth_cm250_mv", "hi_cm080", "lo_cm080", "hi_cm165", "lo_cm165", "hi_cm250", "lo_cm250")
NON_VTH = ROWS[3:]
VTH_SIGMA = {"vth_cm080_mv": 0.006, "vth_cm165_mv": 0.007, "vth_cm250_mv": 0.011}
DUT = "layout/analog/extracted/differential_receiver_parasitic_reordered.spice"
POINT0, POINT44 = "tt/2.970V/-40C", "fs/3.630V/125C"


def points_45():
    return [f"{p}/{v}V/{t}C" for p in ("tt", "ss", "ff", "sf", "fs")
            for v in ("2.970", "3.300", "3.630") for t in (-40, 27, 125)]


def report(n=100, sigma=None, point_ids=None, limits=None, status="pass", rows=ROWS, seed=20261017):
    """A `klt sim --format json` MC report with ``sigma[name]`` (sample sigma) at every point."""
    sigma = sigma or {}
    point_ids = point_ids if point_ids is not None else points_45()
    limits = limits if limits is not None else {r: summ.ratified_limits(r) for r in rows}
    measurements = [{"name": r, "unit": None, "limits": limits[r], "status": "pass", "monte_carlo": {
        "n": n * len(point_ids), "errored": 0, "inconclusive": 0, "mean": -0.02, "stddev": sigma.get(r, 0.0),
        "min": -0.03, "max": -0.01,
        "by_corner": [{"corner_id": pid, "n": n, "errored": 0, "inconclusive": 0, "mean": -0.02,
                       "stddev": sigma.get(r, 0.0), "min": -0.03, "max": -0.01} for pid in point_ids]}}
        for r in rows]
    corners = [{"corner_id": f"{pid}/mc{k}", "status": "pass", "runtime_s": 0.2} for pid in point_ids for k in range(n)]
    return {
        "netlist": {"path": None, "scope": "external"},
        "status": status,
        "corner_count": len(corners), "passed": len(corners) if status == "pass" else 0,
        "failed": 0 if status == "pass" else len(corners), "errored": 0, "inconclusive": 0,
        "provenance": {"klt_version": "0.0"},
        "environment": {"engine_version": "47", "netlist_sha256": None,
                        "monte_carlo": {"n": n, "seed": seed, "vary": "mismatch"},
                        "remote": {"fleet": [{"job_id": "klt-sim-0", "state": "done", "instance_type": "m6i.4xlarge",
                                              "elapsed_seconds": 12}, None]}},
        "measurements": measurements,
        "corners": corners,
    }


def write_variant(work: Path, variant: str, rep: dict, staged="match", dut=DUT) -> None:
    """Write ``<variant>/report.json``; with ``staged`` not None also a deck and its provenance.

    ``staged`` is the deck digest the report says the fleet staged: the deck's
    own (``"match"``) or something else.
    """
    d = work / variant
    d.mkdir(parents=True)
    if staged is not None:
        (d / "body.spice").write_text(f"deck {variant}\n")
        digest = hashlib.sha256((d / "body.spice").read_bytes()).hexdigest()
        (d / "deck-provenance.json").write_text(json.dumps({
            "variant": variant, "dut": dut, "dut_sha256": f"sha-of-{dut}", "dut_provenance_class": "extracted",
            "body_spice_sha256": digest,
        }))
        rep["environment"]["netlist_sha256"] = digest if staged == "match" else staged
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
        write_variant(work, v, report(**kw), **deck_kw)


class LoadVariantTest(unittest.TestCase):
    def test_per_point_stats_come_from_by_corner_and_pooled_from_rollup(self):
        v = load(report(n=4, sigma=VTH_SIGMA), staged=None)
        self.assertEqual(points_45(), list(v["points"]))
        self.assertEqual(ROWS, tuple(v["pooled"]))
        self.assertEqual(0.006, v["points"][POINT0]["vth_cm080_mv"]["stddev"])
        self.assertEqual(0.0, v["points"][POINT0]["hi_cm080"]["stddev"])
        self.assertEqual(4, v["points"][POINT0]["vth_cm080_mv"]["n"])
        self.assertEqual(180, v["pooled"]["vth_cm080_mv"]["n"])
        self.assertEqual(0.006, v["pooled"]["vth_cm080_mv"]["stddev"])
        self.assertEqual({"min": 0.2, "max": 0.2}, v["unit_runtime_s"])
        self.assertEqual([("klt-sim-0", "done", 12)], [(j["job_id"], j["state"], j["elapsed_seconds"]) for j in v["jobs"]])
        self.assertEqual(180, v["units"]["passed"])
        self.assertFalse(v["deck_provenance_tied"])
        self.assertEqual({"n": 4, "seed": 20261017, "vary": "mismatch"}, v["monte_carlo"])

    def test_absent_variant_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual({}, summ.load_variant(Path(tmp), "control"))
            # a running `klt sim` client that redirects here has written nothing yet
            (Path(tmp) / "control").mkdir()
            (Path(tmp) / "control" / "report.json").write_text("")
            self.assertEqual({}, summ.load_variant(Path(tmp), "control"))

    def test_provenance_tied_when_fleet_staged_the_recorded_deck(self):
        v = load(report())
        self.assertTrue(v["deck_provenance_tied"])
        self.assertEqual(hashlib.sha256(b"deck mismatch\n").hexdigest(), v["staged_deck_sha256"])
        self.assertEqual(DUT, v["deck_provenance"]["dut"])

    def test_staged_deck_digest_must_match_provenance(self):
        with self.assertRaises(SystemExit):
            load(report(), staged="not-the-deck")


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

    def test_errored_unit_fails_and_names_the_point(self):
        rep = report()
        rep["errored"] = 3
        rep["measurements"][0]["monte_carlo"]["by_corner"][44]["errored"] = 1
        g = summ.gate_complete(load(rep), 100)
        self.assertFalse(g["ok"])
        self.assertEqual([POINT44], g["points_incomplete_or_errored"])

    def test_widened_limit_fails(self):
        limits = {r: summ.ratified_limits(r) for r in ROWS}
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
        self.assertEqual({"min": -0.2, "max": 0.2}, summ.ratified_limits("vth_cm080_mv"))
        self.assertEqual({"min": 0.9, "max": 1.05}, summ.ratified_limits("hi_cm080"))
        self.assertEqual({"min": -0.05, "max": 0.1}, summ.ratified_limits("lo_cm250"))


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
        self.assertEqual(1e-13, g["max_sigma_over_points"]["lo_cm250"])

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
    def schematic(self, tmp: Path) -> Path:
        path = tmp / "yield.json"
        path.write_text(json.dumps({"measurements": [
            {"name": r, "n": 4500, "distribution": {"mean": -0.02, "stddev": 0.005}} for r in ROWS]}))
        return path

    def test_full_campaign_passes_every_gate_and_compares_pooled(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            doc = summ.build(work, self.schematic(work), 100)
            self.assertTrue(doc["all_gates_pass"], json.dumps(doc["gates"])[:1200])
            for k in summ.PER_VARIANT_GATES:
                for v in summ.VARIANTS:
                    self.assertTrue(doc["gates"][k][v]["ok"], (k, v))
            for k in summ.CAMPAIGN_GATES:
                self.assertTrue(doc["gates"][k]["ok"], k)
            self.assertEqual(DUT, doc["dut_by_variant"]["mismatch"]["dut"])
            self.assertEqual(20261017, doc["gates"]["same_seed_all_variants"]["by_variant"]["control"])
            self.assertEqual(100, doc["gates"]["same_n_all_variants"]["by_variant"]["degraded"])
            for v in summ.VARIANTS:
                self.assertEqual(45, len(doc["variants"][v]["points"]))
            c = doc["pooled_vs_schematic"]["mismatch"]["vth_cm080_mv"]
            self.assertEqual(0.0, c["mean_shift"])
            self.assertEqual(1.2, c["sigma_ratio"])
            self.assertEqual((4500, 4500), (c["schematic_n"], c["extracted_n"]))
            self.assertEqual(hashlib.sha256((work / "yield.json").read_bytes()).hexdigest(),
                             doc["pooled_vs_schematic"]["schematic_report_sha256"])

    def test_one_bad_variant_fails_the_whole(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            write_variant(work, "mismatch", report(sigma=VTH_SIGMA))
            write_variant(work, "control", report(sigma={"hi_cm080": 1e-7}))
            doc = summ.build(work, None, 100)
            self.assertFalse(doc["all_gates_pass"])
            self.assertTrue(doc["gates"]["complete"]["control"]["ok"])
            self.assertFalse(doc["gates"]["control_sigma_zero"]["ok"])

    def test_mixed_dut_fails_even_when_each_variant_is_self_consistently_tied(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, control={"dut": "design/netlist/differential_receiver.spice"})
            doc = summ.build(work, None, 100)
            self.assertFalse(doc["all_gates_pass"])
            g = doc["gates"]["same_dut_all_variants"]
            self.assertFalse(g["ok"])
            self.assertEqual(2, len(g["distinct_duts"]))
            for v in summ.VARIANTS:
                self.assertTrue(doc["gates"]["deck_provenance_tied"][v]["ok"])
                self.assertTrue(doc["gates"]["complete"][v]["ok"])
            self.assertTrue(doc["gates"]["control_sigma_zero"]["ok"])

    def test_variant_without_provenance_is_not_the_same_dut(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            for name in ("body.spice", "deck-provenance.json"):
                (work / "control" / name).unlink()
            doc = summ.build(work, None, 100)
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
            doc = summ.build(work, None)
            self.assertFalse(doc["all_gates_pass"])
            self.assertFalse(doc["gates"]["same_dut_all_variants"]["ok"])
            self.assertTrue(all(not g["ok"] for g in doc["gates"]["deck_provenance_tied"].values()))

    def test_control_truncated_to_one_measurement_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, control={"rows": ROWS[:1]})
            doc = summ.build(work, None, 100)
            self.assertFalse(doc["all_gates_pass"])
            self.assertFalse(doc["gates"]["complete"]["control"]["ok"])
            self.assertFalse(doc["gates"]["control_sigma_zero"]["ok"])

    def test_n_and_seed_must_match_across_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, control={"n": 4})
            doc = summ.build(work, None, 100)
            self.assertFalse(doc["gates"]["same_n_all_variants"]["ok"])
            self.assertFalse(doc["gates"]["complete"]["control"]["ok"])
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, degraded={"seed": 7})
            doc = summ.build(work, None, 100)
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
                doc = summ.build(work, None)
                self.assertEqual(expected, doc["gates"]["same_seed_all_variants"]["ok"])
                self.assertEqual(expected, doc["all_gates_pass"])

    def test_schematic_dut_is_not_tied_as_extracted(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            write_variant(work, "control", report())
            prov = work / "control" / "deck-provenance.json"
            record = json.loads(prov.read_text())
            record["dut_provenance_class"] = "schematic"
            prov.write_text(json.dumps(record))
            doc = summ.build(work, None, 100)
            self.assertFalse(doc["all_gates_pass"])
            self.assertFalse(doc["gates"]["deck_provenance_tied"]["control"]["ok"])

    def test_absent_variants_are_not_evaluated_and_fail_the_overall_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            write_variant(work, "control", report())
            doc = summ.build(work, None, 100)
            self.assertFalse(doc["all_gates_pass"])
            self.assertNotIn("mismatch_vth_sigma_positive", doc["gates"])
            self.assertNotIn("pooled_vs_schematic", doc)
            self.assertTrue(doc["gates"]["control_sigma_zero"]["ok"])
            self.assertTrue(doc["gates"]["complete"]["control"]["ok"])

    def test_expected_n_defaults_to_the_campaign(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work)
            self.assertTrue(summ.build(work, None)["all_gates_pass"])
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            campaign(work, **{v: {"n": 4} for v in summ.VARIANTS})
            self.assertFalse(summ.build(work, None)["all_gates_pass"])
            self.assertTrue(summ.build(work, None, 4)["all_gates_pass"])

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
            clean = report()
            clean["environment"]["netlist_sha256"] = written["variants"]["control"]["staged_deck_sha256"]
            (work / "control" / "report.json").write_text(json.dumps(clean))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(0, summ.main([str(work)]))


if __name__ == "__main__":
    unittest.main()
