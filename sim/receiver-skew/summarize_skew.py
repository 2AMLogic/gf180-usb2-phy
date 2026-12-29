#!/usr/bin/env python3
"""Worst receiver-output skew per pair, from a receiver-skew evidence record.

Reads the per-corner Result table of ``sim/receiver-skew/records/<id>.md`` and
prints the block that record embeds before its ``## Environment`` section:

* the most negative and the most positive ``skew_<a>_<b>_<case>_ns`` of each
  pair over every corner and dynamic case, with the corner and case of each,
* the same per pair and case over the corners,
* the reference-point comparison on the repeated shared-pad-bus (``spb``)
  cases,
* what those tables leave out, by name: every corner that has no value
  (``n/a``) for a measurement they read, and every output that did not
  switch, with its case and corner,
* the state of all three outputs in the two static cases, and
* the range of the bench's functional and harness-integrity checks over the
  corners, and the corner verdicts.

Read-only with respect to the record, except ``--embed``.

    python3 sim/receiver-skew/summarize_skew.py <record.md>          # the block
    python3 sim/receiver-skew/summarize_skew.py <record.md> --json    # the same data
    python3 sim/receiver-skew/summarize_skew.py <record.md> --check   # is the block embedded verbatim?
    python3 sim/receiver-skew/summarize_skew.py <record.md> --embed   # insert the block, before committing

No pass limit is applied to any number: DR-0003 has not set one.
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_SHARED_PAD_BUS = REPO / "sim" / "shared-pad-bus" / "records" / "20261229-180628-39ca034.md"
ANCHOR = "## Environment"
NOMINAL_CORNER = "tt_27c_3.30v"

PAIR_ORDER = ("rxdp_rxdm", "rxd_rxdp", "rxd_rxdm")
PAIR_RE = re.compile(r"^skew_(rxdp_rxdm|rxd_rxdp|rxd_rxdm)_(.+)_ns$")
#: repeated case -> (RXDP and RXD edge direction, RXDM edge direction)
SPB_CASES = (("spb_jk", "fall", "rise"), ("spb_kj", "rise", "fall"))
OUTPUTS = ("rxdp", "rxdm", "rxd")
#: output -> the bit sw_<case> sets when it changed side of VDD/2
SWITCH_BIT = {"rxdp": 1, "rxdm": 2, "rxd": 4}
SW_RE = re.compile(r"^sw_(.+)$")
#: static case -> D+ / D- levels and the line state they stand for
STATIC_CASES = (("j2421", "2.4 / 2.1 V", "J"), ("k2124", "2.1 / 2.4 V", "K"))
STATIC_FIELDS = ("se_code", "rxd_bit", "rxdp_v", "rxdm_v", "rxd_v")
CHECKS = ("switch_err", "state_err", "nc_res_min_ps", "nc_res_max_ps",
          "edge_dev_min_ps", "edge_dev_max_ps", "xv_dev_min_mv", "xv_dev_max_mv")

#: shared-pad-bus measurement that times the same output edge on the same
#: host drive, per spb case: output -> shared-pad-bus column
SHARED_PAD_BUS = {
    "spb_jk": {"rxdp": "t_host_k_a_dp_rxdp_ns", "rxdm": "t_host_k_a_dm_rxdm_ns",
               "rxd": "t_host_k_a_dp_rxd_ns"},
    "spb_kj": {"rxdp": "t_host_j_b_dp_rxdp_ns", "rxdm": None, "rxd": "t_host_j_b_dp_rxd_ns"},
}


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _result_table(text: str):
    """(header cells, one list of cells per data row) of the Result table."""
    lines = text.splitlines()
    for start, line in enumerate(lines):
        if line.lstrip().startswith("| corner-id |"):
            break
    else:
        raise ValueError("no '| corner-id |' Result table in the record")
    body = itertools.takewhile(lambda l: l.lstrip().startswith("|"), lines[start + 2:])
    return _cells(line), [_cells(l) for l in body]


def parse_result_table(text: str):
    """(measurement names, [(corner-id, {name: float | None})]) of the Result table."""
    header, rows = _result_table(text)
    names = header[1:-1]
    out = []
    for cells in rows:
        values = {}
        for name, cell in zip(names, cells[1:]):
            try:
                values[name] = float(cell)
            except ValueError:
                values[name] = None
        out.append((cells[0].strip("`"), values))
    return names, out


def parse_verdicts(text: str) -> dict[str, str]:
    """{corner-id: pass/fail cell} of the Result table."""
    header, rows = _result_table(text)
    return {cells[0].strip("`"): cells[-1] if len(cells) == len(header) else "n/a"
            for cells in rows}


def _names(rows) -> list[str]:
    return list(dict.fromkeys(name for _, values in rows for name in values))


def _column(rows, name: str) -> list[tuple[float, str]]:
    """[(value, corner)] of one measurement, over the corners that have it."""
    return [(values[name], corner) for corner, values in rows if values.get(name) is not None]


def _lo(entries):
    return min(entries, key=lambda e: e[0])


def _hi(entries):
    return max(entries, key=lambda e: e[0])


def _raw(value):
    return value


def _ns(value):
    return "n/a" if value is None else f"{value:.4f}"


def _g(value):
    return "n/a" if value is None else f"{value:.6g}"


def _c(value):
    return "n/a" if value is None else f"`{value}`"


def _p(value):
    return "n/a" if value is None else value


def _span(entries) -> str:
    """'min to max' over [(value, corner)], or 'n/a'."""
    return "n/a" if not entries else f"{_g(_lo(entries)[0])} to {_g(_hi(entries)[0])}"


def _minmax(entries, fmt=_raw) -> dict:
    """min and max of [(value, corner)] with their corners; ``None`` when there is no value."""
    if not entries:
        return {"min_ns": None, "min_corner": None, "max_ns": None, "max_corner": None}
    return {"min_ns": fmt(_lo(entries)[0]), "min_corner": _lo(entries)[1],
            "max_ns": fmt(_hi(entries)[0]), "max_corner": _hi(entries)[1]}


def skew_summary(rows):
    """Worst skews: per pair over all cases, and per pair and case, over the corners."""
    cases_of = {pair: [] for pair in PAIR_ORDER}
    samples = {}
    for name in _names(rows):
        match = PAIR_RE.match(name)
        if not match:
            continue
        pair, case = match.groups()
        if case not in cases_of[pair]:
            cases_of[pair].append(case)
        samples[(pair, case)] = _column(rows, name)
    pairs = []
    for pair in PAIR_ORDER:
        if not cases_of[pair]:
            continue
        per_case = [{"measurement": f"skew_{pair}_{case}_ns", "corners": len(samples[(pair, case)]),
                     **_minmax(samples[(pair, case)])} for case in cases_of[pair]]
        lows = [c for c in per_case if c["min_ns"] is not None]
        highs = [c for c in per_case if c["max_ns"] is not None]
        low = min(lows, key=lambda c: c["min_ns"]) if lows else {}
        high = max(highs, key=lambda c: c["max_ns"]) if highs else {}
        pairs.append({
            "pair": f"skew_{pair}",
            "min_ns": low.get("min_ns"), "min_corner": low.get("min_corner"),
            "min_case": low.get("measurement"),
            "max_ns": high.get("max_ns"), "max_corner": high.get("max_corner"),
            "max_case": high.get("measurement"),
            "cases": per_case,
        })
    return {"pairs": pairs, "corners": len(rows)}


def reference_comparison(rows, shared_rows):
    """The spb cases under both references, plus the shared-pad-bus record's numbers."""
    shared = dict(shared_rows).get(NOMINAL_CORNER, {})
    nominal = dict(rows).get(NOMINAL_CORNER, {})
    out = []
    for case, direction, dm_direction in SPB_CASES:
        for output in OUTPUTS:
            edge = dm_direction if output == "rxdm" else direction
            dly = f"dly_{output}_{edge}_{case}_ns"
            pad = f"pad_{output}_{edge}_{case}_ns"
            deltas = [(values[dly] - values[pad], corner) for corner, values in rows
                      if values.get(dly) is not None and values.get(pad) is not None]
            kept = {corner for _, corner in deltas}
            column = SHARED_PAD_BUS[case][output]
            out.append({
                "case": case, "output": output, "dly": dly, "pad": pad,
                "nominal_dly_ns": nominal.get(dly), "nominal_pad_ns": nominal.get(pad),
                "delta_min_ns": _lo(deltas)[0] if deltas else None,
                "delta_max_ns": _hi(deltas)[0] if deltas else None,
                "excluded": [corner for corner, _ in rows if corner not in kept],
                "shared_pad_bus": column, "shared_pad_bus_ns": shared.get(column) if column else None,
            })
    return out


