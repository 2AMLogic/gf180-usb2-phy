"""Pin sim/receiver-skew's DUT fragment to the extracted receiver cells (issue #573).

The experiment's DUT is the two post-layout receiver cells of
``layout/analog/extracted/`` concatenated verbatim, because the harness's klt
deck transport cannot ship nested ``.include`` closures. This test keeps that
file from drifting away from the extracted cells it stands in for, and keeps
the testbench's positional instantiations aligned with the subcircuit ports.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EXTRACTED = REPO / "layout" / "analog" / "extracted"
DUT = EXTRACTED / "receivers_dut_extracted.spice"
NETLIST = REPO / "sim" / "receiver-skew" / "testbench" / "receiver_skew_tb.spice"

#: cell -> (extracted file, port order of the reordered extraction)
CELLS = {
    "se_receiver": ("se_receiver_parasitic_reordered.spice", "VDD VSS IN OUT"),
    "differential_receiver": ("differential_receiver_parasitic_reordered.spice", "VDD VSS DP DM RXD"),
}


def _subckt_ports(text: str) -> dict[str, list[str]]:
    ports = {}
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[0].lower() == ".subckt":
            ports[parts[1]] = parts[2:]
    return ports


class ReceiverSkewDutTest(unittest.TestCase):
    def test_dut_is_verbatim_concatenation_of_extracted_cells(self):
        text = DUT.read_text()
        for cell, (source, _) in CELLS.items():
            body = (EXTRACTED / source).read_text().rstrip("\n")
            self.assertIn(body + "\n", text, f"{cell}: DUT copy differs from layout/analog/extracted")

    def test_dut_holds_exactly_the_two_receiver_cells_in_documented_order(self):
        text = DUT.read_text()
        defs = [ln.split()[1] for ln in text.splitlines() if ln.lower().startswith(".subckt")]
        self.assertEqual(list(CELLS), defs)
        self.assertNotIn(".include", text.lower())
        self.assertNotIn("differential_driver", text)
        self.assertNotIn("dplus_pullup", text)

    def test_extracted_port_order_is_what_the_testbench_assumes(self):
        ports = _subckt_ports(DUT.read_text())
        for cell, (_, order) in CELLS.items():
            self.assertEqual(order.split(), ports[cell], f"{cell}: extracted port order changed")

    def test_testbench_instantiations_match_subckt_arity(self):
        ports = _subckt_ports(DUT.read_text())
        instances = [
            ln.split() for ln in NETLIST.read_text().splitlines() if ln.lower().startswith("x")
        ]
        self.assertCountEqual(
            [parts[1:] for parts in instances],
            [
                ["VDD", "0", "DP", "RXDP", "se_receiver"],
                ["VDD", "0", "DM", "RXDM", "se_receiver"],
                ["VDD", "0", "DP", "DM", "RXD", "differential_receiver"],
            ],
        )
        for parts in instances:
            cell = parts[-1]
            self.assertIn(cell, ports, f"{cell}: not defined by the DUT")
            self.assertEqual(len(ports[cell]), len(parts) - 2, f"{parts[0]}: node count vs {cell} ports")

    def test_testbench_does_not_reference_driver_or_pullup(self):
        self.assertIsNone(re.search(r"(?i)txoe|txdp|txdm|pu_en|trim", NETLIST.read_text()))


if __name__ == "__main__":
    unittest.main()
