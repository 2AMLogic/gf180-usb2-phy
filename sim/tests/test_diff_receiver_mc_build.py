"""`sim/diff-receiver-mc/build_requests.py --dut` (issue #579) and its injected offset (#600).

The default build must stay what it was (so the 2026-11-05 schematic campaign
can still be rebuilt), and ``--dut`` must put the extracted netlist into the
simulated deck. Since #600 the two injected variants split their offset across
both input legs, so their decks differ from the 2026-11-05 ones; the
``mismatch`` and ``control`` decks are byte-for-byte unchanged. The PDK is
stubbed: only the deck layout is under test.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "sim" / "diff-receiver-mc" / "build_requests.py"
SCHEMATIC = "design/netlist/differential_receiver.spice"
EXTRACTED = "layout/analog/extracted/differential_receiver_parasitic_reordered.spice"

_spec = importlib.util.spec_from_file_location("diff_receiver_mc_build", SCRIPT)
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)


def _inlined_dut(deck: str) -> str:
    return deck.split("* ---- begin inlined DUT ----\n")[1].split("\n* ---- end inlined DUT ----")[0]


class BuildRequestsDutTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        design = self.tmp / "design.ngspice"
        design.write_text(".param sw_stat_mismatch = 0\n")
        self.model_lib = self.tmp / "sm141064.ngspice"
        self.model_lib.write_text("* expected gf180 model library\n")
        pdk = SimpleNamespace(design_include=design, variant="gf180mcuD", model_lib=self.model_lib)
        patcher = mock.patch.object(build, "find_pdk", return_value=pdk)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _build(self, name: str, *extra: str) -> Path:
        work = self.tmp / name
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, build.main([str(work), *extra]))
        return work

    def _assert_dut(self, work: Path, dut: str, provenance_class: str):
        text = (REPO / dut).read_text()
        for variant in build.VARIANTS:
            deck = (work / variant / "body.spice").read_text()
            self.assertEqual(build.mc_requests.strip_end(text).rstrip(), _inlined_dut(deck))
            record = json.loads((work / variant / "deck-provenance.json").read_text())
            self.assertEqual(dut, record["dut"])
            self.assertEqual(provenance_class, record["dut_provenance_class"])
            self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), record["dut_sha256"])
            self.assertEqual(hashlib.sha256(deck.encode()).hexdigest(), record["body_spice_sha256"])

    def test_default_build_uses_schematic_netlist(self):
        default = self._build("default")
        self._assert_dut(default, SCHEMATIC, "schematic")
        explicit = self._build("explicit", "--dut", SCHEMATIC)
        for variant in build.VARIANTS:
            for name in ("body.spice", "request.json"):
                self.assertEqual(
                    (default / variant / name).read_bytes(), (explicit / variant / name).read_bytes()
                )

    def test_dut_option_selects_extracted_netlist(self):
        default = self._build("default")
        extracted = self._build("extracted", "--dut", EXTRACTED)
        self._assert_dut(extracted, EXTRACTED, "extracted")
        for variant in build.VARIANTS:
            # Only the inlined DUT differs: same request, same testbench and switches.
            a, b = ((w / variant / "body.spice").read_text() for w in (default, extracted))
            self.assertEqual(a.replace(_inlined_dut(a), ""), b.replace(_inlined_dut(b), ""))
            self.assertEqual(
                (default / variant / "request.json").read_bytes(),
                (extracted / variant / "request.json").read_bytes(),
            )

    def test_injected_offset_is_split_across_both_input_legs(self):
        """The offset is a pure differential: +V/2 in the D+ leg, -V/2 in the D- leg (#600).

        A single-leg offset also lifts the common mode, and at the 2.5 V point the
        receiver's threshold follows the absolute input voltage closely enough to
        leave the bench's sweep. Every receiver must get both sources, and the
        un-injected variants must get none.
        """
        work = self._build("injected")
        half = build.DEGRADED_OFFSET_V / 2
        for variant, (_, offset) in build.VARIANTS.items():
            deck = (work / variant / "body.spice").read_text()
            sources = [l.split() for l in deck.splitlines() if l.startswith("vos")]
            if not offset:
                self.assertEqual([], sources, variant)
                self.assertNotIn("DPI", deck, variant)
                continue
            self.assertEqual(build.DEGRADED_OFFSET_V, abs(offset))
            self.assertEqual(6, len(sources), variant)
            for k in (1, 2, 3):
                d_plus = [s for s in sources if s[1] == f"DP{k}"]
                d_minus = [s for s in sources if s[1] == f"DM{k}"]
                self.assertEqual([[f"vosp{k}", f"DP{k}", f"DPI{k}", "dc", repr(half * (1 if offset > 0 else -1))]], d_plus)
                self.assertEqual([[f"vosm{k}", f"DM{k}", f"DMI{k}", "dc", repr(-half * (1 if offset > 0 else -1))]], d_minus)
                # The VCVSs feed the inner nodes, so D+ - D- gains `offset` and (D+ + D-)/2 is unchanged.
                self.assertIn(f"edp{k} DPI{k} CM{k} sw 0  0.5", deck)
                self.assertIn(f"edm{k} DMI{k} CM{k} sw 0 -0.5", deck)
                self.assertNotIn(f"edp{k} DP{k} ", deck)
                self.assertNotIn(f"edm{k} DM{k} ", deck)

    def test_every_variant_is_built_from_the_manifest_that_was_loaded(self):
        """``build_inputs`` takes its request settings from the loaded bench (issue #618).

        It used to reopen the source manifest once per variant, so an edit
        during a build gave one campaign two sets of limits.
        """
        source = self.tmp / "diff-receiver-sensitivity"
        shutil.copytree(build.SOURCE_TB / "testbench", source / "testbench")
        path = source / "testbench" / "tb.json"
        tb = build.tb_mod.load(source)
        pdk = build.find_pdk()

        def build_all(bench):
            return {v: build.build_inputs(bench, pdk, v, 10, 7, 300) for v in build.VARIANTS}

        with mock.patch.object(build, "SOURCE_TB", source):
            before = build_all(tb)
            edited = dict(json.loads(path.read_text()), klt_supply_source="vedited", checks={})
            path.write_text(json.dumps(edited))
            self.assertEqual(before, build_all(tb))
            fresh = build_all(build.tb_mod.load(source))
        for variant in build.VARIANTS:
            _, request = before[variant]
            self.assertEqual(["vsup"], list(request["corners"]["supply_v"]), variant)
            self.assertTrue(all("limits" in m for m in request["measurements"]), variant)
            _, request = fresh[variant]
            self.assertEqual(["vedited"], list(request["corners"]["supply_v"]), variant)
            self.assertTrue(all("limits" not in m for m in request["measurements"]), variant)

    def test_inject_offset_requires_both_legs_of_every_receiver(self):
        for fragment in ("edp1 DPI1 CM1 sw 0 0.5\nedm1 DMI1 CM1 sw 0 -0.5\nXrx1 VDD 0 DP1 DM1 RXD1 differential_receiver\n",
                         "edp1 DP1 CM1 sw 0 0.5\nedm1 DM1 CM1 sw 0 -0.5\nedm2 DM2 CM2 sw 0 -0.5\n",
                         "vsw sw 0 dc 0\n"):
            with self.subTest(fragment=fragment.splitlines()[0]), self.assertRaises(SystemExit):
                build.inject_offset(fragment, 0.25)
        both = "edp1 DP1 CM1 sw 0 0.5\nedm1 DM1 CM1 sw 0 -0.5\n"
        self.assertEqual(
            ["edp1 DPI1 CM1 sw 0 0.5", "vosp1 DP1 DPI1 dc 0.125", "edm1 DMI1 CM1 sw 0 -0.5", "vosm1 DM1 DMI1 dc -0.125"],
            build.inject_offset(both, 0.25).splitlines(),
        )


if __name__ == "__main__":
    unittest.main()
