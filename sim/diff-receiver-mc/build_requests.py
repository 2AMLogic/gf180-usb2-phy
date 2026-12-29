#!/usr/bin/env python3
"""Emit `klt sim` Monte Carlo requests for the differential-receiver rows.

Statistical row classified in spec/decisions/0011-analog-statistical-rows.md:
the §4 differential input sensitivity (|D+ - D-| > 200 mV over a 0.8-2.5 V
common-mode range) is decided by MOS-pair mismatch, so the 45-corner matrix
alone cannot validate it. This script expresses the Monte Carlo campaign as
`klt sim` requests (`monte_carlo`, N samples per corner) that
`KLT_SIM_BACKEND=batch` sends to the Spot fleet. It only WRITES requests; it
never dispatches and never runs ngspice.

Four variants of the same request, differing in the deck's mismatch switch
and injected input offset:

* ``mismatch`` -- ``sw_stat_mismatch = 1``: the measurement campaign.
* ``control``  -- ``sw_stat_mismatch = 0``: the deterministic control.
  gf180mcu draws mismatch from ngspice's own RNG, so the control klt documents
  for such decks is the deck's own switch off; every sigma must be exactly 0.
* ``degraded`` -- ``sw_stat_mismatch = 1`` plus a differential input offset of
  ``DEGRADED_OFFSET_V`` in every receiver, +V/2 in series with D+ and -V/2 in
  series with D-: the seeded known-bad variant `klt yield-samples
  --negative-control` needs. ``control`` is better than nominal, so its yield
  cannot degrade; this one pushes the input-referred threshold outside the
  ratified +/-200 mV limit, so a detector that works must see the yield fall.
  The limits are not touched. ``degraded`` (+offset) breaks the threshold and
  ``lo_*`` rows; the three ``hi_*`` rows (output high at +200 mV) stay in
  limits for it, so ``degraded_neg`` (-offset) is the known-bad variant for
  those.

The offset is split across both legs rather than put in series with D+ alone.
A single-leg offset also lifts the common mode by V/2, and at the 2.5 V
common-mode point next to the 2.97 V rail the receiver's input-referred
threshold depends strongly on the absolute input voltage: a +0.25 V D+ leg
offset moved ``vth_cm250_mv`` at ``fs/2.970V/125C`` by -0.45 V, past the
bench's +/-0.5 V sweep, so the ``WHEN`` measurement errored instead of
failing the limit (#600). With the common mode held at the section 4 value the
receiver switches at the same input voltages as it does un-injected and the
threshold moves by the injected differential: -0.338 V at that point, inside
the sweep. Lowering a shared single-leg constant instead would not do: at
0.20 V the ``hi_*`` rows no longer leave their limits for ``degraded_neg``.

Process corners are the harness's five MOS corners crossed with the §8.1
temperature and supply axes (the same 45 points as
``sim/diff-receiver-sensitivity``), so the MC results are combined with, not
instead of, the process corners.

    python3 sim/diff-receiver-mc/build_requests.py WORKDIR [--n N] [--seed S] [--dut PATH]

``--dut`` swaps the netlist under test (the post-layout extraction) without
editing the testbench; without it the bench's own schematic netlist is used.
Each variant directory also gets ``deck-provenance.json``, which ties the DUT's
path and sha256 to the sha256 of the generated ``body.spice``: the DUT is
inlined, so a `klt` report alone does not say which netlist was simulated.
The requests set ``options.stage_model_inputs`` so each fleet job receives the
PDK model library and every file it loads, and hashes what it read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parent
REPO = SIM.parent
sys.path.insert(0, str(SIM))

from harness import mc_requests  # noqa: E402
from harness import testbench as tb_mod  # noqa: E402
from harness.pdk import find_pdk  # noqa: E402

SOURCE_TB = SIM / "diff-receiver-sensitivity"
# variant -> (sw_stat_mismatch, differential input offset D+ - D-, volts)
DEGRADED_OFFSET_V = 0.25
VARIANTS = {
    "mismatch": (1, 0.0),
    "control": (0, 0.0),
    "degraded": (1, DEGRADED_OFFSET_V),
    "degraded_neg": (1, -DEGRADED_OFFSET_V),
}

LEG = re.compile(r"^(ed[pm](\d+))\s+(D[PM])\d+\s+(CM\d+)\s+(.*)$", re.IGNORECASE)


def inject_offset(fragment: str, offset_v: float) -> str:
    """Insert a series DC source of +/-``offset_v``/2 into each receiver's D+ and D- legs.

    ``offset_v`` is the differential offset D+ - D- gains; the common mode
    (D+ + D-)/2 is what the bench's ``vcm<k>`` sets, as it is un-injected.
    """
    half = offset_v / 2
    out, legs = [], set()
    for line in fragment.splitlines():
        m = LEG.match(line)
        if m:
            name, k, leg, cm, rest = m.groups()
            leg = leg.upper()
            out.append(f"{name} {leg}I{k} {cm} {rest}")
            out.append(f"vos{leg[-1].lower()}{k} {leg}{k} {leg}I{k} dc {half if leg[-1] == 'P' else -half!r}")
            legs.add((k, leg[-1]))
        else:
            out.append(line)
    receivers = sorted({k for k, _ in legs})
    if not receivers or legs != {(k, side) for k in receivers for side in "PM"}:
        raise SystemExit("inject_offset: every receiver needs both its edp<k> and edm<k> source")
    return "\n".join(out)


def build_deck(tb, pdk, sw_stat_mismatch: int, offset_v: float = 0.0) -> str:
    """Self-contained deck: the fleet stages only the request's netlist."""
    fragment = mc_requests.strip_end(Path(tb.netlist).read_text()).rstrip()
    if offset_v:
        fragment = inject_offset(fragment, offset_v)
    return mc_requests.assemble_deck(
        "* diff-receiver-mc -- GENERATED by sim/diff-receiver-mc/build_requests.py, do not edit",
        tb, pdk, sw_stat_mismatch, fragment,
    )


