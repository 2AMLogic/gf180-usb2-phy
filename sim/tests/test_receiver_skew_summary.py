"""``sim/receiver-skew/summarize_skew.py``: the skew summary a script can read (issue #573)."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
SCRIPT = SIM / "receiver-skew" / "summarize_skew.py"
RECORDS = SIM / "receiver-skew" / "records"

spec = importlib.util.spec_from_file_location("summarize_skew", SCRIPT)
summary_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(summary_mod)


def skew(pair, case):
    return f"skew_{pair}_{case}_ns"


PAIRS = ("rxdp_rxdm", "rxd_rxdp", "rxd_rxdm")
CASE_SE = "e4_x13_jk"
CASE_DP = "e4_x13_kj"
CASE_DM_JK = "e4_x20_jk"
CASE_DM_KJ = "e4_x13_kj"

SYNTHETIC = f"""# Record 20261224-000000-abc1234

- **Record ID**: 20261224-000000-abc1234
- **Result**:

  | corner-id | dly_rxdp_fall_spb_jk_ns | pad_rxdp_fall_spb_jk_ns | {skew('rxdp_rxdm', CASE_SE)} | {skew('rxd_rxdp', CASE_DP)} | {skew('rxd_rxdm', CASE_DM_JK)} | {skew('rxd_rxdm', CASE_DM_KJ)} | pass/fail |
  |---|---|---|---|---|---|---|---|
  | `tt_27c_3.30v` | 10.2419 | 10.2418 | 8.41257 | -4.69 | 14.448 | n/a | PASS |
  | `ss_125c_2.97v` | 13.8426 | 13.3426 | 12.1547 | -4.91356 | 14.1 | -12.1218 | PASS |
  | `ff_-40c_3.63v` | 9 | 9.5 | 7.5 | -3.25 | 15 | -11 | ERROR - missing |

  Spread across the grid:

## Environment
"""

SHARED = """# Record 20261207-014325-684912b

- **Result**:

  | corner-id | t_host_k_a_dp_rxdp_ns | t_host_k_a_dp_rxd_ns | pass/fail |
  |---|---|---|---|
  | `tt_27c_3.30v` | 11.69 | 6.33695 | PASS |

