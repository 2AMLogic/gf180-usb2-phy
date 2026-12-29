#!/usr/bin/env python3
"""Self-test for `scripts/rx_phase_budget.py` (DR-0003 gate 1 budget, #572).

The budget decides whether a sampling rate closes gate 1, so a script that
quietly fell back to zero skew, subtracted a USB allowance twice, or
disagreed with the committed matrix without saying so would be worse than
the hand analysis it replaces. Each acceptance criterion of the checked
budget gets an executable check here:

  * `--zero-skew` reproduces DR-0003's 19.83 ns and 26.78 ns figures
    and its whole hand table, and is never a fallback;
  * a missing, malformed, failing or stale (hash-mismatched) skew record
    makes the script fail;
  * the skew is read from the record (recomputed independently here) and
    no skew number is typed into the script;
  * a known 5 ns skew moves the margin by exactly the expected amount;
  * every term has a source; no USB allowance is subtracted twice;
  * the candidate set covers the 4x/48 MHz reference, another 48 MHz scheme
    and a higher rate, each with its clock cost;
  * the one-sample-per-bit model agrees with all 864 committed matrix cases
    and the matrix is not used for any oversampled candidate;
  * the metastability part is listed open with the missing data named.

Runs both ways: under the scripts/ directory sweep
(`python3 -m unittest discover -s scripts -t scripts -p 'test_*.py'`, the
`npm run lint` step) and directly (`python3 scripts/test_rx_phase_budget.py`).
Exit codes: 0 all tests pass, non-zero at least one did not.
"""

from __future__ import annotations

import contextlib
import io
import json
import random
import re
import shutil
import sys
import tempfile
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import rx_phase_budget as rpb  # noqa: E402

PLACES = 9


def rounded(x: float, places: int = 2) -> float:
    return round(x + 0.0, places)


