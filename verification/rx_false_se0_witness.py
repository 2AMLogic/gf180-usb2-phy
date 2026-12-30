"""Replay the gate 1 witness where the SE0 qualifier vetoes the first K.

One ngspice run at TT / -40 C / 3.63 V on the #573 extracted three-receiver
DUT, 36 ohm per pad, 50 ps maximum step. The first J-to-K pair is monotone,
with 19.8 ns (10-90 %) edges crossing at 1.31 V and 53 ns. Later SYNC
transitions are 5 ns ramps centered on H+ source bit boundaries. The PDK
comes from GF180_MODELS (`source sim/env.sh`). The captured edges are then
scored at H+, 144 MHz, d=5, with a tick at 62.600 ns, no jitter and every
capture on time.
"""

import os
import subprocess
import sys
import tempfile
from fractions import Fraction
from math import ceil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import rx_phase_budget as budget
import rx_sync_acquisition as sync

DUT = ROOT / "layout/analog/extracted/receivers_dut_extracted.spice"
_, SOURCE, RECEIVER = next(budget.clock_endpoints())  # H+
SOURCE_UI = float(sync.UI / SOURCE)
TICK = sync.UI / (12 * RECEIVER)
TICK_AT_9 = Fraction("62.6")
# First J-to-K pair. Both pads then hold K.
DP = "0 3.3 48n 3.3 50n 2.97 52n 1.34 53n 1.31 54n 1.00 67.8n 0.99 69.8n 0.33 71.8n 0"
DM = "0 0 48n 0 50n 0.33 52n 1.28 53n 1.31 54n 1.34 67.8n 1.36 69.8n 2.97 71.8n 3.3"
# SYNC boundaries after the opening, in source UI. None between the final KK;
# boundary 8 is the toggling first payload bit.
BOUNDARIES = (1, 2, 3, 4, 5, 6, 8)
# RXD edges in time order, then the two SE edges of the first transition.
CROSSINGS = tuple((f"rxd{i}", "rxd", ("fall", "rise")[i % 2], i // 2 + 1) for i in range(8)) + (
    ("rxdp_fall", "rxdp", "fall", 1), ("rxdm_rise", "rxdm", "rise", 1))


def stimulus():
    dp, dm = DP, DM
    for i, boundary in enumerate(BOUNDARIES):
        start = 53 + boundary * SOURCE_UI - 2.5
        old = 3.3 * (i % 2)  # D+ level before this crossing
        dp += f" {start:.6f}n {old} {start + 5:.6f}n {3.3 - old:.1f}"
        dm += f" {start:.6f}n {3.3 - old:.1f} {start + 5:.6f}n {old}"
    return dp, dm


def deck(models):
    libs = "\n".join(f'.lib "{models}/sm141064.ngspice" {section}' for section in
                     ("typical", "res_typical", "bjt_typical", "diode_typical",
                      "moscap_typical", "mimcap_typical"))
    measures = "\n".join(f"meas tran {name} WHEN v({node})=1.815 {edge}={count} TD=45n"
                         for name, node, edge, count in CROSSINGS)
    dp, dm = stimulus()
    return f"""* rx gate 1 false-SE0 witness
.include "{models}/design.ngspice"
{libs}
.include "{DUT}"
.temp -40
.options reltol=1e-5
vsup VDD 0 dc 3.63
vhdp HDP 0 pwl({dp})
vhdm HDM 0 pwl({dm})
rhdp HDP DP 36
rhdm HDM DM 36
Xrxp VDD 0 DP RXDP se_receiver_dp
Xrxm VDD 0 DM RXDM se_receiver_dm
Xrxd VDD 0 DP DM RXD differential_receiver
.control
tran 50p 750n 0 50p
{measures}
.endc
.end
"""


def capture(ns):
    """Tick index of an on-time capture: the first tick at or after `ns`."""
    return 9 + ceil((Fraction(str(ns)) - TICK_AT_9) / TICK)


def score(found):
    """RXD-only SYNC score and the qualifier's two samples at the confirmation."""
    rxd = [capture(found[f"rxd{i}"]) for i in range(8)]
    levels = [(level, 1) for level in "KJKJKJ"] + [("K", 2)]
    unbounded = [(-100, 200)] * len(sync.SYNC)
    result = sync.score_phase(levels, [[tick] for tick in rxd], unbounded, 12, 5, True)
    dp, dm = capture(found["rxdp_fall"]), capture(found["rxdm_rise"])
    confirm = sync.run_strobes(rxd[0], rxd[1], True, 5, 12)[0]
    codes = [sync.se_code(at, "jk", dp, dm) for at in (confirm - 1, confirm)]
    return rxd, confirm, codes, result


def main():
    models = os.environ.get("GF180_MODELS")
    if not models:
        sys.exit("GF180_MODELS is unset; run `source sim/env.sh` first")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "witness.spice"
        path.write_text(deck(models))
        run = subprocess.run(["ngspice", "-b", str(path)], cwd=tmp, capture_output=True,
                             text=True, timeout=900)
    names = [name for name, *_ in CROSSINGS]
    found = {fields[0]: float(fields[2]) * 1e9
             for fields in map(str.split, run.stdout.splitlines())
             if len(fields) > 2 and fields[0] in names and fields[1] == "="}
    if set(found) != set(names):
        sys.exit(f"ngspice did not report every crossing\n{run.stdout[-3000:]}{run.stderr[-3000:]}")
    for name in names:
        print(f"{name}_ns = {found[name]:.3f}")
    print(f"false_se0_ns = {found['rxdm_rise'] - found['rxdp_fall']:.3f}")
    rxd, confirm, codes, result = score(found)
    print(f"rxd_capture_ticks = {rxd}")
    print(f"first_k_confirmation_tick = {confirm}")
    print(f"se_codes_at_confirmation_pair = {codes}  # 2*RXDP + RXDM; 0 is SE0")
    for key in ("first_k_missed", "missed_acquisitions", "recovery_error"):
        print(f"rxd_only_{key} = {result[key]}")


if __name__ == "__main__":
    main()