def left_out(rows, reference=()):
    """What the tables leave out: ``n/a`` per measurement they read, and outputs that did not switch."""
    read = [name for name in _names(rows) if PAIR_RE.match(name)]
    for row in reference:
        read += [row["dly"], row["pad"]]
    n_a = {}
    for name in dict.fromkeys(read):
        corners = [corner for corner, values in rows if name in values and values[name] is None]
        if corners:
            n_a[name] = corners
    unswitched = []
    unknown = 0
    for name in _names(rows):
        match = SW_RE.match(name)
        if not match:
            continue
        case = match.group(1)
        for corner, values in rows:
            code = values.get(name)
            if code is None:
                unknown += 1
                unswitched.append({"case": case, "corner": corner, "outputs": None})
                continue
            missing = [o for o in OUTPUTS if not int(code) & SWITCH_BIT[o]]
            if missing:
                unswitched.append({"case": case, "corner": corner, "outputs": missing})
    return {"n_a": n_a, "unswitched": unswitched, "sw_unknown": unknown,
            "skew_n_a": sum(len(c) for name, c in n_a.items() if PAIR_RE.match(name))}


def static_states(rows) -> list[dict]:
    """Per static case, se_code, rxd_bit and the three settled output levels over the corners."""
    return [{"case": case, "levels": levels, "line_state": state,
             **{field: _column(rows, f"st_{case}_{field}") for field in STATIC_FIELDS}}
            for case, levels, state in STATIC_CASES]


