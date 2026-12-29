import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from digital_par import ROUTE_REQUEST, stage_netlist


class StageNetlistTest(unittest.TestCase):
    def test_retry_stages_the_netlist_from_the_successful_response(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            synth = root / "flow/.klt/synthesize"
            for run in ("run-old", "run-new"):
                path = synth / run / "phy.v"
                path.parent.mkdir(parents=True)
                path.write_text(run)
            (root / ROUTE_REQUEST).write_text(json.dumps({
                "netlist": ".klt/synthesize/phy.v",
            }))
            for run in ("run-old", "run-new"):
                with self.subTest(run=run):
                    stage_netlist(root, {
                        "netlist_path": {
                            "path": f"flow/.klt/synthesize/{run}/phy.v",
                            "scope": "repo",
                        },
                    })
                    self.assertEqual((synth / "phy.v").read_text(), run)


if __name__ == "__main__":
    unittest.main()
