"""Exercise the proposed DR-0003 SYNC rule at the DR-0003 candidate tick rates.

The detector sees captured RXD, starting in idle J. On the first fall it
requires K again one tick later, credits a single K and waits for the rise.
That closing K-to-J edge resets the strobe. Every later RXD edge replaces
the pending strobe with one d ticks later; while RXD holds, repeat every N
ticks. An edge wins a tie. Match KJKJKJKK once; a mismatch drops the attempt.

The oracle knows the wire bits. The detector only knows captured edge ticks.
Equal downstream pipeline delays are removed from all three chains.
"""

import argparse
import json
from collections import Counter
from fractions import Fraction
from itertools import groupby, pairwise, product
from math import ceil
from pathlib import Path

import rx_phase_budget as budget

SYNC = "KJKJKJKK"
UI = Fraction(1000, 12)  # ns per full-speed bit


def phase_classes(boundaries):
    """Every coincidence and one representative of each intervening open cell."""
    stops = sorted({Fraction(0), Fraction(1), *(v % 1 for v in boundaries)})
    return [p for lo, hi in pairwise(stops) for p in (lo, (lo + hi) / 2)]


def observed_ticks(interval, phase):
    """Asynchronous capture, first tick at/after crossing or one tick later."""
    lo, hi = interval
    return range(ceil(lo - phase), ceil(hi - phase) + 2)


def run_strobes(start, end, first, d, n):
    """Clocked detector strobes in [start,end), independent of the oracle."""
    if first:
        return range(start + 1, min(start + 2, end))
    return range(start + d, end, n)


def advance_match(matched, level, strobes):
    """Consume this run of synchronized RXD. Return the tick of any new lock."""
    if matched < 0 or matched >= len(SYNC):
        return matched, None
    for tick in strobes:
        if level != SYNC[matched]:
            return -1, None
        matched += 1
        if matched == len(SYNC):
            return matched, tick
    return matched, None


def score_phase(levels, edges, apertures, n, d, valid):
    # Every edge can independently arrive anywhere in its observation window.
    # Merge equivalent detector states before trying the next capture tick.
    # -1 is an aborted attempt, 8 is acquisition. The false flag also catches
    # an acquisition on the wrong wire bit in an otherwise legal preamble.
    states = {tick: {0: 1} for tick in edges[0]}
    first_missed = recovery_error = False
    bit = 0
    for i, (level, wire_bits) in enumerate(levels):
        following = {}
        for end in edges[i + 1]:
            after = Counter()
            for start, matches in states.items():
                strobes = run_strobes(start, end, i == 0, d, n)
                if i == 0:
                    first_missed |= not strobes
                else:
                    recovery_error |= len(strobes) != wire_bits
                    for tick, (lo, hi) in zip(strobes, apertures[bit:bit + wire_bits]):
                        recovery_error |= not lo <= tick < hi
                for matched, paths in matches.items():
                    if i == 0 and not strobes:
                        matched = -1
                    matched, lock_tick = advance_match(matched, level, strobes)
                    if lock_tick is not None:
                        lo, hi = apertures[-1]
                        if not valid or not lo <= lock_tick < hi:
                            matched = len(SYNC) + 1  # keep this terminal outcome distinct
                    after[matched] += paths
            following[end] = after
        states = following
        bit += wire_bits
    outcomes = Counter()
    for matches in states.values():
        outcomes.update(matches)
    schedules = sum(outcomes.values())
    missed = schedules - outcomes[len(SYNC)] if valid else 0
    false = outcomes[len(SYNC) + 1]
    return {"phase_classes": 1, "first_k_missed": int(first_missed), "missed": int(missed > 0),
            "false": int(false > 0), "recovery_error": int(recovery_error),
            "capture_schedules": schedules, "missed_acquisitions": missed, "false_acquisitions": false}


def sweep_word(word, windows, source_ui, tick, d, n, jitter, distortion, fall_shift=0):
    """Cover continuous SOP placement, bounded delays and sampler phase at one PVT."""
    levels = [(level, len(list(bits))) for level, bits in groupby(word)]
    # Pad K-to-J closing edge is t=0. The first pad bit is nominal UI
    # +/- distortion at every endpoint. All later boundaries use the source
    # clock. The opposite first payload bit closes the last run.
    # Use an affine tick grid through a clock near mid-SYNC:
    # every tested tick is within the S1 seven-UI interval-error horizon.
    pad = [(-UI - distortion, -UI + distortion)]
    # Shift only subsequent J-to-K crossings. The K-to-J at t=0 and
    # the missing transition between equal final bits keep their source phase.
    boundaries_ns = []
    for i in range(1, len(word) + 1):
        previous = word[i - 1]
        changed = i == len(word) or word[i] != previous
        when = (i - 1) * source_ui + (fall_shift if changed and previous == "J" else 0)
        boundaries_ns.append(when)
        if changed:
            pad.append((when, when))
    intervals = []
    for i, (lo, hi) in enumerate(pad):
        delay_lo, delay_hi = windows["jk" if i % 2 == 0 else "kj"]
        intervals.append(((lo + delay_lo - jitter) / tick, (hi + delay_hi + jitter) / tick))
    # The independent timing oracle requires one strobe in each later
    # source-bit aperture, including the interior boundary with no RXD edge.
    # The first K has its own recognition criterion (two observed K samples).
    apertures = [(0, 0)] + [((lo + jitter) / tick, (hi - jitter) / tick)
                             for lo, hi in pairwise(boundaries_ns)]
    boundaries = [v for interval in intervals + apertures for v in interval]
    counts = Counter()
    for phase in phase_classes(boundaries):
        edges = [observed_ticks(interval, phase) for interval in intervals]
        aperture_ticks = [(ceil(lo - phase), ceil(hi - phase)) for lo, hi in apertures]
        counts.update(score_phase(levels, edges, aperture_ticks, n, d, word == SYNC))
    return counts


