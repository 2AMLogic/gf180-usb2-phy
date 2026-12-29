"""Check the shared-pad composites and receiver connections.

The fleet deck transport stages one DUT, so each composite must contain
the four cell definitions that the shared-pad bench instantiates.
"""

from __future__ import annotations

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DUT = REPO / "sim" / "shared-pad-bus" / "testbench" / "shared_pad_dut.spice"
EXTRACTED = REPO / "layout" / "analog" / "extracted"
EXTRACTED_DUT = EXTRACTED / "shared_pad_dut_extracted.spice"
CELLS = (
    "differential_driver",
    "se_receiver",
    "differential_receiver",
    "dplus_pullup",
)


class SharedPadDutTest(unittest.TestCase):
    def test_dut_is_verbatim_concatenation_of_exported_cells(self):
        text = DUT.read_text()
        for cell in CELLS:
            body = (REPO / "design" / "netlist" / f"{cell}.spice").read_text().rstrip("\n")
            self.assertIn(body + "\n", text, f"{cell}: DUT copy differs from design/netlist")

    def test_extracted_dut_contains_the_four_port_reordered_extractions(self):
        text = EXTRACTED_DUT.read_text()
        for cell in CELLS:
            with self.subTest(cell=cell):
                source = EXTRACTED / f"{cell}_parasitic_reordered.spice"
                self.assertIn(source.read_text().rstrip("\n") + "\n", text)

    def test_composites_define_exactly_the_four_cells(self):
        for path in (DUT, EXTRACTED_DUT):
            with self.subTest(path=path.name):
                defs = [line.split()[1] for line in path.read_text().splitlines()
                        if line.lower().startswith(".subckt")]
                self.assertCountEqual(CELLS, defs)

    def test_shared_receiver_is_wired_to_both_pads(self):
        bench = DUT.with_name("shared_pad_tb.spice").read_text()
        instances = [line.split() for line in bench.lower().splitlines()
                     if line.lstrip().startswith("x")]
        receiver_pins = [parts[1:-1] for parts in instances if parts[-1] == "se_receiver"]
        self.assertCountEqual(receiver_pins, [
            ["vdd", "0", "dp", "rxdp"],
            ["vdd", "0", "dm", "rxdm"],
        ])


if __name__ == "__main__":
    unittest.main()