## Environment
"""


def captured(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        status = summary_mod.main(argv)
    return status, out.getvalue()


class SkewSummaryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.record = Path(self.tmp.name) / "20261224-000000-abc1234.md"
        self.record.write_text(SYNTHETIC)
        self.shared = Path(self.tmp.name) / "shared.md"
        self.shared.write_text(SHARED)
        self.shared_args = ["--shared-pad-bus", str(self.shared)]

    def block(self):
        return summary_mod.render_block(*summary_mod.build(self.record, self.shared)[1:], "r.md")

    def test_result_table_is_parsed_with_n_a_as_missing(self):
        names, rows = summary_mod.parse_result_table(SYNTHETIC)
        self.assertEqual(6, len(names))
        self.assertEqual(["tt_27c_3.30v", "ss_125c_2.97v", "ff_-40c_3.63v"], [c for c, _ in rows])
        self.assertIsNone(rows[0][1][skew("rxd_rxdm", CASE_DM_KJ)])
        self.assertEqual(9.0, rows[2][1]["dly_rxdp_fall_spb_jk_ns"])

    def test_worst_per_pair_carries_sign_corner_and_case(self):
        pairs = {p["pair"]: p for p in summary_mod.skew_summary(summary_mod.parse_result_table(SYNTHETIC)[1])["pairs"]}
        self.assertEqual([f"skew_{p}" for p in PAIRS], list(pairs))
        se, dp, dm = (pairs[f"skew_{p}"] for p in PAIRS)
        self.assertEqual((7.5, "ff_-40c_3.63v", skew("rxdp_rxdm", CASE_SE)),
                         (se["min_ns"], se["min_corner"], se["min_case"]))
        self.assertEqual((12.1547, "ss_125c_2.97v"), (se["max_ns"], se["max_corner"]))
        self.assertEqual((-4.91356, "ss_125c_2.97v"), (dp["min_ns"], dp["min_corner"]))
        self.assertEqual((-3.25, "ff_-40c_3.63v"), (dp["max_ns"], dp["max_corner"]))
        self.assertEqual((-12.1218, "ss_125c_2.97v", skew("rxd_rxdm", CASE_DM_KJ)),
                         (dm["min_ns"], dm["min_corner"], dm["min_case"]))
        self.assertEqual((15.0, skew("rxd_rxdm", CASE_DM_JK)), (dm["max_ns"], dm["max_case"]))

    def test_block_has_table_rows_and_script_lines(self):
        lines = self.block().splitlines()
        self.assertIn("| `skew_rxdp_rxdm` | 7.5000 | `ff_-40c_3.63v` | `{0}` | 12.1547 | `ss_125c_2.97v` "
                      "| `{0}` |".format(skew("rxdp_rxdm", CASE_SE)), lines)
        self.assertIn("| `{0}` | -12.1218 | `ss_125c_2.97v` | -11.0000 | `ff_-40c_3.63v` |".format(
            skew("rxd_rxdm", CASE_DM_KJ)), lines)
        self.assertIn("skew_summary pair=skew_rxdp_rxdm min_ns=7.5 min_corner=ff_-40c_3.63v "
                      "min_case={0} max_ns=12.1547 max_corner=ss_125c_2.97v max_case={0}".format(
                          skew("rxdp_rxdm", CASE_SE)), lines)
        self.assertIn("skew_case measurement={0} min_ns=14.1 min_corner=ss_125c_2.97v max_ns=15 "
                      "max_corner=ff_-40c_3.63v".format(skew("rxd_rxdm", CASE_DM_JK)), lines)
        text = "\n".join(lines)
        self.assertIn("No pass limit is applied to any of these numbers: DR-0003 has not set one", text)
        self.assertIn("over the 3 corners", text)

    def test_reference_comparison_reads_both_references_and_the_shared_pad_record(self):
        rows = summary_mod.reference_comparison(
            summary_mod.parse_result_table(SYNTHETIC)[1], summary_mod.parse_result_table(SHARED)[1])
        self.assertEqual([("spb_jk", o) for o in ("rxdp", "rxdm", "rxd")]
                         + [("spb_kj", o) for o in ("rxdp", "rxdm", "rxd")],
                         [(r["case"], r["output"]) for r in rows])
        self.assertEqual([("dly_rxdp_fall_spb_jk_ns", "pad_rxdp_fall_spb_jk_ns"),
                          ("dly_rxdm_rise_spb_jk_ns", "pad_rxdm_rise_spb_jk_ns"),
                          ("dly_rxd_fall_spb_jk_ns", "pad_rxd_fall_spb_jk_ns"),
                          ("dly_rxdp_rise_spb_kj_ns", "pad_rxdp_rise_spb_kj_ns"),
                          ("dly_rxdm_fall_spb_kj_ns", "pad_rxdm_fall_spb_kj_ns"),
                          ("dly_rxd_rise_spb_kj_ns", "pad_rxd_rise_spb_kj_ns")],
                         [(r["dly"], r["pad"]) for r in rows])
        rxdp = rows[0]
        self.assertEqual((10.2419, 10.2418, -0.5, 0.5, 11.69),
                         (rxdp["nominal_dly_ns"], rxdp["nominal_pad_ns"], rxdp["delta_min_ns"],
                          rxdp["delta_max_ns"], rxdp["shared_pad_bus_ns"]))
        self.assertEqual(6.33695, rows[2]["shared_pad_bus_ns"])
        self.assertIsNone(rows[4]["shared_pad_bus"])

    def test_check_embed_and_json(self):
        status, out = captured([str(self.record), "--check"] + self.shared_args)
        self.assertEqual((1, "block NOT embedded"), (status, out.strip().split(": ")[-1]))
        self.assertEqual(0, summary_mod.main([str(self.record), "--embed"] + self.shared_args))
        embedded = self.record.read_text()
        self.assertLess(embedded.index("## Skew summary"), embedded.index("## Environment"))
        self.assertEqual(1, embedded.count("## Environment"))
        self.assertIn("| `dly_rxdp_fall_spb_jk_ns` / `pad_rxdp_fall_spb_jk_ns` | 10.2419 | 10.2418 | 0.0001 "
                      "| -0.5000 to 0.5000 | 11.6900 |", embedded)
        status, out = captured([str(self.record), "--check"] + self.shared_args)
        self.assertEqual((0, "block embedded verbatim"), (status, out.strip().split(": ")[-1]))
        self.record.write_text(summary_mod.embed(self.record, self.shared))
        self.assertEqual(embedded, self.record.read_text())
        self.assertEqual(0, summary_mod.main([str(self.record), "--check"] + self.shared_args))
        status, out = captured([str(self.record), "--json"] + self.shared_args)
        data = json.loads(out)
        self.assertEqual(12.1547, data["skew"]["pairs"][0]["max_ns"])
        self.assertEqual(3, data["skew"]["corners"])

    def test_missing_table_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "Result table"):
            summary_mod.parse_result_table("# nothing\n")


class CommittedRecordReplayTest(unittest.TestCase):
    def test_every_committed_record_embeds_its_summary_verbatim(self):
        records = sorted(RECORDS.glob("*.md"))
        if not records:
            self.skipTest("no receiver-skew record committed yet")
        for record in records:
            with self.subTest(record=record.name):
                status, out = captured([str(record), "--check"])
                self.assertEqual((0, "block embedded verbatim"), (status, out.strip().split(": ")[-1]))


if __name__ == "__main__":
    unittest.main()