def se_capture_bounds(bounds, tick, jitter):
    # A signed gap from the rising SE to the falling SE is a both-high run.
    # For ideal sampling, ceil(gap / tick) bounds a signed difference of
    # capture indices. Charge interval error and independent one-tick slips.
    gaps = [b.ns for direction in ("jk", "kj") for b in bounds[f"se_overlap_{direction}"]]
    def max_ticks(span):
        # Capturing on a common monotone clock preserves analog edge order
        # until a chain slips. A negative span can only invert for one tick.
        if span <= 0:
            return 1
        return ceil((Fraction(str(span)) + jitter) / tick) + 1

    return {"se0_ticks": max_ticks(-min(gaps)), "se1_ticks": max_ticks(max(gaps))}


def se_code(at, direction, dp, dm):
    """Single-ended state across one J/K transition at capture ticks dp and dm."""
    dp_high = (at < dp) if direction == "jk" else (at >= dp)
    dm_high = (at >= dm) if direction == "jk" else (at < dm)
    return 2 * dp_high + dm_high


def exercise_se_strobes(offsets, tick, d):
    """Replay the measured triples at constant period with independent late captures."""
    totals = dict.fromkeys(("first_strobes", "first_se0", "first_se1", "data_strobes",
                            "data_se0", "data_se1", "qualified_se0"), 0)
    for direction, dp_ns, dm_ns in offsets:
        times = [Fraction(0), Fraction(str(dp_ns)) / tick, Fraction(str(dm_ns)) / tick]
        for phase in phase_classes(times):
            captures = [observed_ticks((v, v), phase) for v in times]
            for rxd, dp, dm in product(*captures):
                samples = [("data", rxd + d)]
                if direction == "jk":
                    samples.append(("first", rxd + 1))
                for kind, at in samples:
                    code = se_code(at, direction, dp, dm)
                    totals[kind + "_strobes"] += 1
                    totals[kind + "_se0"] += code == 0
                    totals[kind + "_se1"] += code == 3
                    totals["qualified_se0"] += code == 0 and se_code(at - 1, direction, dp, dm) == 0
    return totals


def sweep(skew, candidates, t):
    distortion = Fraction(str(t["first_bit_distortion_ns"].value))
    jitter = Fraction(str(t["s1_jitter_interval_ns"].value))
    rows = []
    for candidate in candidates:
        n = candidate.ticks
        d = budget.choose_d(candidate, skew, t)
        for grid, source, receiver in budget.clock_endpoints():
            tick = UI / (receiver * n)
            # Falling edges can depart from the ideal midpoint by D on top
            # of rising-edge jitter. Widen every tick by D, covering both
            # possible starting parities and duty that changes each cycle.
            duty = Fraction(0)
            if candidate.needs_duty_cycle_limit:
                frac = max(50 - t["s1_duty_min_pct"].value,
                           t["s1_duty_max_pct"].value - 50) / 100
                duty = Fraction(str(frac)) * (2 * tick + jitter)
            row = {"candidate": candidate.key, "d": d, "grid": grid, "ratio": str(source / receiver),
                   **se_capture_bounds(skew.sweep.bounds, tick, jitter + 2 * duty),
                   "se_strobes": exercise_se_strobes(skew.sweep.se_offsets, tick, d)}
            # Longest consecutive interval in these words is two UI.
            # Reserve its source-frequency displacement inside TJR1.
            source_ui = UI / source
            shift = Fraction(str(t["tjr_consecutive_ns"].value)) - 2 * abs(source_ui - UI)
            fixtures = (("nominal", SYNC, 0), ("early_falls", SYNC, -shift),
                        ("late_falls", SYNC, shift), ("wrong_eighth_bit", "KJKJKJKJ", 0))
            for name, word, fall_shift in fixtures:
                totals = Counter()
                for windows in skew.sweep.rxd_windows.values():
                    delays = {k: tuple(Fraction(str(v)) for v in times)
                              for k, times in windows.items()}
                    counts = sweep_word(word, delays, source_ui, tick, d, n, jitter + duty,
                                        distortion, fall_shift)
                    totals.update(counts)
                row[name] = totals
            rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skew-record", type=Path, default=Path(budget.DEFAULT_SKEW_RECORD))
    args = parser.parse_args()
    try:
        skew = budget.load_skew(args.skew_record)
        if not skew.sweep:
            raise budget.BudgetInputError("SYNC analysis needs the receiver-skew sweep from #573")
    except budget.BudgetInputError as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps({"skew_record": skew.record_id, "dut_sha256": skew.dut_sha256,
                      "rows": sweep(skew, budget.CANDIDATES, budget.terms())}, indent=2))


if __name__ == "__main__":
    main()