class SkewRecordInputTests(unittest.TestCase):
    """The record is an input, never assumed: fail closed on every defect."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for rel in (rpb.DEFAULT_SKEW_RECORD, rpb.DEFAULT_RECEIVER_SKEW_RECORD, rpb.DEFAULT_MATRIX):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, self.root / rel)
        for rel in ("layout/analog/extracted/shared_pad_dut_extracted.spice",
                    "sim/shared-pad-bus/testbench/shared_pad_tb.spice",
                    "layout/analog/extracted/receivers_dut_extracted.spice",
                    "sim/receiver-skew/testbench/receiver_skew_tb.spice",
                    "signoff/evidence/inventory-testbenches.json"):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, self.root / rel)

    def tearDown(self):
        self._tmp.cleanup()

    def load(self):
        return rpb.load_skew(Path(rpb.DEFAULT_SKEW_RECORD), self.root)

    def edit_record(self, old: str, new: str, count: int = 1):
        p = self.root / rpb.DEFAULT_SKEW_RECORD
        s = p.read_text(encoding="utf-8")
        self.assertIn(old, s)
        p.write_text(s.replace(old, new, count), encoding="utf-8")

    def test_committed_record_loads(self):
        skew = self.load()
        self.assertEqual(skew.record_id, "20261229-180628-39ca034")
        self.assertEqual(skew.netlist_kind, "extracted")
        self.assertEqual(skew.n_corners, 45)
        self.assertEqual(skew.rxd_asymmetry_corner, "ss_-40c_2.97v")
        self.assertEqual(rounded(skew.rxd_asymmetry_max, 3), 6.41)
        self.assertEqual(tuple(round(ns, 2) for ns in skew.se0_from_j), (7.95, 16.92))
        self.assertEqual(tuple(round(ns, 2) for ns in skew.se0_from_k), (7.38, 14.69))
        c = skew.conditions
        self.assertEqual(c["host_edge_ramp_ns"], 10.0)
        self.assertEqual(c["host_level_v"], 3.3)
        self.assertEqual(c["host_series_ohm"], 36.0)
        self.assertIn("0.5*vdd_val", c["pad_and_output_crossing"])
        self.assertTrue(any("10 ns" in r for r in skew.provisional_reasons))

    def test_rise_lagging_fall_costs_the_same_margin(self):
        """The shorter cell loses the difference, whichever polarity it is."""
        committed = self.load()
        # Mirror the polarities: exchange the RXD fall and rise columns.
        for fall, rise in (("t_host_k_a_dp_rxd_ns", "t_host_j_c_dp_rxd_ns"),
                           ("t_host_k_b_dp_rxd_ns", "t_host_j_b_dp_rxd_ns")):
            self.edit_record(fall, "t_swap")
            self.edit_record(rise, fall)
            self.edit_record("t_swap", rise)
        mirrored = self.load()
        self.assertEqual(mirrored.rxd_asymmetry_max, committed.rxd_asymmetry_max)
        self.assertEqual(mirrored.rxd_asymmetry_corner, committed.rxd_asymmetry_corner)

    def test_distinct_pad_crossings_leave_line_state_unmeasured(self):
        # Two J-to-K timelines in ns. The per-pad cards report the same
        # delays in both, even though one timeline has SE1 and the other SE0.
        record = self.root / rpb.DEFAULT_SKEW_RECORD
        lines = record.read_text().splitlines()
        header = next(i for i, line in enumerate(lines) if "| corner-id |" in line)
        columns = [name.strip() for name in lines[header].split("|")]
        for dm_rise, rxdm_rise, signed_overlap in ((204, 208, 2), (208, 212, -2)):
            with self.subTest(dm_rise=dm_rise):
                dp_fall, rxdp_fall, rxd_fall = 206, 210, 209
                self.assertEqual(rxdp_fall - rxdm_rise, signed_overlap)
                settle_after_rxd = max(rxdp_fall, rxdm_rise) - rxd_fall
                self.assertEqual(settle_after_rxd, 1 if signed_overlap > 0 else 3)
                delays = {
                    "t_host_k_a_dp_rxdp_ns": rxdp_fall - dp_fall,
                    "t_host_k_a_dm_rxdm_ns": rxdm_rise - dm_rise,
                    "t_host_k_a_dp_rxd_ns": rxd_fall - dp_fall,
                }
                # Give every corner these card results so no unrelated corner
                # can set the reported maximum in the replay.
                for index in range(header + 2, len(lines)):
                    if not lines[index].strip().startswith("|"):
                        break
                    cells = lines[index].split("|")
                    for name, value in delays.items():
                        cells[columns.index(name)] = f" {value} "
                    lines[index] = "|".join(cells)
                record.write_text("\n".join(lines) + "\n")
                report = rpb.build_report(
                    self.load(), rpb.terms(), None, None, "",
                    rpb.load_receiver_sweep(Path(rpb.DEFAULT_RECEIVER_SKEW_RECORD)))
                for metric in ("false_se1_jk", "false_se1_kj", "false_se0",
                               "se_settle_after_rxd_jk", "se_settle_after_rxd_kj"):
                    self.assertIsNone(report["skew"][metric + "_max_ns"], metric)
                    self.assertIsNone(report["skew"][metric + "_corner"], metric)
                for budget in report["budgets"]:
                    self.assertIsNone(budget["max_se1_samples"], budget["candidate"])

    def test_missing_record_fails_and_says_so(self):
        with self.assertRaises(rpb.BudgetInputError) as cm:
            rpb.load_skew(Path("sim/nowhere/record.md"), self.root)
        self.assertIn("never falls back", str(cm.exception))
        self.assertIn("--zero-skew", str(cm.exception))

    def test_cli_without_a_record_fails(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = rpb.main(["--root", str(self.root), "--skew-record", "nope.md"])
        self.assertEqual(rc, 1)
        self.assertIn("nope.md", err.getvalue())

    def test_record_missing_a_required_column_fails(self):
        self.edit_record("t_host_se0_c_dp_rxdp_ns", "t_renamed")
        with self.assertRaises(rpb.BudgetInputError) as cm:
            self.load()
        self.assertIn("t_host_se0_c_dp_rxdp_ns", str(cm.exception))

    def test_record_with_a_failing_corner_fails(self):
        self.edit_record("| PASS |", "| FAIL |")
        with self.assertRaises(rpb.BudgetInputError) as cm:
            self.load()
        self.assertIn("not PASS", str(cm.exception))

    def test_record_with_a_non_numeric_cell_fails(self):
        self.edit_record("| 7.3856 |", "| n/a |")
        with self.assertRaises(rpb.BudgetInputError) as cm:
            self.load()
        self.assertIn("non-numeric", str(cm.exception))

    def test_record_without_provenance_fails(self):
        self.edit_record("- **Netlist provenance**:", "- **Provenance**:")
        with self.assertRaises(rpb.BudgetInputError) as cm:
            self.load()
        self.assertIn("provenance", str(cm.exception))

    def test_stale_dut_netlist_fails(self):
        p = self.root / "layout/analog/extracted/shared_pad_dut_extracted.spice"
        p.write_text(p.read_text(encoding="utf-8") + "* edited\n", encoding="utf-8")
        with self.assertRaises(rpb.BudgetInputError) as cm:
            self.load()
        self.assertIn("DUT netlist sha256", str(cm.exception))

    def test_stale_testbench_fails(self):
        p = self.root / "sim/shared-pad-bus/testbench/shared_pad_tb.spice"
        p.write_text(p.read_text(encoding="utf-8") + "* edited\n", encoding="utf-8")
        with self.assertRaises(rpb.BudgetInputError) as cm:
            self.load()
        self.assertIn("testbench sha256", str(cm.exception))

    def test_receiver_sweep_requires_the_recorded_dut(self):
        dut = self.root / "layout/analog/extracted/receivers_dut_extracted.spice"
        dut.write_text("* changed extraction\n", encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = rpb.main(["--root", str(self.root), "--no-matrix"])
        self.assertEqual(rc, 1)
        self.assertIn("DUT netlist sha256", err.getvalue())

    def test_receiver_sweep_requires_both_pad_reference_offsets(self):
        record = self.root / rpb.DEFAULT_RECEIVER_SKEW_RECORD
        record.write_text(record.read_text().replace("ref_dp_e4_x20_kj_ns", "missing_column"))
        with self.assertRaisesRegex(rpb.BudgetInputError, "ref_dp_e4_x20_kj_ns"):
            rpb.load_receiver_sweep(record)

    def partial_report(self, edit):
        """Rewrite the copied receiver sweep, then budget it through the CLI."""
        record = self.root / rpb.DEFAULT_RECEIVER_SKEW_RECORD
        record.write_text(edit(record.read_text(encoding="utf-8")), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(rpb.main(["--root", str(self.root), "--no-matrix", "--json"]), 0)
        return json.loads(out.getvalue())

    def assert_no_candidate_closes(self, doc):
        self.assertEqual(doc["closing_bit_budget"], [])
        self.assertTrue(doc["incomplete"])
        for key in doc["incomplete"]:
            self.assertIn("incomplete", doc["budget_verdicts"][key])
        text = rpb.render_markdown(doc)
        self.assertIn("Incomplete receiver sweep", text)
        self.assertIn("Closes the bit budget: none.", text)

    def test_a_stimulus_without_switching_checks_cannot_close(self):
        doc = self.partial_report(
            lambda s: s.replace("sw_e4_x20_jk", "x_jk").replace("sw_e4_x20_kj", "x_kj"))
        self.assertEqual(doc["receiver_sweep"]["missing_stimuli"], ["e4_x20"])
        # The delays are still there, so the negative margin still counts.
        self.assertIn("6x-72mhz", doc["not_closing"])
        self.assert_no_candidate_closes(doc)

    def test_an_unswitched_output_is_not_complete_coverage(self):
        def unswitched(text):
            lines = text.splitlines(keepends=True)
            header = next(i for i, line in enumerate(lines) if line.startswith("  | corner-id"))
            column = lines[header].split("|").index(" sw_e4_x20_kj ")
            cells = lines[header + 2].split("|")
            self.assertEqual(cells[column].strip(), "7")
            cells[column] = " 3 "
            lines[header + 2] = "|".join(cells)
            return "".join(lines)

        doc = self.partial_report(unswitched)
        self.assertEqual(doc["receiver_sweep"]["missing_stimuli"], ["e4_x20"])
        self.assert_no_candidate_closes(doc)

    def test_an_absent_stimulus_cannot_close(self):
        doc = self.partial_report(
            lambda s: re.sub(r"(sw|dly_rxd_fall|dly_rxd_rise)_e4_x20_", r"gone_\1_", s))
        self.assertEqual(doc["receiver_sweep"]["missing_stimuli"], ["e4_x20"])
        # Without the limiting case 72 MHz looks positive; it must not close.
        self.assertIn("6x-72mhz", doc["incomplete"])
        self.assertNotIn("e4_x20", doc["receiver_sweep"]["cases"])
        self.assert_no_candidate_closes(doc)

    def test_a_self_declared_nominal_only_grid_cannot_close(self):
        def nominal_only(text):
            for key, value in (("Process", "tt"), ("Temperature", "27 °C"),
                               ("Supply", "3.30 V")):
                text = re.sub(rf"(?m)^(\s*- {key}: ).+$", rf"\g<1>{value}", text)
            return "".join(
                line for line in text.splitlines(keepends=True)
                if not line.lstrip().startswith("| `") or "`tt_27c_3.30v`" in line)

        doc = self.partial_report(nominal_only)
        self.assertEqual(doc["receiver_sweep"]["pvt_points"], 1)
        self.assertEqual(len(doc["receiver_sweep"]["missing_corners"]), 44)
        self.assert_no_candidate_closes(doc)

    def test_the_committed_sweep_is_complete(self):
        sweep = rpb.load_receiver_sweep(Path(rpb.DEFAULT_RECEIVER_SKEW_RECORD))
        self.assertEqual((sweep.missing_stimuli, sweep.missing_corners), ((), ()))

    def test_submitter_pin_cannot_override_the_worker_stamp(self):
        doc = self.partial_report(lambda s: s.replace("f6eeac7d", "c6d73a35", 1))
        self.assertEqual(doc["receiver_sweep"]["worker_pdk"][:8], "f6eeac7d")
        self.assertEqual(doc["closing_bit_budget"], [])

    def sweep_with_workers(self, remote, submitter):
        path = Path(rpb.DEFAULT_RECEIVER_SKEW_RECORD)
        text = (ROOT / path).read_text()
        text = re.sub(r"(?m)(^- klt sim: .*?, remote ).+$", rf"\g<1>`{remote}`", text)
        text = re.sub(r"(?m)(^- Submitter PDK: gf180mcuD @ open_pdks `)[0-9a-f]+",
                      rf"\g<1>{submitter}", text)
        (self.root / path).write_text(text)
        return rpb.load_receiver_sweep(path, self.root)

    def test_five_cell_library_on_the_three_receiver_bench_is_diagnostic(self):
        loaded_hash = self.load().dut_sha256
        sweep = rpb.load_receiver_sweep(Path(rpb.DEFAULT_RECEIVER_SKEW_RECORD))
        self.sweep_with_workers(self.pinned_job(sweep.pdk_pin), sweep.pdk_pin)
        doc = self.partial_report(lambda text: text.replace(sweep.dut_path, rpb.LOADED_DUT)
                                  .replace(sweep.dut_sha256, loaded_hash))
        self.assertEqual(doc["receiver_sweep"]["dut_path"], rpb.LOADED_DUT)
        self.assertEqual(doc["receiver_sweep"]["pvt_points"], 45)
        self.assertEqual(doc["receiver_sweep"]["model_comparison"], "match")
        self.assertEqual(doc["shared_pad_crossover_asymmetry"], "unverified")
        self.assertEqual(doc["closing_bit_budget"], [])
        self.assertEqual(doc["diagnostic"], ["8t-48mhz-ddr", "8x-96mhz", "12x-144mhz"])

    @staticmethod
    def pinned_job(pin):
        return {
            "worker_environment": {
                "pdk": {"variant": "gf180mcuD", "stamp_scope": "executed",
                        "stamp_text": f"open_pdks {pin}"},
                "pdk_stamp_comparison": {"status": "match"},
            },
            "models_lib_comparison": {"status": "match"},
        }

    def test_model_verification_requires_pinned_submitter_and_all_workers(self):
        path = Path(rpb.DEFAULT_RECEIVER_SKEW_RECORD)
        pin = rpb.load_receiver_sweep(path).pdk_pin
        job = self.pinned_job(pin)
        for remote in (job, {"fleet": [job, job]}):
            sweep = self.sweep_with_workers(remote, pin)
            self.assertEqual(sweep.model_comparison, "match")
            self.assertTrue(sweep.verified_models)

        for second, expected in (
            (dict(job, models_lib_comparison={"status": "mismatch"}), "mismatch"),
            ({"worker_environment": job["worker_environment"]}, "unavailable"),
            (None, "unavailable"),
        ):
            sweep = self.sweep_with_workers({"fleet": [job, second]}, pin)
            self.assertEqual(sweep.model_comparison, expected)
            self.assertFalse(sweep.verified_models)

        other = "f" * 40
        mixed = self.sweep_with_workers({"fleet": [job, self.pinned_job(other)]}, pin)
        self.assertFalse(mixed.verified_models)
        self.assertFalse(self.sweep_with_workers(job, other).verified_models)
        self.assertFalse(self.sweep_with_workers(job, "").verified_models)
        job["worker_environment"]["pdk_stamp_comparison"] = {"status": "mismatch"}
        for submitter in (other, pin):
            self.assertFalse(self.sweep_with_workers(job, submitter).verified_models)

    def test_cli_on_the_copied_tree_succeeds(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = rpb.main(["--root", str(self.root), "--no-matrix"])
        self.assertEqual(rc, 0)
        self.assertIn("does not close", out.getvalue())

    def limiting_row(self):
        p = self.root / rpb.DEFAULT_RECEIVER_SKEW_RECORD
        lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
        header = next(i for i, l in enumerate(lines) if l.lstrip().startswith("| corner-id"))
        row = next(i for i in range(header + 2, len(lines))
                   if lines[i].lstrip().startswith("| `ss_-40c_2.97v`"))
        return p, lines, header, row

    def assert_cli_withholds(self, lines, path, needle):
        path.write_text("".join(lines), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = rpb.main(["--root", str(self.root), "--no-matrix", "--json"])
        self.assertEqual(rc, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn(needle, err.getvalue())

    def test_table_truncated_by_a_blank_line_is_rejected(self):
        p, lines, header, _ = self.limiting_row()
        lines.insert(header + 3, "\n")
        self.assert_cli_withholds(lines, p, "declared 45-corner PVT grid")

    def test_duplicate_row_standing_in_for_a_corner_is_rejected(self):
        p, lines, header, row = self.limiting_row()
        lines[row] = lines[header + 2]
        self.assert_cli_withholds(lines, p, "missing ['ss_-40c_2.97v']")

    def test_extra_duplicate_row_is_rejected(self):
        p, lines, header, _ = self.limiting_row()
        lines.insert(header + 3, lines[header + 2])
        self.assert_cli_withholds(lines, p, "duplicate [")


class BudgetModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = rpb.terms()
        cls.zero = rpb.zero_skew()
        cls.skew = rpb.load_skew(Path(rpb.DEFAULT_SKEW_RECORD))
        cls.ui = cls.t["ui_ns"].value
        cls.cand = {c.key: c for c in rpb.CANDIDATES}

    def b(self, key, d, skew=None, **kw):
        return rpb.budget_for(self.cand[key], d, skew or self.zero, self.t, **kw)

    def test_zero_skew_reproduces_dr0003_figures(self):
        four = self.b("4x-48mhz", 1)
        six = self.b("6x-72mhz", 2)
        self.assertEqual(rounded(four.early_net_ns), 19.83)
        self.assertEqual(rounded(four.late_net_ns), 19.83)
        self.assertEqual(rounded(six.early_net_ns), 26.78)
        self.assertEqual(rounded(six.late_net_ns), 26.78)
        self.assertEqual(rounded(four.table74_consecutive_ns), -0.17)
        self.assertEqual(rounded(six.table74_consecutive_ns), 6.78)

    def test_dr0003_d_choices_are_the_auto_selected_ones_at_zero_skew(self):
        self.assertEqual(rpb.choose_d(self.cand["4x-48mhz"], self.zero, self.t), 1)
        self.assertEqual(rpb.choose_d(self.cand["6x-72mhz"], self.zero, self.t), 2)
        for key in ("4x-48mhz", "6x-72mhz"):
            c = self.cand[key]
            self.assertEqual(c.dr0003_d, rpb.choose_d(c, self.zero, self.t))

    def test_hand_table_is_reproduced(self):
        rows = {(r["ticks"], r["u"]): r for r in
                rpb.build_report(self.zero, self.t, None, None, "")["hand_table_reproduction"]}
        self.assertEqual(rounded(rows[(3, 1)]["after_stress_drift_ns"]), 24.85)
        self.assertEqual(rounded(rows[(4, 2)]["after_stress_drift_ns"]), 17.91)
        self.assertEqual(rounded(rows[(5, 1)]["after_stress_drift_ns"]), 30.41)
        self.assertEqual(rounded(rows[(5, 2)]["after_stress_drift_ns"]), 13.74)
        self.assertEqual(rounded(rows[(6, 2)]["after_stress_drift_ns"]), 24.85)
        self.assertEqual(rows[(2, 1)]["window_ticks"], 0)
        self.assertEqual(rows[(3, 2)]["window_ticks"], 0)
        self.assertEqual(rounded(rows[(4, 2)]["window_ns"]), 20.83)
        self.assertEqual(rounded(rows[(4, 2)]["window_ns"] - rows[(4, 2)]["after_stress_drift_ns"]), 2.92)

    def test_stress_residual_at_4x_is_dr0003s_16_9_ns(self):
        four = self.b("4x-48mhz", 1)
        self.assertEqual(rounded(four.stress_residual_ns), 16.91)
        self.assertEqual(rounded(four.endpoint_residual_ns), 18.08)

    def test_stress_residual_subtracts_the_asymmetry_once(self):
        b = self.b("6x-72mhz", 2, self.skew)
        stress = 7 * self.ui * abs(rpb._rel_ppm(rpb.STRESS_RATIOS[0])) * 1e-6
        endpoint = 7 * self.ui * abs(rpb._rel_ppm(rpb.HOST_ENDPOINT_RATIOS[0])) * 1e-6
        self.assertAlmostEqual(b.stress_residual_ns, min(b.early_net_ns, b.late_net_ns) - stress,
                               places=PLACES)
        self.assertAlmostEqual(b.endpoint_residual_ns,
                               min(b.early_net_ns, b.late_net_ns) - endpoint, places=PLACES)
        self.assertAlmostEqual(b.stress_residual_ns - b.table74_consecutive_ns, 20.0 - stress,
                               places=PLACES)

    def test_known_late_skew_moves_the_margin_by_the_expected_amount(self):
        for key, d in (("8x-96mhz", 3), ("6x-72mhz", 2), ("12x-144mhz", 4), ("4x-48mhz", 1)):
            base = self.b(key, d, self.skew)
            for extra in (5.0, 10.0):
                moved = self.b(key, d, self.skew, extra_late_skew_ns=extra)
                expected = (min(base.early_net_ns, base.late_net_ns - extra)
                            - min(base.early_net_ns, base.late_net_ns))
                got = moved.table74_consecutive_ns - base.table74_consecutive_ns
                self.assertAlmostEqual(got, expected, places=PLACES, msg=(key, extra))
                self.assertEqual(moved.early_net_ns, base.early_net_ns)

    def test_a_5_ns_larger_record_asymmetry_costs_exactly_5_ns(self):
        base = self.b("6x-72mhz", 2, self.skew)
        larger = self.b("6x-72mhz", 2, replace(self.skew, rxd_asymmetry_max=self.skew.rxd_asymmetry_max + 5.0))
        self.assertEqual(base.binding_side, "late")
        self.assertAlmostEqual(base.table74_consecutive_ns - larger.table74_consecutive_ns, 5.0, places=PLACES)
        self.assertAlmostEqual(larger.first_k_margin_ns - base.first_k_margin_ns, -5.0, places=PLACES)

    def test_asymmetry_is_recomputed_from_the_record_text(self):
        text = (ROOT / rpb.DEFAULT_SKEW_RECORD).read_text(encoding="utf-8")
        header = next(l for l in text.splitlines() if l.lstrip().startswith("| corner-id"))
        names = [c.strip() for c in header.strip().strip("|").split("|")]
        idx = {n: i for i, n in enumerate(names)}
        differences = []
        for line in text.splitlines():
            if line.lstrip().startswith("| `") and line.rstrip().endswith("| PASS |"):
                cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
                v = {n: float(cells[idx[n]]) for n in names if n.endswith("_ns")}
                differences.append(max(
                    abs(v["t_host_k_a_dp_rxd_ns"] - v["t_host_j_c_dp_rxd_ns"]),
                    abs(v["t_host_k_b_dp_rxd_ns"] - v["t_host_j_b_dp_rxd_ns"])))
        self.assertEqual(len(differences), 45)
        self.assertAlmostEqual(max(differences), self.skew.rxd_asymmetry_max, places=PLACES)
        self.assertEqual(rounded(max(differences), 2), 6.41)

    def test_no_skew_number_is_typed_into_the_script(self):
        source = (ROOT / "scripts" / "rx_phase_budget.py").read_text(encoding="utf-8")
        for literal in ("7.05", "7.06", "14.80", "14.81", "10.65", "8.05", "6.98", "6.99"):
            self.assertNotIn(literal, source, literal)

    def test_every_term_has_a_source(self):
        for name, term in self.t.items():
            self.assertTrue(term.source.strip(), name)
            self.assertRegex(term.source, r"§|Table 7-|DR-000|spec/", name)
        for name in ("device_ppm", "host_ppm", "fs_function_ppm",
                     "s1_jitter_cycle_ns", "s1_jitter_interval_ns",
                     "t74_consecutive_ns", "t74_paired_ns",
                     "tjr_consecutive_ns", "tjr_paired_ns",
                     "source_jitter_consecutive_ns", "source_jitter_paired_ns",
                     "first_bit_distortion_ns"):
            self.assertIn(name, self.t)
        self.assertGreater(self.skew.rxd_asymmetry_max, 0.0)

    def test_table_7_4_limits_are_table_7_9_plus_destination_tolerance(self):
        t = self.t
        self.assertEqual(t["tjr_consecutive_ns"].value + t["t74_dest_consecutive_ns"].value,
                         t["t74_consecutive_ns"].value)
        self.assertEqual(t["tjr_paired_ns"].value + t["t74_dest_paired_ns"].value,
                         t["t74_paired_ns"].value)
        explicit = 7 * self.ui * t["device_ppm"].value * 1e-6
        self.assertLessEqual(explicit, t["t74_dest_consecutive_ns"].value)

    def test_usb_allowances_are_subtracted_exactly_once(self):
        b = self.b("8x-96mhz", 3, self.skew)
        tf = self.ui / 8
        self.assertEqual(b.clock_allowance_ns, 1.0)
        self.assertAlmostEqual(b.early_net_ns, 3 * tf - 1.0, places=PLACES)
        self.assertAlmostEqual(b.late_net_ns, 3 * tf - 1.0 - self.skew.rxd_asymmetry_max,
                               places=PLACES)
        worst = min(b.early_net_ns, b.late_net_ns)
        self.assertAlmostEqual(b.table74_consecutive_ns, worst - 20.0, places=PLACES)
        self.assertAlmostEqual(b.clock_explicit_consecutive_ns,
                               worst - 18.5 - 7 * self.ui * 2500e-6, places=PLACES)
        self.assertAlmostEqual(b.clock_explicit_paired_ns, worst - 9.0 - 7 * self.ui * 2500e-6,
                               places=PLACES)
        self.assertGreaterEqual(b.clock_explicit_consecutive_ns, b.table74_consecutive_ns)
        self.assertGreater(b.clock_explicit_paired_ns, b.table74_paired_ns)

    def test_terms_inside_a_usb_limit_move_no_margin(self):
        base = self.b("8x-96mhz", 3, self.skew)
        moved = dict(self.t)
        for name in ("source_jitter_consecutive_ns", "source_jitter_paired_ns",
                     "host_ppm", "fs_function_ppm", "t74_dest_consecutive_ns",
                     "t74_dest_paired_ns"):
            moved[name] = replace(self.t[name], value=self.t[name].value + 99.0)
        after = rpb.budget_for(self.cand["8x-96mhz"], 3, self.skew, moved)
        for field in ("early_net_ns", "late_net_ns", "table74_consecutive_ns",
                      "table74_paired_ns", "clock_explicit_consecutive_ns",
                      "clock_explicit_paired_ns", "first_k_margin_ns"):
            self.assertEqual(getattr(after, field), getattr(base, field), field)

    def test_device_frequency_error_is_modeled_in_one_accounting_only(self):
        base = self.b("8x-96mhz", 3, self.skew)
        moved = dict(self.t)
        moved["device_ppm"] = replace(self.t["device_ppm"], value=0.0)
        after = rpb.budget_for(self.cand["8x-96mhz"], 3, self.skew, moved)
        self.assertEqual(after.table74_consecutive_ns, base.table74_consecutive_ns)
        self.assertEqual(after.table74_paired_ns, base.table74_paired_ns)
        self.assertAlmostEqual(after.clock_explicit_consecutive_ns - base.clock_explicit_consecutive_ns,
                               7 * self.ui * 2500e-6, places=PLACES)
        self.assertEqual(after.first_k_margin_ns, base.first_k_margin_ns)

    def test_only_s1_interval_error_is_deducted(self):
        self.assertEqual(rpb.clock_allowance_ns(self.t), 1.0)
        changed = dict(self.t)
        changed["s1_jitter_cycle_ns"] = replace(self.t["s1_jitter_cycle_ns"], value=2.0)
        self.assertEqual(rpb.clock_allowance_ns(changed), 1.0)
        changed["s1_jitter_interval_ns"] = replace(self.t["s1_jitter_interval_ns"], value=0.5)
        self.assertEqual(rpb.clock_allowance_ns(changed), 0.5)

    def test_sop_only_first_k_sweep_includes_clock_and_skew(self):
        for c in rpb.CANDIDATES:
            d = rpb.choose_d(c, self.skew, self.t)
            b = self.b(c.key, d, self.skew)
            duty = self.ui / 4 * 0.05 if c.edges_per_period == 2 else 0.0
            expected = (self.ui - 25.0 - self.skew.rxd_asymmetry_max
                        - ((d + c.u) * self.ui / c.ticks + 1.0 + duty))
            self.assertAlmostEqual(b.first_k_margin_ns, expected, places=PLACES)
        self.assertLess(self.b("8x-96mhz", 3, self.skew).first_k_margin_ns, 0.0)
        self.assertGreater(self.b("12x-144mhz", 4, self.skew).first_k_margin_ns, 0.0)

    def test_first_k_distortion_and_consecutive_jitter_are_independent(self):
        cand = self.cand["8x-96mhz"]
        base = self.b(cand.key, 3, self.skew)
        for term, first_k_delta, consecutive_delta in (
                ("first_bit_distortion_ns", -5.0, 0.0),
                ("t74_consecutive_ns", 0.0, -5.0)):
            terms = dict(self.t)
            terms[term] = replace(terms[term], value=terms[term].value + 5.0)
            changed = rpb.budget_for(cand, 3, self.skew, terms)
            self.assertAlmostEqual(changed.first_k_margin_ns - base.first_k_margin_ns,
                                   first_k_delta, places=PLACES)
            self.assertAlmostEqual(changed.table74_consecutive_ns - base.table74_consecutive_ns,
                                   consecutive_delta, places=PLACES)

    def test_asymmetry_at_which_each_closing_row_fails(self):
        """The growth headroom DR-0003 quotes against #573."""
        for key, limit in (("8x-96mhz", 10.25), ("8t-48mhz-ddr", 9.21),
                           ("12x-144mhz", 20.67)):
            for a, closes in ((limit - 0.01, True), (limit + 0.01, False)):
                skew = replace(self.skew, rxd_asymmetry_max=a)
                d = rpb.choose_d(self.cand[key], skew, self.t)
                got = self.b(key, d, skew).table74_consecutive_ns >= 0
                self.assertEqual(got, closes, (key, a))


class CandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = rpb.terms()
        cls.skew = rpb.load_skew(Path(rpb.DEFAULT_SKEW_RECORD))
        cls.sweep = rpb.load_receiver_sweep(Path(rpb.DEFAULT_RECEIVER_SKEW_RECORD))
        cls.report = rpb.build_report(cls.skew, cls.t, None, None, "", cls.sweep)
        cls.by_key = {b["candidate"]["key"]: b for b in cls.report["budgets"]}

    def test_candidate_set_covers_the_required_schemes(self):
        keys = list(self.by_key)
        self.assertIn("4x-48mhz", keys)
        others_at_48 = [k for k, b in self.by_key.items()
                        if k != "4x-48mhz" and b["reference_mhz"] == 48.0]
        self.assertGreaterEqual(len(others_at_48), 1)
        higher = [k for k, b in self.by_key.items() if b["reference_mhz"] > 48.0]
        self.assertGreaterEqual(len(higher), 1)

    def test_every_candidate_states_its_clock_cost(self):
        for key, b in self.by_key.items():
            self.assertGreater(b["reference_mhz"], 0.0, key)
            self.assertGreaterEqual(b["divider"], 1, key)
            self.assertIsInstance(b["new_reference_vs_48mhz"], bool, key)
            self.assertEqual(b["new_reference_vs_48mhz"], b["reference_mhz"] != 48.0, key)
            self.assertGreater(b["clock_pin_edge_ratio"], 1.0, key)
            self.assertLess(b["fast_period_ns"], 1000.0 / self.t["sta_fmax_tt_mhz"].value, key)
        ratios = {key: rounded(b["clock_pin_edge_ratio"]) for key, b in self.by_key.items()}
        self.assertEqual(ratios, {"4x-48mhz": 2.94, "8t-48mhz-ddr": 2.94, "6x-72mhz": 3.99,
                                  "8x-96mhz": 5.03, "12x-144mhz": 7.12})

    def test_verdicts_come_from_crossover_referenced_delays(self):
        r = self.report
        self.assertEqual(r["closing_bit_budget"], [])
        self.assertEqual(r["diagnostic"], ["8t-48mhz-ddr", "8x-96mhz", "12x-144mhz"])
        self.assertEqual(r["not_closing"], ["4x-48mhz", "6x-72mhz"])
        margins = {k: rounded(b["table74_consecutive_ns"]) for k, b in self.by_key.items()}
        self.assertEqual(margins, {"4x-48mhz": -8.65, "8t-48mhz-ddr": 0.73,
                                   "6x-72mhz": -1.7, "8x-96mhz": 1.77,
                                   "12x-144mhz": 6.78})

    def test_the_shared_pad_contribution_is_unverified_not_budgeted(self):
        worse = replace(self.skew, rxd_asymmetry_max=40.0)
        changed = rpb.build_report(worse, self.t, None, None, "", self.sweep)
        self.assertEqual(changed["budgets"], self.report["budgets"])
        self.assertEqual(self.report["shared_pad_crossover_asymmetry"], "unverified")
        for key in self.report["diagnostic"]:
            self.assertIn("shared-pad unverified", self.report["budget_verdicts"][key])

    def test_shared_pad_bench_times_from_d_plus_and_cannot_close(self):
        sweep = replace(self.sweep, dut_path=self.skew.dut_path, dut_sha256=self.skew.dut_sha256,
                        testbench_path=self.skew.testbench_path,
                        testbench_sha256=self.skew.testbench_sha256,
                        worker_pdk=self.sweep.pdk_pin, model_comparison="match")
        report = rpb.build_report(self.skew, self.t, None, None, "", sweep)
        self.assertEqual(report["shared_pad_crossover_asymmetry"], "unverified")
        self.assertEqual(report["closing_bit_budget"], [])

    def test_a_budget_without_crossover_delays_is_refused(self):
        with self.assertRaisesRegex(rpb.BudgetInputError, "crossover"):
            rpb.build_report(self.skew, self.t, None, None, "")

    def test_no_candidate_is_selected_and_diagnostic_verdicts_are_provisional(self):
        text = rpb.render_markdown(self.report)
        self.assertIn("No candidate is selected", text)
        self.assertNotIn("Reproduction mode", text)
        self.assertIn("f6eeac7d", text)
        self.assertIn("c6d73a35", text)
        self.assertIn("runner_hash_unavailable", text)
        for key in self.report["diagnostic"]:
            self.assertIn("provisional", self.report["budget_verdicts"][key])

    def test_verdicts_state_their_narrow_input_conditions(self):
        reasons = " ".join(self.report["skew"]["provisional_reasons"])
        self.assertIn("10 ns", reasons)
        self.assertIn("#573", reasons)
        self.assertIn("2.4/2.1 V", reasons)
        self.assertIn("metastability", reasons)
        self.assertIn("Monte Carlo", reasons)
        self.assertIn("unverified", reasons)
        self.assertIn("duty", reasons)
        c = self.report["skew"]["conditions"]
        self.assertEqual(c["pvt_points"], 45)

    def test_duty_allowance_comes_from_the_proposed_s1_limit(self):
        ddr = self.by_key["8t-48mhz-ddr"]
        self.assertEqual(ddr["candidate"]["edges_per_period"], 2)
        # 5 % of the 20.83 ns period, from the 45-55 % term, off both sides.
        self.assertEqual(rounded(ddr["duty_allowance_ns"]), 1.04)
        self.assertEqual(rounded(ddr["early_net_ns"]), rounded(3 * (1000.0 / 12.0) / 8 - 1.0 - 1000.0 / 48.0 * 0.05))
        for key, b in self.by_key.items():
            if key != "8t-48mhz-ddr":
                self.assertEqual(b["candidate"]["edges_per_period"], 1, key)
                self.assertEqual(b["duty_allowance_ns"], 0.0, key)
        wider = dict(self.t)
        wider["s1_duty_min_pct"] = replace(self.t["s1_duty_min_pct"], value=40.0)
        self.assertAlmostEqual(rpb.duty_allowance_from_limit_ns(48.0, wider),
                               0.10 * 1000.0 / 48.0, places=PLACES)

    def test_duty_allowance_override_moves_only_the_both_edges_row(self):
        def build(duty):
            return rpb.build_report(self.skew, self.t, duty, None, "", self.sweep)

        inside = build(1.5)
        self.assertIn("8t-48mhz-ddr", inside["diagnostic"])
        # 40-60 % high time at 48 MHz, the DR-0003 example.
        wide = build(0.10 * 1000.0 / 48.0)
        ddr = [b for b in wide["budgets"] if b["candidate"]["key"] == "8t-48mhz-ddr"][0]
        self.assertEqual(rounded(ddr["table74_consecutive_ns"]), -0.31)
        self.assertEqual(wide["budget_verdicts"]["8t-48mhz-ddr"], "does not close")
        for key in self.by_key:
            if key != "8t-48mhz-ddr":
                self.assertEqual(wide["budget_verdicts"][key],
                                 self.report["budget_verdicts"][key], key)

    def test_reproduction_mode_is_labeled_and_is_not_a_budget(self):
        zero = rpb.build_report(rpb.zero_skew(), self.t, None, None, "")
        self.assertTrue(zero["reproduction_mode"])
        self.assertEqual(zero["closing_bit_budget"], [])
        self.assertFalse(self.report["reproduction_mode"])
        text = rpb.render_markdown(zero)
        self.assertIn("Reproduction mode (`--zero-skew`)", text)
        self.assertIn("they are not a budget", text)
        self.assertIn("No candidate is selected", text)

    def test_metastability_is_listed_open_with_the_missing_data(self):
        text = self.report["metastability"]
        self.assertTrue(text.startswith("Open:"))
        for needle in ("u = 2", "Missing exactly", "metastability constants",
                       "settling-time budget", "late-event rate", "MTBF"):
            self.assertIn(needle, text)
        for b in self.report["budgets"]:
            for field in b:
                self.assertNotIn("mtbf", field.lower())

    def test_qualification_is_open_across_usb_input_conditions(self):
        text = rpb.render_markdown(self.report)
        self.assertIn("| false SE0 on J/K transitions | unmeasured |", text)
        self.assertIn("false SE1 sample count is unmeasured for every candidate", text)
        self.assertIn("data strobe or UTMI LineState across USB edge rates and "
                      "crossovers remains open (#573)", text)
        self.assertIn("no SE0-to-RXD delay column", text)

    def test_report_states_how_each_skew_term_enters(self):
        text = rpb.render_markdown(self.report)
        self.assertIn("D+-referenced bench comparison, not a budget input", text)
        self.assertIn("SE0/SE1 qualification", text)
        self.assertIn("| qualification |", text)
        self.assertIn("EOP qualifier (gate 3)", text)


class MatrixModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.cases = rpb.load_matrix(Path(rpb.DEFAULT_MATRIX))
        cls.period = cls.doc["device_period_ps"]
        cls.bit_model = rpb._load_bit_model()
        cls.result = rpb.compare_matrix(cls.cases, cls.period, cls.bit_model)

    def case(self, offset, phase, pattern, nbytes):
        return next(c for c in self.cases
                    if c["offset"] == offset and c["phase_eighths"] == phase
                    and c["pattern"] == pattern and c["post_sync_bytes"] == nbytes)

    def test_model_agrees_with_every_committed_case(self):
        r = self.result
        self.assertEqual(r["cases"], 864)
        self.assertEqual((r["matrix_pass"], r["matrix_fail"]), (456, 408))
        self.assertEqual((r["predicted_pass"], r["predicted_fail"]), (456, 408))
        self.assertEqual(r["disagreements"], [])
        self.assertEqual(r["convention_dependent"], [])
        self.assertEqual(r["start_on_sample_edge_cases"], 108)

    def test_model_is_not_vacuous_and_its_rules_do_work(self):
        r = self.result
        self.assertEqual(r["predicted_fail"], r["matrix_fail"])
        self.assertEqual(r["by_length"]["1024"], [216, 24, 24])
        tail = self.case("-5000", 7, "ones", 1)
        pred = rpb.predict_one_sample_per_bit(tail, self.period, self.bit_model, True)
        self.assertTrue(pred["pass"])
        starts = rpb.bit_starts(tail["first_edge_ps"], rpb.matrix_ratio(tail["offset"]),
                                tail["host_bit_periods"], self.period)
        counts, _ = rpb.sample_counts(starts, self.period, True)
        last_wire = rpb.IDLE_BITS + rpb.SYNC_BITS + tail["stuffed_wire_bits"] - 1
        self.assertEqual(counts[last_wire], 2)
        eop = self.case("+5000", 1, "ones", 1)
        pred = rpb.predict_one_sample_per_bit(eop, self.period, self.bit_model, True)
        self.assertFalse(pred["pass"])
        self.assertEqual(pred["slips"], [{"bit": "eop", "se0_samples": 1}])
        self.assertEqual(eop["reason"], "extra_bytes")

    def test_scaled_round_matches_the_testbench_fraction_math(self):
        for ratio in (Fraction(10025, 9975), Fraction(401, 399), 1 + Fraction(1000, 10**6),
                      1 - Fraction(2500, 10**6), Fraction(1)):
            for k in (0, 1, 7, 1000, 5001, 9363):
                self.assertEqual(
                    rpb._scaled_round(k, self.period, ratio.denominator, ratio.numerator),
                    round(Fraction(k * self.period) / ratio), (ratio, k))

    def test_payload_regeneration_matches_the_testbench(self):
        for nbytes in (1, 8, 64, 1024):
            rng = random.Random(1 * 100003 + nbytes)
            self.assertEqual(rpb.matrix_payload("mixed", nbytes, 1),
                             [rng.randrange(256) for _ in range(nbytes)])
            self.assertEqual(rpb.matrix_payload("ones", nbytes, 1), [0xFF] * nbytes)
        for c in self.cases:
            if c["pattern"] == "ones":
                self.assertEqual(len(rpb.wire_flags(c, self.bit_model)), c["stuffed_wire_bits"])

    def test_matrix_is_not_used_for_any_oversampled_candidate(self):
        t = rpb.terms()
        skew = rpb.load_skew(Path(rpb.DEFAULT_SKEW_RECORD))
        sweep = rpb.load_receiver_sweep(Path(rpb.DEFAULT_RECEIVER_SKEW_RECORD))
        with_matrix = rpb.build_report(skew, t, None, self.result, "m", sweep)
        without = rpb.build_report(skew, t, None, None, "", sweep)
        self.assertEqual(with_matrix["budgets"], without["budgets"])
        self.assertEqual(with_matrix["budget_verdicts"], without["budget_verdicts"])
        self.assertIsNone(without["matrix"])
        self.assertEqual(self.doc["schema"], rpb.MATRIX_SCHEMA)
        self.assertEqual(self.period, 83334)
        self.assertTrue(all(c["pass"] for c in self.cases if c["requested_ppm"] == 0.0))
        self.assertFalse(any(c["pass"] for c in self.cases if c["post_sync_bytes"] == 1024
                             and c["requested_ppm"] != 0.0))

    def test_wire_flags_rejects_a_matrix_it_cannot_regenerate(self):
        bad = dict(self.cases[0], stuffed_wire_bits=self.cases[0]["stuffed_wire_bits"] + 1)
        with self.assertRaises(rpb.BudgetInputError):
            rpb.wire_flags(bad, self.bit_model)


