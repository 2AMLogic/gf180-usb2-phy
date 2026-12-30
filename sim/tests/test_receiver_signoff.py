"""Guard the DR-0013 boundary between historical and active receiver evidence."""

import json
import unittest
from pathlib import Path


MANIFEST = Path(__file__).resolve().parents[2] / "manifests" / "gf180-usb2-phy.json"


class ReceiverSignoffTests(unittest.TestCase):
    def test_retired_per_line_campaigns_are_only_historical(self):
        evidence = json.loads(MANIFEST.read_text())["evidence"]
        retired = ("sim/se-receiver-dp-thresholds/", "sim/se-receiver-dm-thresholds/",
                   "sim/se-receiver-mc/results/20261105-n100/")
        for item in ("5.analog", "6.analog"):
            for citation in evidence[item]:
                with self.subTest(item=item, file=citation["file"]):
                    self.assertFalse(citation["file"].startswith(retired))

    def test_differential_evidence_cannot_complete_the_single_ended_rows(self):
        manifest = json.loads(MANIFEST.read_text())
        for item, single_ended in (
            ("5.analog", {"single-ended-receiver-thresholds"}),
            ("6.analog", {"single-ended-receiver-vil", "single-ended-receiver-vih"}),
        ):
            with self.subTest(item=item):
                required = {row["id"] for row in manifest["spec_rows"][item]}
                self.assertLessEqual(single_ended, required)
                for citation in manifest["evidence"][item]:
                    if citation["file"].startswith("sim/diff-receiver-"):
                        self.assertTrue(single_ended.isdisjoint(citation["rows"]), citation)