def check_ranges(rows) -> dict[str, list[tuple[float, str]]]:
    """The bench's check measurements over the corners: name -> [(value, corner)]."""
    return {name: _column(rows, name) for name in CHECKS}


def build(record_path: Path, shared_path: Path | None) -> dict:
    text = record_path.read_text(encoding="utf-8")
    _, rows = parse_result_table(text)
    shared_rows = parse_result_table(shared_path.read_text(encoding="utf-8"))[1] if shared_path else []
    reference = reference_comparison(rows, shared_rows)
    return {
        "shared_id": (shared_path or DEFAULT_SHARED_PAD_BUS).stem,
        "skew": skew_summary(rows),
        "reference": reference,
        "left_out": left_out(rows, reference),
        "static": static_states(rows),
        "checks": check_ranges(rows),
        "verdicts": parse_verdicts(text),
    }


def render_block(data: dict, record_path: str) -> str:
    summary = data["skew"]
    reference = data["reference"]
    left = data["left_out"]
    unswitched = left["unswitched"]
    verdicts = data["verdicts"]
    not_pass = [corner for corner, verdict in verdicts.items() if verdict != "PASS"]
    lines = [
        "## Skew summary for DR-0003 gate 1 (issue #573)",
        "",
        f"Generated from the Result table above by `python3 sim/receiver-skew/summarize_skew.py {record_path}`; "
        "`--check` replays it. `skew_<a>_<b>_<case>_ns` is the VDD/2 crossing instant of output a minus "
        "that of output b, positive when a switches later, so no reference point on the pad enters it. "
        "A case is one transition: `e<edge>_x<crossover>_<jk|kj>` for the 10-90 % pad edge time in ns and "
        "the crossover voltage in tenths of a volt, or `spb` for the repeated shared-pad-bus case.",
        "",
        f"Worst over the {summary['corners']} corners and every dynamic case:",
        "",
        "| pair | most negative (ns) | corner | case | most positive (ns) | corner | case |",
        "|---|---|---|---|---|---|---|",
    ]
    for pair in summary["pairs"]:
        lines.append(
            f"| `{pair['pair']}` | {_ns(pair['min_ns'])} | {_c(pair['min_corner'])} | "
            f"{_c(pair['min_case'])} | {_ns(pair['max_ns'])} | {_c(pair['max_corner'])} | "
            f"{_c(pair['max_case'])} |"
        )
    lines += ["", "Each pair and case over the corners:", "",
              "| measurement | min (ns) | at corner | max (ns) | at corner |", "|---|---|---|---|---|"]
    for pair in summary["pairs"]:
        for case in pair["cases"]:
            lines.append(f"| `{case['measurement']}` | {_ns(case['min_ns'])} | {_c(case['min_corner'])} | "
                         f"{_ns(case['max_ns'])} | {_c(case['max_corner'])} |")
    lines += ["", "The same two tables in a script-readable form, then the counts of what they leave out "
              "(the section after the reference comparison names each):", "", "```"]
    for pair in summary["pairs"]:
        lines.append(
            f"skew_summary pair={pair['pair']} min_ns={_g(pair['min_ns'])} "
            f"min_corner={_p(pair['min_corner'])} min_case={_p(pair['min_case'])} "
            f"max_ns={_g(pair['max_ns'])} max_corner={_p(pair['max_corner'])} "
            f"max_case={_p(pair['max_case'])}"
        )
    for pair in summary["pairs"]:
        for case in pair["cases"]:
            lines.append(
                f"skew_case measurement={case['measurement']} min_ns={_g(case['min_ns'])} "
                f"min_corner={_p(case['min_corner'])} max_ns={_g(case['max_ns'])} "
                f"max_corner={_p(case['max_corner'])}"
            )
    lines.append(f"left_out_coverage corners={summary['corners']} skew_n_a={left['skew_n_a']} "
                 f"unswitched={sum(len(u['outputs']) for u in unswitched if u['outputs'] is not None)} "
                 f"sw_unknown={left['sw_unknown']}")
    for name, corners in left["n_a"].items():
        lines.append(f"left_out_n_a measurement={name} corners={','.join(corners)}")
    for u in unswitched:
        outputs = "unknown" if u["outputs"] is None else ",".join(u["outputs"])
        lines.append(f"left_out_unswitched case={u['case']} corner={u['corner']} outputs={outputs}")
    lines += [
        f"corner_verdicts pass={len(verdicts) - len(not_pass)} not_pass={len(not_pass)}",
        "```",
        "",
        "No pass limit is applied to any of these numbers: DR-0003 has not set one, and none is invented here.",
        "",
        "## Reference point: crossover instant against each pad's own VDD/2 crossing",
        "",
        "Every `dly_*` column is measured from the crossover instant, the time DP and DM cross, one instant "
        "per transition for all three receivers. The shared-pad-bus bench measures each receiver from its own "
        "pad's crossing of VDD/2 (RXD from DP). The `spb` cases repeat that bench's host drive, 10 ns linear "
        "ramps from 0 to 3.3 V behind 36 ohm with no offset between the pads, so there the two references "
        "differ only because VDD/2 is not mid-swing away from 3.3 V: a falling pad crosses VDD/2 (1.65 V - "
        "VDD/2) / 3.3 V x 10 ns after the crossover, which is 0 at 3.30 V, +0.5 ns at 2.97 V and -0.5 ns at "
        "3.63 V, and a rising pad the reverse. On the eight offset cases they differ by that and by half the "
        "pad offset, which the `ref_dp_<case>_ns` and `ref_dm_<case>_ns` columns give per corner: a pad-referenced "
        "delay is `dly` minus that. The last column is the shared-pad-bus record on the same corner; its DUT "
        "also carries the disabled driver and the D+ pull-up, so it is context, not a replay.",
        "",
        f"| measurement | `{NOMINAL_CORNER}`: crossover-referenced (ns) | pad-referenced (ns) | "
        f"difference (ns) | dly - pad over all corners (ns) | shared-pad-bus {data.get('shared_id', DEFAULT_SHARED_PAD_BUS.stem)} (ns) |",
        "|---|---|---|---|---|---|",
    ]
    for row in reference:
        diff = (None if row["nominal_dly_ns"] is None or row["nominal_pad_ns"] is None
                else row["nominal_dly_ns"] - row["nominal_pad_ns"])
        span = ("" if row["delta_min_ns"] is None
                else f"{_ns(row['delta_min_ns'])} to {_ns(row['delta_max_ns'])}")
        lines.append(
            f"| `{row['dly']}` / `{row['pad']}` | {_ns(row['nominal_dly_ns'])} | {_ns(row['nominal_pad_ns'])} | "
            f"{_ns(diff)} | {span} | {_ns(row['shared_pad_bus_ns'])} |"
        )
    lines += [
        "",
        "The shared-pad-bus record has no K-to-J column for RXDM (it times the K-to-SE0 edge instead).",
        "",
        "## Outputs that did not switch, and corners left out of the tables above",
        "",
        "A value of `n/a` is left out of the tables above. Each one in a measurement those tables read is named "
        "here, and so is each output that did not switch. `sw_<case>` has one bit per output that changed side "
        "of VDD/2 across the transition (1 `RXDP`, 2 `RXDM`, 4 `RXD`), so 7 means all three switched. An output "
        "without its bit has no crossing to time, so its `dly_*` and every skew that needs it are `n/a` at that "
        "corner.",
        "",
    ]
    if not unswitched and not left["n_a"]:
        lines += ["None. Every output switched in every dynamic case, and every corner has a value for every "
                  "measurement the tables above read.", ""]
    if unswitched:
        lines += ["| case | corner | output that did not switch |", "|---|---|---|"]
        for u in unswitched:
            what = (f"not known: `sw_{u['case']}` is `n/a`" if u["outputs"] is None
                    else ", ".join(f"`{o.upper()}`" for o in u["outputs"]))
            lines.append(f"| `{u['case']}` | `{u['corner']}` | {what} |")
        lines.append("")
    if left["n_a"]:
        lines += ["| measurement | corners left out (`n/a`) |", "|---|---|"]
        for name, corners in left["n_a"].items():
            lines.append(f"| `{name}` | {', '.join(_c(corner) for corner in corners)} |")
        lines.append("")
    lines += [
        "## Static cases: the state of all three outputs",
        "",
        "Settled levels, range over the corners. The bench's functional check (`state_err`, 0 where it holds) is "
        "that both single-ended outputs read 1 at both level pairs (`se_code` 3) while `RXD` reads 1 at "
        "2.4 / 2.1 V (J) and 0 at 2.1 / 2.4 V (K): the DR-0003 gate 1 question is whether `RXD` separates J "
        "from K where both single-ended receivers read 1.",
        "",
        "| D+ / D- | line state | case | `se_code` | `rxd_bit` (1 for J, 0 for K) | `RXDP` (V) | `RXDM` (V) | `RXD` (V) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for state in data["static"]:
        lines.append(f"| {state['levels']} | {state['line_state']} | `{state['case']}` | "
                     + " | ".join(_span(state[field]) for field in STATIC_FIELDS) + " |")
    lines += [
        "",
        "## The bench's functional and harness-integrity checks over the corners",
        "",
        "None of these is a spec limit. Their bounds are the `checks` of "
        "`sim/receiver-skew/testbench/tb.json`, and the Result table's pass/fail column applies them per "
        "corner. `nc_res_min_ps` and `nc_res_max_ps` are the negative control: over every dynamic case at "
        "that corner, the reported skew minus the skew against a copy of `RXDM` delayed by 1.0 ns, so the "
        "control holds when both stay within the stated 10 ps resolution.",
        "",
        "| measurement | min | at corner | max | at corner |",
        "|---|---|---|---|---|",
    ]
    for name, entries in data["checks"].items():
        if entries:
            lines.append(f"| `{name}` | {_g(_lo(entries)[0])} | `{_lo(entries)[1]}` | "
                         f"{_g(_hi(entries)[0])} | `{_hi(entries)[1]}` |")
        else:
            lines.append(f"| `{name}` | n/a | n/a | n/a | n/a |")
    lines.append("")
    if not_pass:
        lines += [f"Corner verdicts: {len(verdicts) - len(not_pass)} of {len(verdicts)} PASS. Not PASS: "
                  + "; ".join(f"`{corner}`: {verdicts[corner]}" for corner in not_pass) + ".", ""]
    else:
        lines += [f"Corner verdicts: all {len(verdicts)} PASS.", ""]
    return "\n".join(lines)


def embed(record_path: Path, shared_path: Path | None) -> str:
    """The record with the block inserted before ``## Environment`` (idempotent)."""
    text = record_path.read_text(encoding="utf-8")
    block = render_block(build(record_path, shared_path), _record_arg(record_path))
    if block in text:
        return text
    if text.count(ANCHOR) != 1:
        raise ValueError(f"{record_path}: expected exactly one '{ANCHOR}' line")
    return text.replace(ANCHOR, block + "\n" + ANCHOR, 1)


def _record_arg(record_path: Path) -> str:
    try:
        return record_path.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return record_path.as_posix()


def embedded_shared_pad_bus(record: Path) -> Path:
    """The shared-pad-bus record an embedded block already compares against.

    A committed record keeps replaying against the reference it was written
    with after DEFAULT_SHARED_PAD_BUS moves on; a record with no block yet
    gets the default.
    """
    found = re.search(r"shared-pad-bus (\d{8}-\d{6}-[0-9a-f]+) \(ns\)",
                      record.read_text(encoding="utf-8"))
    return DEFAULT_SHARED_PAD_BUS.with_name(f"{found[1]}.md") if found else DEFAULT_SHARED_PAD_BUS


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("record", type=Path, nargs="?", help="sim/receiver-skew/records/<id>.md")
    parser.add_argument("--shared-pad-bus", type=Path,
                        help="shared-pad-bus record for the reference comparison column")
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    parser.add_argument("--check", action="store_true",
                        help="exit 0 only if the record embeds the generated block verbatim")
    parser.add_argument("--embed", action="store_true",
                        help="write the block into the record before '## Environment' (before it is committed)")
    args = parser.parse_args(argv)
    if args.record is None:
        parser.error("a record path is required")
    chosen = args.shared_pad_bus or embedded_shared_pad_bus(args.record)
    shared = chosen if chosen.is_file() else None
    data = build(args.record, shared)
    if args.json:
        print(json.dumps({"record": args.record.name, **data}, indent=2))
        return 0
    block = render_block(data, _record_arg(args.record))
    if args.check:
        embedded = block in args.record.read_text(encoding="utf-8")
        print(f"{args.record}: block {'embedded verbatim' if embedded else 'NOT embedded'}")
        return 0 if embedded else 1
    if args.embed:
        args.record.write_text(embed(args.record, shared), encoding="utf-8")
        print(f"{args.record}: block embedded")
        return 0
    print(block)
    return 0


if __name__ == "__main__":
    sys.exit(main())
