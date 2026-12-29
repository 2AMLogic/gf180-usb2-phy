"""The driver-jitter bench's measurement cards, exercised on known offsets.

The cards in ``sim/driver-jitter/testbench/tb.json`` are run unchanged by
ngspice against ideal D+/D- sources whose crossings are displaced from the
stimulus's bit grid by chosen amounts (spec §8.2, DR-0009 Decisions 1 and 4).
No PDK is involved; the ngspice cases skip when ngspice is not installed.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import corners, klt_backend, runner, testbench
from test_harness import fake_pdk

BENCH = Path(__file__).resolve().parents[1] / "driver-jitter" / "testbench"
MANIFEST = json.loads((BENCH / "tb.json").read_text())
BIT_NS = 1000.0 / 12.0


def stimulus_edges(source: str) -> list[float]:
    """Start times (ns) of the level changes in one PWL source of the bench."""
    text = (BENCH / MANIFEST["netlist"]).read_text().replace("\n+", " ")
    body = re.search(rf"^{source} .*?pwl\((.*?)\)$", text, re.M).group(1).split()
    points = [(float(t.rstrip("n")), v) for t, v in zip(body[::2], body[1::2])]
    return [t for (t, v), (_, after) in zip(points, points[1:]) if v != after]


EDGES = stimulus_edges("vtxdp")


class StimulusTest(unittest.TestCase):
    def test_request_grades_exact_crossing_coincidence(self):
        tb = testbench.load(BENCH)
        with tempfile.TemporaryDirectory() as work:
            pdk = fake_pdk(Path(work) / "gf180mcuD")
            points = corners.build_grid([corners.CORNERS["tt"]], [27], [3.3])
            path = klt_backend.build_request(tb, pdk, points, Path(work), 300, "batch", MANIFEST)
            request = json.loads(path.read_text())
        limits = {m["name"]: m.get("limits") for m in request["measurements"]}
        self.assertEqual(limits["xings_extra_ps"], {"min": 0.0, "max": 0.0})

    def test_both_inputs_switch_together(self):
        self.assertEqual(EDGES, stimulus_edges("vtxdm"))

    def test_edges_sit_on_the_bit_grid_and_fit_the_transient(self):
        for t in EDGES:
            bits = (t - 200.0) / BIT_NS
            self.assertAlmostEqual(bits, round(bits), places=4)
        stop = float(MANIFEST["analyses"][0].split()[2].rstrip("u")) * 1e3
        self.assertGreater(stop, EDGES[-1] + 100.0)

    def test_seven_bit_runs_in_both_states_and_fourteen_bit_pairs(self):
        bits = [round((t - 200.0) / BIT_NS) for t in EDGES]
        # The line starts in J, so the interval after edge i is K for even i.
        runs = [("K" if i % 2 == 0 else "J", b - a)
                for i, (a, b) in enumerate(zip(bits, bits[1:]))]
        self.assertLessEqual(max(n for _, n in runs), 7)
        self.assertIn(("J", 7), runs)
        self.assertIn(("K", 7), runs)
        pairs = {("JK" if i % 2 == 0 else "KJ")
                 for i, (a, b) in enumerate(zip(bits, bits[2:])) if b - a == 14}
        self.assertEqual(pairs, {"JK", "KJ"})


def pwl(starts: list[float], first_high: bool, ripple: bool) -> str:
    level = int(first_high)
    points = [(0.0, level)]
    for index, t in enumerate(starts):
        points.append((t, level))
        if ripple and index == len(starts) - 1:
            # Cross halfway through the ramp, then again 0.2 and 0.4 ps later.
            direction = 1 - 2 * level
            for dt, fraction in ((0.4999, 0.4999), (0.5001, 0.5001),
                                 (0.5003, 0.4999), (0.5005, 0.5001)):
                points.append((t + dt, level + direction * fraction))
        level = 1 - level
        points.append((t + 1.0, level))
    return " ".join(f"{t:.6f}n {3.3 * v:.8f}" for t, v in points)


@unittest.skipUnless(shutil.which("ngspice"), "ngspice not installed")
class MeasurementTest(unittest.TestCase):
    def measure(self, offsets_ps: dict[int, float] | None = None, edges=None, ripple=False):
        """Run the bench's cards with edge ``i`` (0-based) displaced by an offset."""
        edges = list(EDGES if edges is None else edges)
        for index, ps in (offsets_ps or {}).items():
            edges[index] += ps / 1000.0
        cards = [entry["spice"] for entry in MANIFEST["klt_measure"].values()]
        body = (f"vdp dp 0 pwl({pwl(edges, True, ripple)})\n"
                f"vdm dm 0 pwl({pwl(edges, False, ripple)})\n")
        deck = "\n".join(["* synthetic crossings", body, f".{MANIFEST['analyses'][0]}",
                          *cards, ".end", ""])
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "deck.spice"
            path.write_text(deck)
            out = subprocess.run(["ngspice", "-b", str(path)], cwd=work,
                                 capture_output=True, text=True, timeout=300).stdout
            # Exercise the generated deck and its normal scalar-output parser
            # against exactly the same waveforms as the request cards.
            root = Path(work)
            fragment = root / "sources.spice"
            fragment.write_text(body)
            tb = replace(testbench.load(BENCH), netlist=fragment, dut=None)
            pdk = fake_pdk(root / "gf180mcuD")
            point = corners.PvtPoint(corners.Corner("tt", ()), 27, 3.3)
            result = runner.run_point(tb, pdk, point, root)
        values = {}
        for name in MANIFEST["klt_measure"]:
            found = re.search(rf"^{name}\s*=\s*([-+\d.eE]+)", out, re.M)
            if found:
                values[name] = float(found.group(1))
        self.assertEqual(result.measurements, values)
        self.assertEqual(result.status, "ok" if len(values) == len(cards) else "failed")
        return values

    def failing(self, values) -> set[str]:
        bad = set()
        for name, check in MANIFEST["checks"].items():
            value = values[name]
            if value < check.get("min", value) or value > check.get("max", value):
                bad.add(name)
        return bad

    def assert_jitter(self, values, cons_ps, pair_ps):
        self.assertAlmostEqual(values["jit_cons_max_ps"], cons_ps, delta=2.0)
        self.assertAlmostEqual(values["jit_pair_max_ps"], pair_ps, delta=2.0)

    def test_ideal_crossings_report_zero(self):
        values = self.measure()
        self.assert_jitter(values, 0.0, 0.0)
        self.assertEqual(self.failing(values), set())

    def test_alternating_deviation_is_consecutive_only(self):
        values = self.measure({i: 1500.0 for i in range(1, len(EDGES), 2)})
        self.assert_jitter(values, 1500.0, 0.0)
        self.assertEqual(self.failing(values), set())

    def test_paired_deviation_above_one_nanosecond_fails(self):
        values = self.measure({len(EDGES) - 1: 1200.0})
        self.assert_jitter(values, 1200.0, 1200.0)
        self.assertEqual(self.failing(values), {"jit_pair_max_ps"})

    def test_consecutive_deviation_above_two_nanoseconds_fails(self):
        values = self.measure({len(EDGES) - 1: -2100.0})
        self.assert_jitter(values, 2100.0, 2100.0)
        self.assertEqual(self.failing(values), {"jit_cons_max_ps", "jit_pair_max_ps"})

    def test_extra_crossing_fails_the_integrity_bound(self):
        values = self.measure(edges=EDGES + [EDGES[-1] + BIT_NS])
        self.assertIn("xings_extra_ps", self.failing(values))

    def test_subpicosecond_recrossings_fail_only_the_integrity_bound(self):
        values = self.measure(ripple=True)
        self.assertAlmostEqual(values["xings_extra_ps"], 0.4, places=4)
        self.assertEqual(self.failing(values), {"xings_extra_ps"})

    def test_missing_crossing_leaves_no_verdict(self):
        values = self.measure(edges=EDGES[:-1])
        for name in ("jit_cons_max_ps", "jit_pair_max_ps", "xings_extra_ps"):
            self.assertNotIn(name, values)


if __name__ == "__main__":
    unittest.main()
