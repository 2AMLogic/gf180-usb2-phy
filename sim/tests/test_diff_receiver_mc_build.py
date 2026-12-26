"""`sim/diff-receiver-mc/build_requests.py --dut` (issue #579).

The default build must stay what it was (so the 2026-11-05 schematic campaign
can still be rebuilt), and ``--dut`` must put the extracted netlist into the
simulated deck. The PDK is stubbed: only the deck layout is under test.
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
            self.assertEqual(hashlib.sha256(self.model_lib.read_bytes()).hexdigest(),
                             record["models_lib_sha256"])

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


if __name__ == "__main__":
    unittest.main()