def build_inputs(tb, pdk, variant: str, n: int, seed: int, timeout_s: int) -> tuple[str, dict]:
    """The deck and request of one variant; ``summarize.py`` rebuilds them to grade."""
    switch, offset_v = VARIANTS[variant]
    manifest = json.loads((SOURCE_TB / "testbench" / "tb.json").read_text())
    request = mc_requests.build_request(tb, pdk, manifest, n, seed, timeout_s)
    request["options"]["stage_model_inputs"] = True
    return build_deck(tb, pdk, switch, offset_v), request


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("workdir", type=Path)
    ap.add_argument("--n", type=int, default=mc_requests.DEFAULT_N, help="samples per corner point")
    ap.add_argument("--seed", type=int, default=mc_requests.DEFAULT_SEED)
    ap.add_argument("--timeout-s", type=int, default=mc_requests.DEFAULT_TIMEOUT_S,
                    help="options.timeout_s per unit (size from a measured fleet pilot)")
    ap.add_argument("--variant", choices=sorted(VARIANTS), action="append",
                    help="write only this variant (repeatable); default all")
    ap.add_argument("--dut", help="netlist under test (repo-relative or absolute); "
                    "default: the bench's own schematic netlist")
    args = ap.parse_args(argv)

    tb = tb_mod.load(SOURCE_TB, dut=args.dut)
    pdk = find_pdk()
    for variant, (switch, offset_v) in VARIANTS.items():
        if args.variant and variant not in args.variant:
            continue
        d = args.workdir / variant
        d.mkdir(parents=True, exist_ok=True)
        deck, request = build_inputs(tb, pdk, variant, args.n, args.seed, args.timeout_s)
        (d / "body.spice").write_bytes(deck.encode())
        provenance = {
            "variant": variant,
            "dut": tb.dut_path,
            "dut_sha256": tb.dut_sha256,
            "dut_provenance_class": tb.dut_provenance_class,
            "body_spice_sha256": hashlib.sha256(deck.encode()).hexdigest(),
        }
        (d / "deck-provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
        (d / "request.json").write_text(json.dumps(request, indent=2) + "\n")
        print(f"wrote {d}/request.json (sw_stat_mismatch={switch}, offset={offset_v} V, n={args.n}, seed={args.seed})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