class CliTests(unittest.TestCase):
    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = rpb.main(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def test_json_output_is_valid_and_matches_the_verdicts(self):
        rc, out, _ = self.run_main("--json")
        self.assertEqual(rc, 0)
        doc = json.loads(out)
        self.assertIn("First-K recognition remains open", doc["first_k_rule"])
        self.assertEqual(doc["matrix"]["disagreements"], [])

    def test_72mhz_fails_across_measured_stimuli(self):
        rc, out, err = self.run_main("--json", "--no-matrix")
        self.assertEqual(rc, 0, err)
        doc = json.loads(out)
        key = "6x-72mhz"
        self.assertIn(key, doc["not_closing"])
        self.assertNotIn(key, doc["closing_bit_budget"])

        # At SS, -40 C and 2.97 V: crossover-to-RXD, with no D+ offset.
        sweep = doc["receiver_sweep"]
        case = sweep["cases"]["e4_x20"]
        self.assertEqual(case["corner"], "ss_-40c_2.97v")
        self.assertAlmostEqual(case["asymmetry_ns"], 11.6339 - 3.1541)
        margins = doc["stimulus_table74_consecutive_ns"]
        self.assertNotIn("shared_pad", margins)
        self.assertEqual(rounded(margins["e4_x20"][key]), -1.7)

        # Referred to D+ the 20 ns / 1.3 V case looked limiting; from
        # crossover it is not. The D+ figure is reported for comparison only.
        self.assertEqual(rounded(sweep["d_plus_referenced_cases"]["e20_x13"]["asymmetry_ns"]), 8.39)
        self.assertGreater(margins["e20_x13"][key], 0.0)

        budget = next(b for b in doc["budgets"] if b["candidate"]["key"] == key)
        self.assertEqual(budget["d"], 2)
        self.assertEqual(budget["table74_consecutive_ns"], min(m[key] for m in margins.values()))
        twelve = next(b for b in doc["budgets"] if b["candidate"]["key"] == "12x-144mhz")
        self.assertEqual(twelve["d"], 4)

    def test_exit_codes(self):
        self.assertEqual(self.run_main("--no-matrix")[0], 0)
        self.assertEqual(self.run_main("--zero-skew", "--no-matrix")[0], 0)
        self.assertEqual(self.run_main("--skew-record", "nope.md")[0], 1)
        self.assertEqual(self.run_main("--matrix", "nope.json")[0], 1)


if __name__ == "__main__":
    unittest.main()
