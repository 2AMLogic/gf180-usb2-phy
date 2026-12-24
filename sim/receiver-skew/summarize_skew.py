#!/usr/bin/env python3
"""Worst receiver-output skew per pair, from a receiver-skew evidence record.

Reads the per-corner Result table of ``sim/receiver-skew/records/<id>.md`` and
prints the block that record embeds before its ``## Environment`` section:

* the most negative and the most positive ``skew_<a>_<b>_<case>_ns`` of each
  pair over every corner and dynamic case, with the corner and case of each,
* the same per pair and case over the corners, and
* the reference-point comparison on the repeated shared-pad-bus (``spb``)
  cases.

Read-only with respect to the record, except ``--embed``.

    python3 sim/receiver-skew/summarize_skew.py <record.md>          # the block
    python3 sim/receiver-skew/summarize_skew.py <record.md> --json    # the same data
    python3 sim/receiver-skew/summarize_skew.py <record.md> --check   # is the block embedded verbatim?
    python3 sim/receiver-skew/summarize_skew.py <record.md> --embed   # insert the block, before committing

No pass limit is applied to any number: DR-0003 has not set one.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_SHARED_PAD_BUS = REPO / "sim" / "shared-pad-bus" / "records" / "20261207-014325-684912b.md"
ANCHOR = "## Environment"
NOMINAL_CORNER = "tt_27c_3.30v"

PAIR_ORDER = ("rxdp_rxdm", "rxd_rxdp", "rxd_rxdm")
PAIR_RE = re.compile(r"^skew_(rxdp_rxdm|rxd_rxdp|rxd_rxdm)_(.+)_ns$")
#: repeated case -> (RXDP and RXD edge direction, RXDM edge direction)
SPB_CASES = (("spb_jk", "fall", "rise"), ("spb_kj", "rise", "fall"))
OUTPUTS = ("rxdp", "rxdm", "rxd")

#: shared-pad-bus measurement that times the same output edge on the same
#: host drive, per spb case: output -> shared-pad-bus column
SHARED_PAD_BUS = {
    "spb_jk": {"rxdp": "t_host_k_a_dp_rxdp_ns", "rxdm": "t_host_k_a_dm_rxdm_ns",
               "rxd": "t_host_k_a_dp_rxd_ns"},
    "spb_kj": {"rxdp": "t_host_j_b_dp_rxdp_ns", "rxdm": None, "rxd": "t_host_j_b_dp_rxd_ns"},
}


def parse_result_table(text: str):
    """(measurement names, [(corner-id, {name: float | None})]) of the Result table."""
    lines = text.splitlines()
    for start, line in enumerate(lines):
        if line.lstrip().startswith("| corner-id |"):
            break
    else:
        raise ValueError("no '| corner-id |' Result table in the record")
    header = [cell.strip() for cell in lines[start].strip().strip("|").split("|")]
    names = header[1:-1]
    rows = []
    for line in lines[start + 2:]:
        if not line.lstrip().startswith("|"):
            break
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        values = {}
        for name, cell in zip(names, cells[1:]):
            try:
                values[name] = float(cell)
            except ValueError:
                values[name] = None
        rows.append((cells[0].strip("`"), values))
    return names, rows


def _lo(entries):
    return min(entries, key=lambda e: e[0])


def _hi(entries):
    return max(entries, key=lambda e: e[0])


def skew_summary(rows):
    """Worst skews: per pair over all cases, and per pair and case, over the corners."""
    cases_of = {pair: [] for pair in PAIR_ORDER}
    samples = {}
    for corner, values in rows:
        for name, value in values.items():
            match = PAIR_RE.match(name)
            if not match or value is None:
                continue
            pair, case = match.groups()
            if case not in cases_of[pair]:
                cases_of[pair].append(case)
            samples.setdefault((pair, case), []).append((value, corner))
    pairs = []
    for pair in PAIR_ORDER:
        if not cases_of[pair]:
            continue
        per_case = []
        for case in cases_of[pair]:
            entries = samples[(pair, case)]
            per_case.append({
                "measurement": f"skew_{pair}_{case}_ns",
                "min_ns": _lo(entries)[0], "min_corner": _lo(entries)[1],
                "max_ns": _hi(entries)[0], "max_corner": _hi(entries)[1],
            })
        low = min(per_case, key=lambda c: c["min_ns"])
        high = max(per_case, key=lambda c: c["max_ns"])
        pairs.append({
            "pair": f"skew_{pair}",
            "min_ns": low["min_ns"], "min_corner": low["min_corner"], "min_case": low["measurement"],
            "max_ns": high["max_ns"], "max_corner": high["max_corner"], "max_case": high["measurement"],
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
            column = SHARED_PAD_BUS[case][output]
            out.append({
                "case": case, "output": output, "dly": dly, "pad": pad,
                "nominal_dly_ns": nominal.get(dly), "nominal_pad_ns": nominal.get(pad),
                "delta_min_ns": _lo(deltas)[0] if deltas else None,
                "delta_max_ns": _hi(deltas)[0] if deltas else None,
                "shared_pad_bus": column, "shared_pad_bus_ns": shared.get(column) if column else None,
            })
    return out


def _ns(value):
    return "n/a" if value is None else f"{value:.4f}"


def _g(value):
    return "n/a" if value is None else f"{value:.6g}"


def render_block(summary, reference, record_path):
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
            f"| `{pair['pair']}` | {_ns(pair['min_ns'])} | `{pair['min_corner']}` | "
            f"`{pair['min_case']}` | {_ns(pair['max_ns'])} | `{pair['max_corner']}` | `{pair['max_case']}` |"
        )
    lines += ["", "Each pair and case over the corners:", "",
              "| measurement | min (ns) | at corner | max (ns) | at corner |", "|---|---|---|---|---|"]
    for pair in summary["pairs"]:
        for case in pair["cases"]:
            lines.append(f"| `{case['measurement']}` | {_ns(case['min_ns'])} | `{case['min_corner']}` | "
                         f"{_ns(case['max_ns'])} | `{case['max_corner']}` |")
    lines += ["", "The same two tables in a script-readable form:", "", "```"]
    for pair in summary["pairs"]:
        lines.append(
            f"skew_summary pair={pair['pair']} min_ns={_g(pair['min_ns'])} min_corner={pair['min_corner']} "
            f"min_case={pair['min_case']} max_ns={_g(pair['max_ns'])} max_corner={pair['max_corner']} "
            f"max_case={pair['max_case']}"
        )
    for pair in summary["pairs"]:
        for case in pair["cases"]:
            lines.append(
                f"skew_case measurement={case['measurement']} min_ns={_g(case['min_ns'])} "
                f"min_corner={case['min_corner']} max_ns={_g(case['max_ns'])} max_corner={case['max_corner']}"
            )
    lines += [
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
        "difference (ns) | dly - pad over all corners (ns) | shared-pad-bus 20261207-014325-684912b (ns) |",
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
    ]
    return "\n".join(lines)


def build(record_path: Path, shared_path: Path | None):
    text = record_path.read_text(encoding="utf-8")
    _, rows = parse_result_table(text)
    shared_rows = parse_result_table(shared_path.read_text(encoding="utf-8"))[1] if shared_path else []
    summary = skew_summary(rows)
    reference = reference_comparison(rows, shared_rows)
    return text, summary, reference


def embed(record_path: Path, shared_path: Path | None) -> str:
    """The record with the block inserted before ``## Environment`` (idempotent)."""
    text, summary, reference = build(record_path, shared_path)
    block = render_block(summary, reference, _record_arg(record_path))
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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("record", type=Path, nargs="?", help="sim/receiver-skew/records/<id>.md")
    parser.add_argument("--shared-pad-bus", type=Path, default=DEFAULT_SHARED_PAD_BUS,
                        help="shared-pad-bus record for the reference comparison column")
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    parser.add_argument("--check", action="store_true",
                        help="exit 0 only if the record embeds the generated block verbatim")
    parser.add_argument("--embed", action="store_true",
                        help="write the block into the record before '## Environment' (before it is committed)")
    args = parser.parse_args(argv)
    if args.record is None:
        parser.error("a record path is required")
    shared = args.shared_pad_bus if args.shared_pad_bus.is_file() else None
    if args.json:
        _, summary, reference = build(args.record, shared)
        print(json.dumps({"record": args.record.name, "skew": summary, "reference": reference}, indent=2))
        return 0
    block = render_block(*build(args.record, shared)[1:], _record_arg(args.record))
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
