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

OUTPUTS = ("rxdp", "rxdm", "rxd")


def skew(pair, case):
    return f"skew_{pair}_{case}_ns"


def record(names, *rows):
    """A record whose Result table has ``names`` columns; rows are (corner, {name: value}, verdict)."""
    head = f"  | corner-id | {' | '.join(names)} | pass/fail |\n  |---|{'---|' * (len(names) + 1)}"
    body = "\n".join(f"  | `{corner}` | {' | '.join(str(cells.get(name, 'n/a')) for name in names)} | {verdict} |"
                     for corner, cells, verdict in rows)
    return (f"# Record 20261224-000000-def5678\n\n- **Result**:\n\n{head}\n{body}\n\n"
            "  Spread across the grid:\n\n## Environment\n")


PAIRS = ("rxdp_rxdm", "rxd_rxdp", "rxd_rxdm")
CASE_SE = "e4_x13_jk"
CASE_DP = "e4_x13_kj"
CASE_DM_JK = "e4_x20_jk"
CASE_DM_KJ = "e4_x13_kj"
SE, DP, DMK = skew("rxdp_rxdm", CASE_SE), skew("rxd_rxdp", CASE_DP), skew("rxd_rxdm", CASE_DM_KJ)
TT, SS, FF = "tt_27c_3.30v", "ss_125c_2.97v", "ff_-40c_3.63v"

