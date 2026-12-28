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
* ``degraded`` -- ``sw_stat_mismatch = 1`` plus a series DC offset of
  ``DEGRADED_OFFSET_V`` in the D+ leg of every receiver: the seeded known-bad
  variant `klt yield-samples --negative-control` needs. ``control`` is better
  than nominal, so its yield cannot degrade; this one pushes the input-referred
  threshold outside the ratified +/-200 mV limit, so a detector that works must
  see the yield fall. The limits are not touched. ``degraded`` (+offset) breaks
  the threshold and ``lo_*`` rows; the three ``hi_*`` rows (output high at
  +200 mV) stay in limits for it, so ``degraded_neg`` (-offset) is the known-bad
  variant for those.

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
It also records the expected digest of the PDK model library and of every file
it loads. The requests set ``options.stage_model_inputs`` so each fleet job
receives those files and hashes what it read.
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
# variant -> (sw_stat_mismatch, series offset in the D+ leg, volts)
DEGRADED_OFFSET_V = 0.25
VARIANTS = {
    "mismatch": (1, 0.0),
    "control": (0, 0.0),
    "degraded": (1, DEGRADED_OFFSET_V),
    "degraded_neg": (1, -DEGRADED_OFFSET_V),
}


def model_closure(lib: Path) -> dict[str, str]:
    """``{file name: sha256}`` of the model library and every file it loads.

    ``sm141064.ngspice`` is mostly ``.lib <file> <section>`` references; the
    device and mismatch cards live in the files it names.
    """
    digests: dict[str, str] = {}
    seen: set[Path] = set()
    pending = [lib]
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digests.setdefault(path.name, digest) != digest:
            raise SystemExit(f"model_closure: two different files named {path.name}")
        for line in raw.decode(errors="replace").splitlines():
            words = line.split()
            keyword = words[0].lower() if words else ""
            # `.lib <name>` alone opens a section; with two arguments it loads a file.
            if (keyword in (".include", ".inc") and len(words) > 1) or (keyword == ".lib" and len(words) > 2):
                pending.append(path.parent / words[1].strip("'\""))
    return dict(sorted(digests.items()))


def inject_offset(fragment: str, offset_v: float) -> str:
    """Insert a series DC source into each receiver's D+ leg (edp<k> VCVS)."""
    out, n = [], 0
    for line in fragment.splitlines():
        m = re.match(r"^(edp(\d+))\s+DP\d+\s+(CM\d+)\s+(.*)$", line, re.IGNORECASE)
        if m:
            name, k, cm, rest = m.groups()
            out.append(f"{name} DPI{k} {cm} {rest}")
            out.append(f"vos{k} DP{k} DPI{k} dc {offset_v!r}")
            n += 1
        else:
            out.append(line)
    if n == 0:
        raise SystemExit("inject_offset: no edp<k> D+ source found in the testbench fragment")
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
    model_files_sha256 = model_closure(pdk.model_lib)
    models_lib_sha256 = model_files_sha256[pdk.model_lib.name]
    manifest = json.loads((SOURCE_TB / "testbench" / "tb.json").read_text())
    for variant, (switch, offset_v) in VARIANTS.items():
        if args.variant and variant not in args.variant:
            continue
        d = args.workdir / variant
        d.mkdir(parents=True, exist_ok=True)
        deck = build_deck(tb, pdk, switch, offset_v)
        (d / "body.spice").write_bytes(deck.encode())
        provenance = {
            "variant": variant,
            "dut": tb.dut_path,
            "dut_sha256": tb.dut_sha256,
            "dut_provenance_class": tb.dut_provenance_class,
            "body_spice_sha256": hashlib.sha256(deck.encode()).hexdigest(),
            "models_lib_sha256": models_lib_sha256,
            "model_files_sha256": model_files_sha256,
        }
        (d / "deck-provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
        request = mc_requests.build_request(tb, pdk, manifest, args.n, args.seed, args.timeout_s)
        request["options"]["stage_model_inputs"] = True
        (d / "request.json").write_text(json.dumps(request, indent=2) + "\n")
        print(f"wrote {d}/request.json (sw_stat_mismatch={switch}, offset={offset_v} V, n={args.n}, seed={args.seed})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
