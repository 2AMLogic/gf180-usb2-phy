"""Reduce the crossover-referenced, extracted receiver measurements from #573."""

from dataclasses import dataclass
from itertools import product
from math import isfinite


class BudgetInputError(Exception):
    """A budget input is missing, unreadable or inconsistent."""


@dataclass(frozen=True)
class Observation:
    ns: float
    corner: str
    stimulus: str


@dataclass
class ReceiverSweep:
    # Each signed quantity has a measured minimum and maximum with witnesses.
    bounds: dict[str, tuple[Observation, Observation]]
    # Correlated (RXD, RXDP, RXDM) crossings after the pad crossover on each
    # measured transition, by PVT and direction. One entry per stimulus.
    se_triples: dict[str, dict[str, list[tuple[float, float, float]]]]
    # Earliest/latest RXD VDD/2 crossing after the pad crossover, by PVT.
    rxd_windows: dict[str, dict[str, tuple[float, float]]]


def reduce_corner(corner, cells, observations, se_triples):
    # Include the repeated 10 ns ramp as well as the four USB endpoints.
    stimuli = ("e4_x13", "e4_x20", "e20_x13", "e20_x20", "spb")

    def value(name):
        try:
            v = float(cells[name])
        except (KeyError, ValueError) as exc:
            raise BudgetInputError(f"{corner}: missing or non-numeric {name}") from exc
        if not isfinite(v):
            raise BudgetInputError(f"{corner}: non-finite {name}")
        return v

    def observe(quantity, ns, stimulus):
        observations.setdefault(quantity, []).append(Observation(ns, corner, stimulus))

    for case, polarity in (("j2421", 1), ("k2124", 0)):
        if value(f"st_{case}_rxd_bit") != polarity or value(f"st_{case}_se_code") != 3:
            raise BudgetInputError(f"{corner}: wrong static output state for {case}")

    rxd = {"jk": [], "kj": []}
    for stimulus, direction in product(stimuli, rxd):
        case = f"{stimulus}_{direction}"
        if value(f"sw_{case}") != 7:
            raise BudgetInputError(f"{corner}: incomplete output transitions for {case}")
        edge = "fall" if direction == "jk" else "rise"
        rxd[direction].append((value(f"dly_rxd_{edge}_{case}_ns"), case))
        gap = value(f"skew_rxdp_rxdm_{case}_ns")
        d_dp = value(f"skew_rxd_rxdp_{case}_ns")
        d_dm = value(f"skew_rxd_rxdm_{case}_ns")
        observe("rxdp_rxdm", gap, case)
        observe("rxd_rxdp", d_dp, case)
        observe("rxd_rxdm", d_dm, case)
        delay = rxd[direction][-1][0]
        se_triples[direction].append((delay, delay - d_dp, delay - d_dm))
        # Signed time both SEs are high (negative = both low).
        observe(f"se_overlap_{direction}", gap if direction == "jk" else -gap, case)
        observe(f"se_settle_{direction}", max(-d_dp, -d_dm), case)

    # Adjacent edges can have different slopes and crossovers on one die.
    for (fall, opening), (rise, closing) in product(rxd["jk"], rxd["kj"]):
        observe("rxd_fall_minus_rise", fall - rise, f"{opening} / {closing}")
    return {direction: (min(times)[0], max(times)[0]) for direction, times in rxd.items()}


def reduce_sweep(names, rows):
    expected = {f"{process}_{temp}c_{supply}v"
                for process, temp, supply in product(("tt", "ff", "ss", "fs", "sf"),
                                                     (-40, 27, 125), ("2.97", "3.30", "3.63"))}
    if {row[0] for row in rows} != expected or len(rows) != len(expected):
        raise BudgetInputError("receiver-skew requires one row at each of the 45 PVT points")

    observations = {}
    windows = {}
    se_triples = {}
    for row in rows:
        corner = row[0]
        cells = dict(zip(names, row))
        se_triples[corner] = {"jk": [], "kj": []}
        windows[corner] = reduce_corner(corner, cells, observations, se_triples[corner])

    def ns(observation):
        return observation.ns

    return ReceiverSweep({key: (min(values, key=ns), max(values, key=ns))
                          for key, values in observations.items()}, se_triples, windows)