SYNTHETIC = f"""# Record 20261224-000000-abc1234

- **Record ID**: 20261224-000000-abc1234
- **Result**:

  | corner-id | dly_rxdp_fall_spb_jk_ns | pad_rxdp_fall_spb_jk_ns | {SE} | {DP} | {skew('rxd_rxdm', CASE_DM_JK)} | {DMK} | pass/fail |
  |---|---|---|---|---|---|---|---|
  | `{TT}` | 10.2419 | 10.2418 | 8.41257 | -4.69 | 14.448 | n/a | PASS |
  | `{SS}` | 13.8426 | 13.3426 | 12.1547 | -4.91356 | 14.1 | -12.1218 | PASS |
  | `{FF}` | 9 | 9.5 | 7.5 | -3.25 | 15 | -11 | ERROR - missing |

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

#: one skew with no value at one corner, one with none at two, one with none
#: at two of three; RXD not switching in one case; sw not known in another
HOLED = record(
    ["dly_rxdp_fall_spb_jk_ns", "pad_rxdp_fall_spb_jk_ns", SE, DP, DMK, f"sw_{CASE_SE}", f"sw_{CASE_DP}",
     f"sw_{CASE_DM_JK}", "switch_err", "st_j2421_se_code", "st_j2421_rxd_bit", "st_j2421_rxd_v"],
    (TT, {"dly_rxdp_fall_spb_jk_ns": 10.2419, "pad_rxdp_fall_spb_jk_ns": 10.2418, SE: 8.41257, DP: -4.69,
          f"sw_{CASE_SE}": 7, f"sw_{CASE_DP}": 7, f"sw_{CASE_DM_JK}": 7, "switch_err": 0,
          "st_j2421_se_code": 3, "st_j2421_rxd_bit": 1, "st_j2421_rxd_v": 3.3}, "PASS"),
    (SS, {"dly_rxdp_fall_spb_jk_ns": 13.8426, DMK: -12.1218, f"sw_{CASE_SE}": 7, f"sw_{CASE_DP}": 3,
          f"sw_{CASE_DM_JK}": 7, "switch_err": 4, "st_j2421_se_code": 3, "st_j2421_rxd_bit": 1,
          "st_j2421_rxd_v": 2.97}, "FAIL — switch_err max=0 (got 4)"),
    (FF, {"pad_rxdp_fall_spb_jk_ns": 9.5, SE: 7.5, f"sw_{CASE_DP}": 7, f"sw_{CASE_DM_JK}": 7, "switch_err": 0,
          "st_j2421_se_code": 3, "st_j2421_rxd_bit": 1, "st_j2421_rxd_v": 3.63}, "ERROR — missing"))

#: the single-ended pair's skew has no value at any corner
EMPTY_SE = record(
    [SE, DP, f"sw_{CASE_SE}", f"sw_{CASE_DP}"],
    (TT, {DP: -4.69, f"sw_{CASE_SE}": 7, f"sw_{CASE_DP}": 7}, "PASS"),
    (SS, {DP: -4.91356, f"sw_{CASE_SE}": 7, f"sw_{CASE_DP}": 7}, "PASS"))


def whole(corner, se, vdd):
    """A corner at which every measurement the summary reads has a value and passes."""
    cells = {SE: se, skew("rxd_rxdp", CASE_SE): -se / 2, skew("rxd_rxdm", CASE_SE): se / 2, f"sw_{CASE_SE}": 7}
    for name in WHOLE_NAMES:
        if name.startswith("dly_"):
            cells[name] = 5.0
        elif name.startswith("pad_"):
            cells[name] = 5.0001
        elif name.startswith("st_"):
            k = "k2124" in name
            cells[name] = {"se_code": 3, "rxd_bit": 0 if k else 1, "rxdp_v": vdd, "rxdm_v": vdd,
                           "rxd_v": 0.001 if k else vdd}[name.split("_", 2)[2]]
    cells.update(zip(summary_mod.CHECKS, (0, 0, -0.01, 0.1, -1.5, 1.6, -0.7, 0.6)))
    return corner, cells, "PASS"


WHOLE_NAMES = (
    [SE, skew("rxd_rxdp", CASE_SE), skew("rxd_rxdm", CASE_SE), f"sw_{CASE_SE}"]
    + [f"{kind}_{output}_{edge}_{case}_ns"
       for case, edges in (("spb_jk", ("fall", "rise")), ("spb_kj", ("rise", "fall")))
       for kind in ("dly", "pad") for output, edge in zip(OUTPUTS, (edges[0], edges[1], edges[0]))]
    + [f"st_{case}_{field}" for case in ("j2421", "k2124") for field in summary_mod.STATIC_FIELDS]
    + list(summary_mod.CHECKS))
WHOLE = record(WHOLE_NAMES, whole(TT, 8.41257, 3.3), whole(SS, 12.1547, 2.97))


def captured(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        status = summary_mod.main(argv)
    return status, out.getvalue()


def data_of(text):
    """What ``build`` derives from a record text, without the shared-pad-bus comparison."""
    rows = summary_mod.parse_result_table(text)[1]
    reference = summary_mod.reference_comparison(rows, [])
    return {"skew": summary_mod.skew_summary(rows), "reference": reference,
            "left_out": summary_mod.left_out(rows, reference),
            "static": summary_mod.static_states(rows), "checks": summary_mod.check_ranges(rows),
            "verdicts": summary_mod.parse_verdicts(text)}


def lines_of(text):
    return summary_mod.render_block(data_of(text), "r.md").splitlines()


class SkewSummaryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.record = Path(self.tmp.name) / "20261224-000000-abc1234.md"
        self.record.write_text(SYNTHETIC)
        self.shared = Path(self.tmp.name) / "shared.md"
        self.shared.write_text(SHARED)
        self.shared_args = ["--shared-pad-bus", str(self.shared)]

    def test_result_table_is_parsed_with_n_a_as_missing(self):
        names, rows = summary_mod.parse_result_table(SYNTHETIC)
        self.assertEqual(6, len(names))
        self.assertEqual([TT, SS, FF], [c for c, _ in rows])
        self.assertIsNone(rows[0][1][DMK])
        self.assertEqual(9.0, rows[2][1]["dly_rxdp_fall_spb_jk_ns"])

    def test_worst_per_pair_carries_sign_corner_and_case(self):
        pairs = {p["pair"]: p for p in summary_mod.skew_summary(summary_mod.parse_result_table(SYNTHETIC)[1])["pairs"]}
        self.assertEqual([f"skew_{p}" for p in PAIRS], list(pairs))
        se, dp, dm = (pairs[f"skew_{p}"] for p in PAIRS)
        self.assertEqual((7.5, FF, SE), (se["min_ns"], se["min_corner"], se["min_case"]))
        self.assertEqual((12.1547, SS), (se["max_ns"], se["max_corner"]))
        self.assertEqual((-4.91356, SS), (dp["min_ns"], dp["min_corner"]))
        self.assertEqual((-3.25, FF), (dp["max_ns"], dp["max_corner"]))
        self.assertEqual((-12.1218, SS, DMK), (dm["min_ns"], dm["min_corner"], dm["min_case"]))
        self.assertEqual((15.0, skew("rxd_rxdm", CASE_DM_JK)), (dm["max_ns"], dm["max_case"]))

    def test_block_has_table_rows_and_script_lines(self):
        lines = summary_mod.render_block(summary_mod.build(self.record, self.shared), "r.md").splitlines()
        self.assertIn(f"| `skew_rxdp_rxdm` | 7.5000 | `{FF}` | `{SE}` | 12.1547 | `{SS}` | `{SE}` |", lines)
        self.assertIn(f"| `{DMK}` | -12.1218 | `{SS}` | -11.0000 | `{FF}` |", lines)
        self.assertIn(f"skew_summary pair=skew_rxdp_rxdm min_ns=7.5 min_corner={FF} min_case={SE} "
                      f"max_ns=12.1547 max_corner={SS} max_case={SE}", lines)
        self.assertIn(f"skew_case measurement={skew('rxd_rxdm', CASE_DM_JK)} min_ns=14.1 min_corner={SS} "
                      f"max_ns=15 max_corner={FF}", lines)
        text = "\n".join(lines)
        self.assertIn("No pass limit is applied to any of these numbers: DR-0003 has not set one", text)
        self.assertIn("over the 3 corners", text)

    def test_reference_comparison_reads_both_references_and_the_shared_pad_record(self):
        rows = summary_mod.reference_comparison(
            summary_mod.parse_result_table(SYNTHETIC)[1], summary_mod.parse_result_table(SHARED)[1])
        self.assertEqual([("spb_jk", o) for o in OUTPUTS] + [("spb_kj", o) for o in OUTPUTS],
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
        self.assertEqual([], rxdp["excluded"])
        self.assertEqual([TT, SS, FF], rows[1]["excluded"])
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


class LeftOutTest(unittest.TestCase):
    """What the tables leave out is named, never dropped silently."""

    def test_skew_without_a_value_keeps_its_row_and_names_its_corners(self):
        data = data_of(HOLED)
        case = [p for p in data["skew"]["pairs"] if p["pair"] == "skew_rxd_rxdp"][0]["cases"][0]
        self.assertEqual(DP, case["measurement"])
        self.assertEqual((1, [SS, FF]), (case["corners"], data["left_out"]["n_a"][DP]))
        self.assertEqual((-4.69, TT, -4.69, TT),
                         (case["min_ns"], case["min_corner"], case["max_ns"], case["max_corner"]))
        self.assertEqual({SE: [SS], DP: [SS, FF], DMK: [TT, FF],
                          "dly_rxdp_fall_spb_jk_ns": [FF], "pad_rxdp_fall_spb_jk_ns": [SS]}, data["left_out"]["n_a"])
        self.assertEqual(5, data["left_out"]["skew_n_a"])
        lines = lines_of(HOLED)
        self.assertIn(f"| `{DP}` | -4.6900 | `{TT}` | -4.6900 | `{TT}` |", lines)
        self.assertIn(f"| `{DMK}` | `{TT}`, `{FF}` |", lines)
        self.assertIn("| `pad_rxdp_fall_spb_jk_ns` | `ss_125c_2.97v` |", lines)
        self.assertIn(f"left_out_n_a measurement={DMK} corners={TT},{FF}", lines)
        self.assertNotIn("None. Every output switched", "\n".join(lines))

    def test_a_skew_with_no_value_anywhere_is_reported_as_n_a(self):
        pair = data_of(EMPTY_SE)["skew"]["pairs"][0]
        self.assertEqual(("skew_rxdp_rxdm", SE), (pair["pair"], pair["cases"][0]["measurement"]))
        self.assertEqual([None, None, None, None], [pair[k] for k in ("min_ns", "min_corner", "max_ns", "max_corner")])
        self.assertEqual([None, None], [pair["min_case"], pair["max_case"]])
        self.assertEqual((0, [TT, SS]), (pair["cases"][0]["corners"], data_of(EMPTY_SE)["left_out"]["n_a"][SE]))
        lines = lines_of(EMPTY_SE)
        self.assertIn("| `skew_rxdp_rxdm` | n/a | n/a | n/a | n/a | n/a | n/a |", lines)
        self.assertIn(f"| `{SE}` | n/a | n/a | n/a | n/a |", lines)
        self.assertIn(f"skew_summary pair=skew_rxdp_rxdm min_ns=n/a min_corner=n/a min_case=n/a "
                      "max_ns=n/a max_corner=n/a max_case=n/a", lines)

    def test_outputs_that_did_not_switch_are_named_by_case_and_corner(self):
        left = data_of(HOLED)["left_out"]
        self.assertEqual([(CASE_SE, FF, None), (CASE_DP, SS, ["rxd"])],
                         [(u["case"], u["corner"], u["outputs"]) for u in left["unswitched"]])
        self.assertEqual(1, left["sw_unknown"])
        lines = lines_of(HOLED)
        self.assertIn(f"| `{CASE_DP}` | `{SS}` | `RXD` |", lines)
        self.assertIn(f"| `{CASE_SE}` | `{FF}` | not known: `sw_{CASE_SE}` is `n/a` |", lines)
        self.assertIn("left_out_coverage corners=3 skew_n_a=5 unswitched=1 sw_unknown=1", lines)
        self.assertIn(f"left_out_unswitched case={CASE_DP} corner={SS} outputs=rxd", lines)
        self.assertIn(f"left_out_unswitched case={CASE_SE} corner={FF} outputs=unknown", lines)

    def test_several_outputs_at_one_corner_share_a_row(self):
        text = record([SE, f"sw_{CASE_SE}"], (TT, {SE: 1.0, f"sw_{CASE_SE}": 2}, "FAIL"))
        left = data_of(text)["left_out"]
        self.assertEqual([(CASE_SE, TT, ["rxdp", "rxd"])], [(u["case"], u["corner"], u["outputs"]) for u in left["unswitched"]])
        self.assertIn(f"| `{CASE_SE}` | `{TT}` | `RXDP`, `RXD` |", lines_of(text))

    def test_complete_record_says_so(self):
        left = data_of(WHOLE)["left_out"]
        self.assertEqual(({}, [], 0, 0), (left["n_a"], left["unswitched"], left["sw_unknown"], left["skew_n_a"]))
        self.assertTrue(all(row["excluded"] == [] for row in data_of(WHOLE)["reference"]))
        lines = lines_of(WHOLE)
        self.assertIn("None. Every output switched in every dynamic case, and every corner has a value for every "
                      "measurement the tables above read.", lines)
        self.assertIn("left_out_coverage corners=2 skew_n_a=0 unswitched=0 sw_unknown=0", lines)
        self.assertEqual([], [l for l in lines if l.startswith(("left_out_n_a", "left_out_unswitched"))])
        self.assertIn("corner_verdicts pass=2 not_pass=0", lines)
        self.assertIn("Corner verdicts: all 2 PASS.", lines)

    def test_static_cases_report_the_state_of_all_three_outputs(self):
        lines = lines_of(WHOLE)
        self.assertIn("| 2.4 / 2.1 V | J | `j2421` | 3 to 3 | 1 to 1 | 2.97 to 3.3 | 2.97 to 3.3 | 2.97 to 3.3 |", lines)
        self.assertIn("| 2.1 / 2.4 V | K | `k2124` | 3 to 3 | 0 to 0 | 2.97 to 3.3 | 2.97 to 3.3 | 0.001 to 0.001 |", lines)
        self.assertIn("| 2.4 / 2.1 V | J | `j2421` | 3 to 3 | 1 to 1 | n/a | n/a | 2.97 to 3.63 |", lines_of(HOLED))

    def test_checks_give_their_range_over_the_corners_and_name_corners_not_pass(self):
        lines = lines_of(HOLED)
        self.assertIn("| `switch_err` | 0 | `tt_27c_3.30v` | 4 | `ss_125c_2.97v` |", lines)
        self.assertIn("| `nc_res_min_ps` | n/a | n/a | n/a | n/a |", lines)
        self.assertIn("corner_verdicts pass=1 not_pass=2", lines)
        self.assertIn(f"Corner verdicts: 1 of 3 PASS. Not PASS: `{SS}`: FAIL — switch_err max=0 (got 4); "
                      f"`{FF}`: ERROR — missing.", lines)
        self.assertEqual({TT: "PASS", SS: "FAIL — switch_err max=0 (got 4)", FF: "ERROR — missing"},
                         data_of(HOLED)["verdicts"])
        self.assertIn("| `nc_res_min_ps` | -0.01 | `tt_27c_3.30v` | -0.01 | `tt_27c_3.30v` |", lines_of(WHOLE))

    def test_json_carries_the_left_out_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "r.md"
            path.write_text(HOLED)
            status, out = captured([str(path), "--json"])
            self.assertEqual(0, status)
            data = json.loads(out)
        self.assertEqual(5, data["left_out"]["skew_n_a"])
        self.assertEqual(["rxd"], data["left_out"]["unswitched"][1]["outputs"])
        self.assertEqual([SS, FF], data["reference"][0]["excluded"])
        self.assertEqual([[3.0, TT], [3.0, SS], [3.0, FF]], data["static"][0]["se_code"])
        self.assertEqual([[4.0, SS]], [e for e in data["checks"]["switch_err"] if e[0] == 4.0])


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
