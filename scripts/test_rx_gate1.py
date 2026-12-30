"""Regression checks for the #573 budget inputs and the gate 1 acquisition rule."""

import contextlib
import io
import json
import unittest
from dataclasses import replace
from fractions import Fraction
from itertools import product
from math import ceil

import rx_phase_budget as b
import rx_sync_acquisition as sync
from rx_receiver_sweep import reduce_sweep


class ReceiverSweepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = b.ROOT / b.DEFAULT_SKEW_RECORD
        cls.skew = b.load_skew(cls.path)
        cls.columns, cls.rows = b._parse_markdown_table(cls.path.read_text(), cls.path)

    def test_extrema_keep_the_pvt_point_and_both_stimuli(self):
        lo, hi = self.skew.sweep.bounds["rxd_fall_minus_rise"]
        self.assertAlmostEqual(hi.ns, 12.016 - 3.2601)
        self.assertEqual((hi.corner, hi.stimulus), ("ss_-40c_2.97v", "e4_x20_jk / e4_x20_kj"))
        self.assertAlmostEqual(lo.ns, -2.98809)
        self.assertEqual(lo.stimulus, "e4_x13_jk / e20_x13_kj")
        self.assertEqual(self.skew.false_se0_max, 0)
        self.assertAlmostEqual(self.skew.false_se1_kj_max, 21.091)
        self.assertIsNone(self.skew.se0_from_k)
        self.assertEqual(sum(len(times) for corner in self.skew.sweep.se_triples.values()
                             for times in corner.values()), 450)

    def test_partial_duplicate_and_corrupt_records_fail(self):
        with self.assertRaisesRegex(b.BudgetInputError, "45 PVT"):
            reduce_sweep(self.columns, self.rows[:-1])
        with self.assertRaisesRegex(b.BudgetInputError, "45 PVT"):
            reduce_sweep(self.columns, self.rows[:-1] + self.rows[:1])
        for name, value in (("st_k2124_rxd_bit", "1"), ("st_j2421_se_code", "1"),
                            ("sw_e4_x20_jk", "3"), ("dly_rxd_fall_e4_x20_jk_ns", "nan"),
                            ("skew_rxd_rxdm_e4_x20_jk_ns", "n/a")):
            row = self.rows[0].copy()
            row[self.columns.index(name)] = value
            with self.subTest(column=name), self.assertRaises(b.BudgetInputError):
                reduce_sweep(self.columns, [row, *self.rows[1:]])

    def test_sweep_is_the_default_and_all_four_endpoint_margins_are_reported(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(b.main(["--json", "--no-matrix"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["skew"]["record_id"], self.skew.record_id)
        rows = report["endpoint_budgets"]["8x-96mhz"]
        self.assertEqual([Fraction(r["source_over_receiver"]) for r in rows],
                         [*b.HOST_ENDPOINT_RATIOS, *b.STRESS_RATIOS])
        self.assertEqual([r["grid"] for r in rows], ["host", "host", "stress", "stress"])
        for row in rows:
            self.assertEqual(set(row["paired"]), {"table74_ns", "line_envelope_ns", "split_clock_ns"})
            self.assertEqual(row["consecutive"], row["paired"])
            self.assertLess(max(row["paired"].values()), 0)
        self.assertAlmostEqual(rows[0]["intended_strobe"]["table74_ns"], 1.57242, places=3)
        self.assertAlmostEqual(rows[0]["consecutive"]["table74_ns"], -9.87035, places=3)
        self.assertAlmostEqual(rows[0]["signed_drift_7ui_ns"], -1.75351, places=3)
        # Same receiver frequency, different source. The line envelope already
        # includes source drift. Only the split-clock check can change.
        self.assertEqual(rows[0]["paired"]["line_envelope_ns"], rows[2]["paired"]["line_envelope_ns"])
        self.assertGreater(rows[2]["paired"]["split_clock_ns"], rows[0]["paired"]["split_clock_ns"])
        self.assertEqual(report["closing_bit_budget"], [])
        self.assertEqual(report["not_closing"], [c.key for c in b.CANDIDATES])
        self.assertIn("Opposing clock endpoints", b.render_markdown(report))

    def test_replay_delay_accounts_for_both_margins_over_the_legal_range(self):
        report = b.build_report(self.skew, b.terms(), None, None, "")
        for cand in b.CANDIDATES:
            margins = report["delay_margins"][cand.key]
            self.assertEqual([row["d"] for row in margins], list(range(1, cand.ticks - cand.u + 1)))
            self.assertLess(max(row["payload_count_ns"] for row in margins), 0)

        cand = next(c for c in b.CANDIDATES if c.key == "12x-144mhz")
        margins = {row["d"]: row for row in report["delay_margins"][cand.key]}
        self.assertEqual(b.choose_d(cand, self.skew, b.terms()), 5)
        row = next(row for row in report["budgets"] if row["candidate"]["key"] == cand.key)
        self.assertEqual(row["d"], 5)
        for delay, intended, payload, first_k in ((4, 6.71, -9.97, 6.91),
                                                  (5, 4.88, -3.05, -0.03),
                                                  (6, -2.05, -2.05, -6.98)):
            self.assertAlmostEqual(margins[delay]["intended_strobe_ns"], intended, delta=0.005)
            self.assertAlmostEqual(margins[delay]["payload_count_ns"], payload, delta=0.005)
            self.assertAlmostEqual(margins[delay]["nominal_first_k_ns"], first_k, delta=0.005)

    def test_144mhz_sync_uses_the_delay_from_the_payload_comparison(self):
        # Keep the measured skew bound for choosing d, replay one measured corner.
        corner = "ss_-40c_2.97v"
        measured = self.skew.sweep
        triples = {direction: times[:1] for direction, times in measured.se_triples[corner].items()}
        fixture = replace(measured, rxd_windows={corner: measured.rxd_windows[corner]},
                          se_triples={corner: triples})
        cand = next(c for c in b.CANDIDATES if c.key == "12x-144mhz")
        rows = sync.sweep(replace(self.skew, sweep=fixture), [cand], b.terms())
        self.assertEqual([row["d"] for row in rows], [5] * 4)
        late = rows[0]["late_falls"]  # H+, 18 classes miss at d=5, all 62 miss at d=4.
        self.assertEqual((late["missed"], late["phase_classes"]), (18, 62))

    def test_one_late_payload_fall_inserts_a_j_strobe_with_legal_paired_spacing(self):
        # Replay the ordinary data path after lock. Take both receiver delays
        # from one measured 4 ns / 2.0 V stimulus at SS/-40 C/2.97 V.
        row = next(r for r in self.rows if r[0] == "ss_-40c_2.97v")
        cells = dict(zip(self.columns, row))
        rise = Fraction(cells["dly_rxd_rise_e4_x20_kj_ns"])
        fall = Fraction(cells["dly_rxd_fall_e4_x20_jk_ns"])
        _, source, receiver = next(b.clock_endpoints())  # H+
        source_ui = sync.UI / source
        tick = sync.UI / (8 * receiver)
        pad = [4 * source_ui, 5 * source_ui + 18, 6 * source_ui]
        x, y = [pad[i + 1] - pad[i] - sync.UI for i in (0, 1)]
        self.assertLessEqual(max(abs(x), abs(y)), b.terms()["tjr_consecutive_ns"].value)
        self.assertLessEqual(abs(x + y), b.terms()["tjr_paired_ns"].value)

        captures = []
        for crossing, delay in zip(pad, (rise, fall, rise)):
            t = (crossing + delay) / tick
            captures.append(sync.observed_ticks((t, t), Fraction("0.22")))
        start, middle, end = (c[0] for c in captures)
        self.assertEqual((start, middle, end), (32, 43, 48))
        for reset, j_strobes, k_strobes in ((middle, [35], [46]), (captures[1][1], [35, 43], [47])):
            self.assertEqual(list(sync.run_strobes(start, reset, False, 3, 8)), j_strobes)
            self.assertEqual(list(sync.run_strobes(reset, end, False, 3, 8)), k_strobes)

    def test_duty_error_tracks_strobe_parity_and_the_longest_allowed_period(self):
        ddr = next(c for c in b.CANDIDATES if c.needs_duty_cycle_limit)
        one_fall = 0.05 * (1000 / 48 + 1)
        for delay, cost in ((3, one_fall), (2, 2 * one_fall)):
            self.assertAlmostEqual(b.span_duty_ns(ddr, delay, 48, b.terms(), None), cost)

    def test_duty_override_is_the_displacement_of_each_falling_edge(self):
        ddr = next(c for c in b.CANDIDATES if c.needs_duty_cycle_limit)
        t = b.terms()
        d = b.choose_d(ddr, self.skew, t)
        _, source, receiver = next(b.clock_endpoints())  # H+
        one_fall = b.span_duty_ns(ddr, 1, ddr.reference_mhz * float(receiver), t, None)
        self.assertAlmostEqual(one_fall, 1.0942773600668338)
        self.assertEqual(b.span_duty_ns(ddr, 2, 48, t, one_fall), 2 * one_fall)
        default, explicit = (b.endpoint_budget(ddr, d, self.skew, source, receiver, t, override)
                             for override in (None, one_fall))
        self.assertEqual(default, explicit)

    def test_run_window_boundaries_against_captured_strobes(self):
        # One ns/tick and a uniform clock. Check both sides of every
        # bound, including exact coincidence, for both independent slips.
        t = b.terms()
        t["ui_ns"] = replace(t["ui_ns"], value=8)
        t["s1_jitter_interval_ns"] = replace(t["s1_jitter_interval_ns"], value=0)
        cand = next(c for c in b.CANDIDATES if c.key == "8x-96mhz")
        windows = b.rxd_run_windows(cand, 3, 1, t, None)
        self.assertEqual(len(windows), 7)
        for bits, (lo, hi) in enumerate(windows, 1):
            for bound, epsilon in product((lo, hi), (Fraction(-1, 4), 0, Fraction(1, 4))):
                spacing = Fraction(bound) + epsilon
                counts = set()
                for phase in sync.phase_classes([0, spacing]):
                    starts = sync.observed_ticks((0, 0), phase)
                    ends = sync.observed_ticks((spacing, spacing), phase)
                    counts.update(len(sync.run_strobes(a, z, False, 3, 8))
                                  for a, z in product(starts, ends))
                self.assertEqual(counts == {bits}, lo <= spacing <= hi, (bits, spacing, counts))

        # A perfectly spaced outer pair can have either sign at the middle
        # crossing. Two ticks of displacement ties the repeat and cancels it.
        self.assertEqual(b.payload_margins(windows, 8, 1, 0), (1, 1))
        self.assertEqual(b.payload_margins(windows, 8, 2, 0), (0, 0))
        self.assertEqual(b.payload_margins(windows, 8, 3, 0), (-1, -1))

    def test_three_crossings_obey_both_consecutive_limits_and_the_paired_limit(self):
        self.assertEqual(set(b.paired_interval_errors(20, 12)),
                         {(-20, 20), (-20, 8), (8, -20), (20, -20), (20, -8), (-8, 20)})

    def test_seven_bit_cancellation_extends_beyond_one_jitter_window(self):
        t = b.terms()
        cand = next(c for c in b.CANDIDATES if c.key == "8x-96mhz")
        tick = t["ui_ns"].value / 8
        first, *_, last = b.rxd_run_windows(cand, 3, 1, t, None)
        for actual, expected in zip(first + last, (5*tick + 1, 10*tick - 1,
                                                    53*tick + 1, 58*tick - 2)):
            self.assertAlmostEqual(actual, expected)


class AcquisitionTests(unittest.TestCase):
    def test_phase_partition_includes_coincidences_and_the_wrap(self):
        # The ending interval includes a tick at coincidence. Either chain
        # may still deliver it one tick later.
        bound = Fraction(3, 8)
        self.assertEqual(sync.phase_classes([bound, bound + 7]),
                         [0, bound / 2, bound, (1 + bound) / 2])
        self.assertEqual(list(sync.observed_ticks((bound, bound), bound)), [0, 1])
        self.assertEqual(list(sync.observed_ticks((bound, bound), bound / 2)), [1, 2])

    def test_edge_priority_and_single_credit_for_a_long_first_k(self):
        self.assertFalse(sync.run_strobes(0, 1, True, 3, 8))
        self.assertEqual(list(sync.run_strobes(0, 12, True, 3, 8)), [1])
        self.assertEqual(list(sync.run_strobes(0, 11, False, 3, 8)), [3])
        self.assertEqual(list(sync.run_strobes(0, 12, False, 3, 8)), [3, 11])

    def test_clock_explicit_missed_sync_on_one_measured_pair(self):
        # At SS/-40 C/2.97 V and e4_x20, keep 50% duty and zero S1 jitter.
        # Moving every falling crossover +18 ns preserves paired intervals.
        source_ui = sync.UI / Fraction(10005, 10000)
        tick = sync.UI / (8 * Fraction(9975, 10000))
        phase = Fraction(11, 50)
        pad = [-sync.UI + 18, 0, source_ui + 18, 2 * source_ui, 3 * source_ui + 18,
               4 * source_ui, 5 * source_ui + 18, 7 * source_ui]
        delays = [Fraction("12.016"), Fraction("3.2601")]
        edges = [ceil((time + delays[i % 2]) / tick - phase) for i, time in enumerate(pad)]
        self.assertEqual(edges, [-5, 1, 11, 17, 27, 32, 43, 56])
        levels = [(v, 1) for v in "KJKJKJ"] + [("K", 2)]
        unbounded = [(-100, 100)] * len(sync.SYNC)

        def score():
            return sync.score_phase(levels, [[v] for v in edges], unbounded, 8, 3, True)

        self.assertEqual(score()["missed_acquisitions"], 0)
        edges[6] += 1
        result = score()
        self.assertEqual(result["capture_schedules"], 1)
        self.assertEqual(result["missed_acquisitions"], 1)
        self.assertEqual(result["recovery_error"], 1)
        self.assertEqual(result["first_k_missed"], 0)

    def test_acquisition_controls_at_nominal_timing_and_extreme_sop(self):
        windows = {"jk": (0, 0), "kj": (0, 0)}
        for word in (sync.SYNC, "KJKJKJKJ"):
            result = sync.sweep_word(word, windows, sync.UI, sync.UI / 8, 3, 8,
                                     jitter=0, distortion=25)
            self.assertGreater(result.pop("phase_classes"), 0)
            self.assertGreater(result.pop("capture_schedules"), 0)
            self.assertFalse(any(result.values()))

    def test_unequal_capture_can_reverse_se_order(self):
        # RXDM rises first in analog time. If both first cross in the same
        # sampling interval, the falling RXDP can be captured one tick sooner.
        self.assertEqual(sync.se_code(0, "jk", dp=0, dm=1), 0)
        self.assertEqual(sync.se_code(1, "jk", dp=0, dm=1), 1)
        # Delaying the fall instead can leave the pair high on a strobe.
        result = sync.se_outcomes("jk", (0, 1, -1), (8, 9, 7), True, 3, 8)
        self.assertIn("se1", result)
        self.assertNotIn("qualified_se0", result)

    def measured_triples(self, corner, stimulus):
        skew = b.load_skew(b.ROOT / b.DEFAULT_SKEW_RECORD)
        order = ("e4_x13", "e4_x20", "e20_x13", "e20_x20", "spb")
        return [[Fraction(str(v)) for v in skew.sweep.se_triples[corner][way][order.index(stimulus)]]
                for way in ("jk", "kj")]

    def test_next_transition_puts_raw_se0_on_the_first_k_confirmation(self):
        # H+, 48 MHz rising, shortest first bit, both edges of one stimulus.
        fall, rise = self.measured_triples("ff_27c_3.63v", "e20_x13")
        _, _, receiver = next(b.clock_endpoints())
        tick = sync.UI / (4 * receiver)
        phase = Fraction("0.06")
        opening = tuple(ceil(v / tick - phase) for v in fall)
        closing = tuple(ceil((sync.UI - 25 + v) / tick - phase) for v in rise)
        self.assertEqual((opening, closing), ((1, 1, 1), (3, 3, 3)))
        # Allowed slips: (2,1,1) and (4,4,3). RXDM has fallen, RXDP not risen.
        self.assertEqual(list(sync.run_strobes(2, 4, True, 1, 4)), [3])
        self.assertEqual(sync.se_code(3, "kj", dp=4, dm=3), 0)
        self.assertEqual(sync.se_code(2, "jk", dp=1, dm=1), 1)  # K, not low
        result = sync.se_outcomes("jk", opening, closing, True, 1, 4)
        self.assertIn("se0", result)
        self.assertNotIn("qualified_se0", result)

    def test_qualifier_vetoes_a_first_k_that_the_rxd_only_score_accepts(self):
        # Crossings from verification/rx_false_se0_witness.py (ngspice, TT /
        # -40 C / 3.63 V, a waveform outside the #573 sweep). H+, 144 MHz, d=5.
        _, _, receiver = next(b.clock_endpoints())
        tick = sync.UI / (12 * receiver)

        def capture(ns):
            return 9 + ceil((Fraction(ns) - Fraction("62.6")) / tick)

        rxd = [capture(ns) for ns in ("61.258", "139.889", "224.731", "306.473",
                                      "391.315", "473.056", "557.898", "722.931")]
        self.assertEqual(rxd, [9, 21, 33, 45, 57, 68, 81, 104])
        dp, dm = capture("62.427"), capture("69.755")
        self.assertEqual((dp, dm), (9, 11))
        confirm, = sync.run_strobes(rxd[0], rxd[1], True, 5, 12)
        self.assertEqual(confirm, 10)
        self.assertEqual([sync.se_code(at, "jk", dp, dm) for at in (confirm - 1, confirm)], [0, 0])
        levels = [(v, 1) for v in "KJKJKJ"] + [("K", 2)]
        score = sync.score_phase(levels, [[v] for v in rxd], [(-100, 200)] * len(sync.SYNC),
                                 12, 5, True)
        self.assertEqual((score["first_k_missed"], score["missed_acquisitions"]), (0, 0))

    def test_next_transition_puts_se1_on_a_repeat_strobe(self):
        # The 96 MHz payload witness: J to K at 5U + 18 ns, RXD one tick late.
        fall, _ = self.measured_triples("ss_-40c_2.97v", "e4_x20")
        _, source, receiver = next(b.clock_endpoints())
        tick = sync.UI / (8 * receiver)
        captures = [ceil((5 * sync.UI / source + 18 + v) / tick - Fraction("0.22"))
                    for v in fall]
        self.assertEqual(captures, [43, 44, 42])  # RXD, RXDP, RXDM on time
        self.assertIn(43, sync.run_strobes(32, captures[0] + 1, False, 3, 8))
        self.assertEqual(sync.se_code(43, "jk", dp=44, dm=42), 3)

    def test_se_payload_intervals_use_the_table79_line_envelope_for_each_length(self):
        runs = sync.se_run_intervals(b.terms())
        self.assertEqual(runs[0], ("first", "jk", sync.UI - 25, sync.UI + 25))
        self.assertCountEqual(runs[1:], [
            ("data", direction, bits * sync.UI - Fraction("18.5"), bits * sync.UI + Fraction("18.5"))
            for direction in ("jk", "kj") for bits in range(1, 8)])

    def test_seven_bit_line_envelope_puts_se1_on_the_last_repeat(self):
        corner = "tt_-40c_2.97v"
        fall, rise = self.measured_triples(corner, "e4_x13")
        _, _, receiver = next(b.clock_endpoints())  # H+, 96 MHz
        tick = sync.UI / (8 * receiver)
        spacing, phase = Fraction("601.75"), Fraction("0.36")
        opening = tuple(ceil(v / tick - phase) for v in rise)
        closing = tuple(ceil((spacing + v) / tick - phase) for v in fall)
        self.assertEqual((opening, closing), ((0, 0, 1), (59, 59, 58)))
        # Slip closing RXD and RXDP. Tick 59 still strobes and both SE inputs are high.
        self.assertIn(59, sync.run_strobes(opening[0], closing[0] + 1, False, 3, 8))
        self.assertEqual(sync.se_code(59, "jk", dp=closing[1] + 1, dm=closing[2]), 3)

        run = ("data", "kj", 7 * sync.UI - Fraction("18.5"), 7 * sync.UI + Fraction("18.5"))
        self.assertIn(run, sync.se_run_intervals(b.terms()))
        self.assertLessEqual(run[2], spacing)
        self.assertLessEqual(spacing, run[3])
        replay = sync.exercise_se_strobes({corner: {"jk": [fall], "kj": [rise]}}, tick, 8, 3, [run])
        self.assertEqual(replay["data"]["se1"], 1)


if __name__ == "__main__":
    unittest.main()
