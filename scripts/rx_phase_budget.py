#!/usr/bin/env python3
"""Receive phase-error budget for DR-0003 gate 1 (issues #572 and #609).

DR-0003's "Phase-error budget" is a hand analysis with the receiver skew
left out. This script computes the budget from a committed skew record so
gate 1 has a number that can be re-run when the characterization changes
(#573).

Intended strobe (DR-0003, "Phase-error budget"). The receiver re-centers its phase
counter on every J/K transition and samples `d` fast ticks after the tick
that first sees the transition. With `u` ticks of detection uncertainty the
data sample lands in `(d, d + u]` ticks after the transition as the input
synchronizer sees it. With `T_f` the fast-clock period:

    early margin  E = d * T_f              strobe after the reference edge
    late margin   L = (N - d - u) * T_f    strobe before the next boundary

The S1 clock allowance (1.0 ns, once: the interval bound covers
the strobe displacement) comes off both sides. Receiver skew comes
off the late side only, because the reference edge opens the eye and the
next transition closes it sooner or later by the difference between the two
polarities' receiver delays. Whichever polarity has the shorter bit cell loses
that difference, so for a J/K source of RXD the term is the magnitude
`abs(fall - rise)`, never the signed value.

The #573 budget also checks that each captured run produces exactly as many
strobes as wire bits. A long RXD interval can delay the next reset past a
repeat strobe. Receiver asymmetry can therefore cost margin on either side
of the strobe-count check. Paired crossings constrain two consecutive
intervals jointly, and the middle crossing starts a fresh strobe schedule.

Clock accountings:

    table-7-4       USB 2.0 Table 7-4 limits in the receiver's time base
                    (+/-20 ns consecutive, +/-12 ns paired). Source jitter,
                    source frequency error and the destination's own
                    frequency error are inside those limits and are not
                    subtracted.
    clock-explicit  USB 2.0 Table 7-9 limits at the receiver input (+/-18.5
                    and +/-9 ns) plus the receiver clock's drift over the
                    resynchronization interval, modeled explicitly. The
                    interval is 7 UI for both patterns: a rule that
                    re-centers on every transition never free-runs 14 UI.
    split-clock     Remove Table 7-4's source and destination frequency
                    shares, then apply the actual relative drift once.
                    Report all three comparisons at both host and both
                    two-clock stress endpoints for the #573 sweep. Retain
                    the historical frequency-only residuals for #572.

How each skew term enters, for a J/K source of RXD (DR-0003's proposal):

    abs(rxd fall - rise)       intended-strobe late margin and both
                               limits on spacing for the payload count
    dp_dm skew                SE0/SE1 qualification: how long the
                               single-ended outputs overlap low or high
    rxd_to_se skew             qualification only: how long the SE pair stays
                               transient after the RXD edge, and when SE0
                               appears at the SE outputs after the pad

`--zero-skew` is an explicit reproduction mode for DR-0003's hand figures.
It is never a fallback: without it a readable skew record is required.

The committed 864-case clock-tolerance matrix was measured on the 12 MHz,
one-sample-per-bit RTL, so it is compared with this model's N = 1 prediction
only and is not evidence for or against any oversampled candidate.

Usage:
    python3 scripts/rx_phase_budget.py [--skew-record PATH] [--zero-skew]
        [--matrix PATH | --no-matrix] [--duty-allowance-ns X] [--json]
Exit codes: 0 budget computed, 1 input error (missing or malformed skew
record, hash mismatch, matrix mismatch), 2 usage error.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import importlib.util
import json
import random
import re
import sys
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, isfinite
from pathlib import Path

from rx_receiver_sweep import BudgetInputError, ReceiverSweep, reduce_sweep

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SKEW_RECORD = "sim/receiver-skew/records/20261224-132401-f4194dc.md"
SHARED_PAD_RECORD = "sim/shared-pad-bus/records/20261207-014325-684912b.md"
DEFAULT_MATRIX = (
    "verification/records/utmi-framing-functional/artifacts/"
    "20261008-210900-2875d57/usb-rx-clock-tolerance-matrix.json"
)
MATRIX_SCHEMA = "usb-rx-clock-tolerance-matrix/1"

HOST_PPM = 500
FS_FUNCTION_PPM = 2500
DEVICE_PPM = 2500
HOST_ENDPOINT_RATIOS = (
    (1 + Fraction(HOST_PPM, 10**6)) / (1 - Fraction(FS_FUNCTION_PPM, 10**6)),
    (1 - Fraction(HOST_PPM, 10**6)) / (1 + Fraction(FS_FUNCTION_PPM, 10**6)),
)
STRESS_RATIOS = (Fraction(401, 399), Fraction(399, 401))


@dataclass(frozen=True)
class Term:
    name: str
    value: float
    unit: str
    source: str


def _rel_ppm(ratio: Fraction) -> float:
    return float((ratio - 1) * 10**6)


def terms() -> dict[str, Term]:
    """Every typed-in number the budget uses, with its source."""
    return {
        "ui_ns": Term("ui_ns", 1000.0 / 12.0, "ns",
                      "12 Mbps full-speed bit time; spec/usb2-device-phy.md §3"),
        "host_ppm": Term("host_ppm", float(HOST_PPM), "ppm",
                         "USB 2.0 §7.1.11 via DR-0003 'Host/device endpoints'"),
        "fs_function_ppm": Term("fs_function_ppm", float(FS_FUNCTION_PPM), "ppm",
                                "USB 2.0 §7.1.11 via DR-0003 'Host/device endpoints'"),
        "device_ppm": Term("device_ppm", float(DEVICE_PPM), "ppm",
                           "spec/usb2-device-phy.md §7 (flagged standard citation)"),
        "tjr_consecutive_ns": Term("tjr_consecutive_ns", 18.5, "ns",
                                   "USB 2.0 Table 7-9 TJR1 via DR-0003"),
        "tjr_paired_ns": Term("tjr_paired_ns", 9.0, "ns",
                              "USB 2.0 Table 7-9 TJR2 via DR-0003"),
        "t74_consecutive_ns": Term("t74_consecutive_ns", 20.0, "ns",
                                   "USB 2.0 Table 7-4 via DR-0003"),
        "t74_paired_ns": Term("t74_paired_ns", 12.0, "ns",
                              "USB 2.0 Table 7-4 via DR-0003"),
        "t74_dest_consecutive_ns": Term("t74_dest_consecutive_ns", 1.5, "ns",
                                        "USB 2.0 Table 7-4 destination frequency "
                                        "tolerance over 7 bit times, via DR-0003"),
        "t74_dest_paired_ns": Term("t74_dest_paired_ns", 3.0, "ns",
                                   "USB 2.0 Table 7-4 destination frequency "
                                   "tolerance over 14 bit times, via DR-0003"),
        "source_jitter_consecutive_ns": Term("source_jitter_consecutive_ns", 2.0, "ns",
                                             "USB 2.0 §7.1.13.1.1 via DR-0009"),
        "source_jitter_paired_ns": Term("source_jitter_paired_ns", 1.0, "ns",
                                        "USB 2.0 §7.1.13.1.1 via DR-0009"),
        "free_run_ui": Term("free_run_ui", 7, "UI",
                            "USB 2.0 §7.1.9 bit stuffing via DR-0003"),
        "paired_free_run_ui": Term("paired_free_run_ui", 14, "UI",
                                   "USB 2.0 paired transitions via DR-0003"),
        "s1_jitter_cycle_ns": Term("s1_jitter_cycle_ns", 1.0, "ns",
                                   "DR-0003 'Fast-clock jitter under S1' (proposed)"),
        "s1_jitter_interval_ns": Term("s1_jitter_interval_ns", 1.0, "ns",
                                      "DR-0003 'Fast-clock jitter under S1' (proposed)"),
        "s1_duty_min_pct": Term("s1_duty_min_pct", 45.0, "%",
                                "DR-0003 'Fast-clock duty cycle under S1' (proposed)"),
        "s1_duty_max_pct": Term("s1_duty_max_pct", 55.0, "%",
                                "DR-0003 'Fast-clock duty cycle under S1' (proposed)"),
        "first_bit_distortion_ns": Term("first_bit_distortion_ns", 25.0, "ns",
                                        "USB 2.0 §7.1.14.1 via DR-0003 "
                                        "'Initial SYNC acquisition'"),
        "sta_fmax_tt_mhz": Term("sta_fmax_tt_mhz", 42.6164, "MHz",
                                "DR-0003 'Timing, area and power budgets' "
                                "(archived post-layout STA, tt_025C_1v80)"),
        "sta_fmax_ss_mhz": Term("sta_fmax_ss_mhz", 17.3513, "MHz",
                                "DR-0003 'Timing, area and power budgets' "
                                "(archived post-layout STA, ss_125C_1v62)"),
        "flops_stay_12mhz": Term("flops_stay_12mhz", 55, "flops",
                                 "DR-0003 'Timing, area and power budgets'"),
        "flops_migrate": Term("flops_migrate", 14, "flops",
                              "DR-0003 'Timing, area and power budgets'"),
        "flops_added_fast": Term("flops_added_fast", 22, "flops",
                                 "DR-0003 'Timing, area and power budgets'"),
        "flops_added_slow": Term("flops_added_slow", 4, "flops",
                                 "DR-0003 'Timing, area and power budgets'"),
        "flops_baseline": Term("flops_baseline", 69, "flops",
                               "DR-0003 'Timing, area and power budgets'"),
    }


def clock_allowance_ns(t: dict[str, Term]) -> float:
    """The S1 allowance, deducted once.

    DR-0003 requires `abs(t[i+k] - t[i] - k*T_fast) <= 1.0 ns` for every
    window of 1 to 7*N ticks; interval error bounds displacement directly. The
    separate adjacent-period-change limit does not add a second displacement.
    """
    return t["s1_jitter_interval_ns"].value


def duty_allowance_from_limit_ns(reference_mhz: float, t: dict[str, Term]) -> float:
    """Peak falling-edge phase error the proposed S1 duty limit permits."""
    worst_pct = max(50.0 - t["s1_duty_min_pct"].value,
                    t["s1_duty_max_pct"].value - 50.0)
    return worst_pct / 100.0 * 1000.0 / reference_mhz


# ----------------------------------------------------------------- skew record

REQUIRED_COLUMNS = (
    "pass/fail",
    "t_host_k_a_dp_rxdp_ns",
    "t_host_k_a_dm_rxdm_ns",
    "t_host_k_a_dp_rxd_ns",
    "t_host_k_b_dp_rxd_ns",
    "t_host_j_c_dp_rxdp_ns",
    "t_host_j_c_dm_rxdm_ns",
    "t_host_j_c_dp_rxd_ns",
    "t_host_j_b_dp_rxd_ns",
    "t_host_se0_b_dm_rxdm_ns",
    "t_host_se0_c_dp_rxdp_ns",
)


@dataclass(frozen=True)
class Skew:
    """Receiver skew bounds, one value per quantity, all in ns."""

    record_id: str
    source: str
    netlist_kind: str
    dut_path: str
    dut_sha256: str
    testbench_path: str
    testbench_sha256: str
    n_corners: int
    conditions: dict[str, object]
    rxd_asymmetry_max: float
    rxd_asymmetry_corner: str
    rxd_asymmetry_comparison_max: float | None
    false_se1_jk_max: float
    false_se1_jk_corner: str
    false_se1_kj_max: float
    false_se1_kj_corner: str
    false_se0_max: float
    false_se0_corner: str
    se_settle_after_rxd_jk_max: float
    se_settle_after_rxd_jk_corner: str
    se_settle_after_rxd_kj_max: float
    se_settle_after_rxd_kj_corner: str
    se0_from_j: tuple[float, float] | None
    se0_from_k: tuple[float, float] | None
    provisional_reasons: tuple[str, ...]
    sweep: ReceiverSweep | None = None


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _parse_markdown_table(text: str, path: Path) -> tuple[list[str], list[list[str]]]:
    lines = text.splitlines()
    header = next((i for i, line in enumerate(lines)
                   if line.lstrip().startswith("| corner-id")), None)
    if header is None:
        raise BudgetInputError(f"{path}: no '| corner-id' result table")
    names = [c.strip() for c in lines[header].strip().strip("|").split("|")]
    rows = []
    for line in lines[header + 2:]:
        s = line.strip()
        if not s.startswith("|"):
            break
        rows.append([c.strip().strip("`") for c in s.strip("|").split("|")])
    if not rows:
        raise BudgetInputError(f"{path}: result table has no rows")
    return names, rows


def _ns(token: str) -> float:
    m = re.fullmatch(r"([0-9.]+)([a-z]*)", token.lower())
    if not m:
        raise BudgetInputError(f"cannot read a time from {token!r}")
    scale = {"": 1.0, "p": 1e-3, "n": 1.0, "u": 1e3, "m": 1e6, "meg": 1e9, "g": 1e12}
    if m.group(2) not in scale:
        raise BudgetInputError(f"unknown time suffix in {token!r}")
    return float(m.group(1)) * scale[m.group(2)]


def _testbench_conditions(tb_text: str, path: Path) -> dict[str, object]:
    m = re.search(r"^vhdp HSDP 0 pwl\(([^)]*)\)", tb_text, re.M)
    if not m:
        raise BudgetInputError(f"{path}: no host PWL source `vhdp`")
    toks = m.group(1).split()
    times = [_ns(t) for t in toks[0::2]]
    volts = [float(v) for v in toks[1::2]]
    ramp = next((times[i + 1] - times[i] for i in range(len(volts) - 1)
                 if volts[i] != volts[i + 1]), None)
    if ramp is None:
        raise BudgetInputError(f"{path}: host PWL never changes level")
    ron = re.search(r"^\.model swh sw .*?\bron=(\S+)", tb_text, re.M)
    vmid = re.search(r"^\.csparam vmid=\{([^}]*)\}", tb_text, re.M)
    if not ron or not vmid:
        raise BudgetInputError(f"{path}: cannot read the host series "
                               "resistance or the measurement threshold")
    return {
        "host_edge_ramp_ns": ramp,
        "host_level_v": max(volts),
        "host_series_ohm": float(ron.group(1)),
        "pad_and_output_crossing": f"vmid = {vmid.group(1)} (VDD/2)",
    }


def _corner_grid(text: str, path: Path) -> dict[str, object]:
    out: dict[str, object] = {}
    for key in ("Process", "Temperature", "Supply"):
        m = re.search(rf"^\s*- {key}: (.+)$", text, re.M)
        if not m:
            raise BudgetInputError(f"{path}: corner grid has no '{key}' bullet")
        out[key.lower()] = m.group(1).strip()
    return out


def zero_skew() -> Skew:
    """Explicit reproduction mode: every skew bound is exactly zero."""
    reasons = (
        "zero skew is an explicit reproduction mode for DR-0003's hand "
        "figures, not a budget: the committed receiver skew is omitted",
    )
    return Skew(
        record_id="zero-skew", source="--zero-skew", netlist_kind="none",
        dut_path="", dut_sha256="", testbench_path="", testbench_sha256="",
        n_corners=0, conditions={},
        rxd_asymmetry_max=0.0, rxd_asymmetry_corner="",
        rxd_asymmetry_comparison_max=0.0,
        false_se1_jk_max=0.0, false_se1_jk_corner="",
        false_se1_kj_max=0.0, false_se1_kj_corner="",
        false_se0_max=0.0, false_se0_corner="",
        se_settle_after_rxd_jk_max=0.0, se_settle_after_rxd_jk_corner="",
        se_settle_after_rxd_kj_max=0.0, se_settle_after_rxd_kj_corner="",
        se0_from_j=(0.0, 0.0), se0_from_k=(0.0, 0.0),
        provisional_reasons=reasons,
    )


def load_skew(record_path: Path, root: Path = ROOT) -> Skew:
    """Read receiver skew from a record; fail if anything needed is absent."""
    path = record_path if record_path.is_absolute() else root / record_path
    if not path.is_file():
        raise BudgetInputError(
            f"skew record not found: {record_path} (the budget never falls "
            "back to zero skew; pass --zero-skew to reproduce DR-0003's "
            "hand figures)")
    text = path.read_text(encoding="utf-8")

    record = re.search(r"^\s*-\s*\*\*Record ID\*\*:\s*(\S+)", text, re.M)
    prov = re.search(
        r"\*\*Netlist provenance\*\*:\s*(\w+)\s+\S\s+DUT\s+`([^`]+)`\s+"
        r"\(sha256 `([0-9a-f]{64})`\),\s+driven by\s+`([^`]+)`", text)
    tb_sha = re.search(r"^\s*-\s*\**Testbench netlist sha256\**:\s*`([0-9a-f]{64})`",
                       text, re.M)
    if not (record and prov and tb_sha):
        raise BudgetInputError(
            f"{path}: the record's ID, netlist provenance (DUT path and "
            "sha256), testbench path or testbench sha256 line is missing")
    netlist_kind, dut_rel, dut_sha, tb_rel = prov.groups()
    tb_sha = tb_sha.group(1)

    dut_file = root / dut_rel
    tb_file = root / tb_rel
    for label, f, want in (("DUT netlist", dut_file, dut_sha),
                           ("testbench", tb_file, tb_sha)):
        if not f.is_file():
            raise BudgetInputError(f"{label} named by the record is missing: {f}")
        got = _sha256(f)
        if got != want:
            raise BudgetInputError(
                f"{label} sha256 does not match the record: {f} is {got}, "
                f"record {record.group(1)} says {want}")

    names, rows = _parse_markdown_table(text, path)
    if len(set(names)) != len(names):
        raise BudgetInputError(f"{path}: duplicate result table columns")
    is_sweep = any(name.startswith("dly_rxd_") for name in names)
    required = ("pass/fail",) if is_sweep else REQUIRED_COLUMNS
    missing = [c for c in required if c not in names]
    if missing:
        raise BudgetInputError(f"{path}: result table lacks columns {missing}")
    idx = {n: i for i, n in enumerate(names)}
    for row in rows:
        if len(row) != len(names):
            raise BudgetInputError(f"{path}: corner row {row[:1]} has "
                                   f"{len(row)} cells, header has {len(names)}")
        if row[idx["pass/fail"]].upper() != "PASS":
            raise BudgetInputError(
                f"{path}: corner {row[0]} is not PASS, so its skew is not "
                "usable")
    corners = [row[0] for row in rows]

    provenance = {"record_id": record.group(1), "source": str(record_path),
                  "netlist_kind": netlist_kind, "dut_path": dut_rel, "dut_sha256": dut_sha,
                  "testbench_path": tb_rel, "testbench_sha256": tb_sha, "n_corners": len(corners)}
    if is_sweep:
        sweep = reduce_sweep(names, rows)
        bounds = sweep.bounds
        asym = max(bounds["rxd_fall_minus_rise"], key=lambda b: abs(b.ns))
        jk_lo, jk_hi = bounds["se_overlap_jk"]
        kj_lo, kj_hi = bounds["se_overlap_kj"]
        low = min((jk_lo, kj_lo), key=lambda b: b.ns)
        jk_last = bounds["se_settle_jk"][1]
        kj_last = bounds["se_settle_kj"][1]
        return Skew(**provenance, sweep=sweep, conditions=_corner_grid(text, path),
                    rxd_asymmetry_max=abs(asym.ns), rxd_asymmetry_corner=asym.corner,
                    rxd_asymmetry_comparison_max=None,
                    false_se1_jk_max=max(0, jk_hi.ns), false_se1_jk_corner=jk_hi.corner,
                    false_se1_kj_max=max(0, kj_hi.ns), false_se1_kj_corner=kj_hi.corner,
                    false_se0_max=max(0, -low.ns), false_se0_corner=low.corner if low.ns < 0 else "",
                    se_settle_after_rxd_jk_max=jk_last.ns, se_settle_after_rxd_jk_corner=jk_last.corner,
                    se_settle_after_rxd_kj_max=kj_last.ns, se_settle_after_rxd_kj_corner=kj_last.corner,
                    se0_from_j=None, se0_from_k=None,
                    provisional_reasons=(
                        ("The #573 sweep measures VDD/2 crossings at the input-envelope endpoints. "
                         "Joint receiver timing under mismatch and genuine EOP are unmeasured."),
                        ("Two-tick detection and the S1 jitter and duty limits remain assumptions. "
                         "See the gate 1 evidence for the SYNC sweep and remaining inputs.")))

    def col(name: str) -> list[float]:
        try:
            return [float(row[idx[name]]) for row in rows]
        except ValueError as exc:
            raise BudgetInputError(f"{path}: column {name} has a non-numeric "
                                   f"cell ({exc})") from None

    def spread(values: list[float]) -> dict[str, object]:
        lo = min(range(len(values)), key=values.__getitem__)
        hi = max(range(len(values)), key=values.__getitem__)
        return {"min": values[lo], "min_corner": corners[lo],
                "max": values[hi], "max_corner": corners[hi]}

    k_a_rxdp = col("t_host_k_a_dp_rxdp_ns")
    k_a_dm_rxdm = col("t_host_k_a_dm_rxdm_ns")
    k_a_rxd = col("t_host_k_a_dp_rxd_ns")
    k_b_rxd = col("t_host_k_b_dp_rxd_ns")
    j_c_rxdp = col("t_host_j_c_dp_rxdp_ns")
    j_c_dm_rxdm = col("t_host_j_c_dm_rxdm_ns")
    j_c_rxd = col("t_host_j_c_dp_rxd_ns")
    j_b_rxd = col("t_host_j_b_dp_rxd_ns")
    asymmetry_a = [abs(fall - rise) for fall, rise in zip(k_a_rxd, j_c_rxd)]
    asymmetry_b = [abs(fall - rise) for fall, rise in zip(k_b_rxd, j_b_rxd)]
    # A falling SE output that switches first produces a both-low overlap.
    overlap_jk = [fall - rise for fall, rise in zip(k_a_rxdp, k_a_dm_rxdm)]
    overlap_kj = [fall - rise for fall, rise in zip(j_c_dm_rxdm, j_c_rxdp)]
    metrics = {
        "rxd_asymmetry": spread([max(a, b) for a, b in zip(asymmetry_a, asymmetry_b)]),
        "false_se1_jk": spread([max(0.0, gap) for gap in overlap_jk]),
        "false_se1_kj": spread([max(0.0, gap) for gap in overlap_kj]),
        "false_se0": spread([max(0.0, -jk, -kj) for jk, kj in zip(overlap_jk, overlap_kj)]),
        "se_settle_after_rxd_jk": spread([max(dp, dm) - rxd
                                         for dp, dm, rxd in zip(k_a_rxdp, k_a_dm_rxdm, k_a_rxd)]),
        "se_settle_after_rxd_kj": spread([max(dp, dm) - rxd
                                         for dp, dm, rxd in zip(j_c_rxdp, j_c_dm_rxdm, j_c_rxd)]),
        "se0_from_j": spread(col("t_host_se0_c_dp_rxdp_ns")),
        "se0_from_k": spread(col("t_host_se0_b_dm_rxdm_ns")),
    }
    conditions = dict(_testbench_conditions(tb_file.read_text(encoding="utf-8"), tb_file))
    conditions.update(_corner_grid(text, path))
    conditions["pvt_points"] = len(corners)
    reasons = (
        "one input condition: host ramp {ramp:g} ns linear, 0 to {level:g} V "
        "full swing behind {ohm:g} ohm, both pads switching together (no "
        "pad-side DP/DM skew); the driver limits of spec/usb2-device-phy.md "
        "§6 span 4-20 ns (10-90 %) and crossover 1.3-2.0 V, and #573 sweeps "
        "them".format(
            ramp=conditions["host_edge_ramp_ns"],
            level=conditions["host_level_v"],
            ohm=conditions["host_series_ohm"]),
        "delays are measured at VDD/2 crossings only; output transition "
        "durations and the synchronizer flop's input threshold are not in "
        "the record",
        "the #573 sweep must bound false SE0 and SE1 on data transitions "
        "before the effect on data strobes and line-state qualification can "
        "be verified",
        "RXD was not driven through the 2.4/2.1 V and 2.1/2.4 V differential "
        "range where the SE pair reads 1/1 (DR-0004 decision 4 unsettled)",
        "RXD's response to SE0 is not measured (no `t_host_se0_*_dp_rxd` "
        "column)",
        "u = 2 is an assumption: no characterized GF180 flip-flop "
        "metastability data exists in this repo",
        "the S1 jitter and duty-cycle limits are DR-0003 proposals, not "
        "measured limits, and the duty limit applies at the clock pin: on-die "
        "duty distortion of the clock tree is not measured",
        "the skew is corner-only (the record declares no statistical "
        "convention): no Monte Carlo mismatch evidence covers it, which an "
        "analog partition needs for T1 item 6",
    )
    return Skew(
        **provenance, conditions=conditions,
        rxd_asymmetry_max=metrics["rxd_asymmetry"]["max"],
        rxd_asymmetry_corner=metrics["rxd_asymmetry"]["max_corner"],
        rxd_asymmetry_comparison_max=min(max(asymmetry_a), max(asymmetry_b)),
        false_se1_jk_max=metrics["false_se1_jk"]["max"],
        false_se1_jk_corner=metrics["false_se1_jk"]["max_corner"],
        false_se1_kj_max=metrics["false_se1_kj"]["max"],
        false_se1_kj_corner=metrics["false_se1_kj"]["max_corner"],
        false_se0_max=metrics["false_se0"]["max"],
        false_se0_corner=metrics["false_se0"]["max_corner"] if metrics["false_se0"]["max"] else "",
        se_settle_after_rxd_jk_max=metrics["se_settle_after_rxd_jk"]["max"],
        se_settle_after_rxd_jk_corner=metrics["se_settle_after_rxd_jk"]["max_corner"],
        se_settle_after_rxd_kj_max=metrics["se_settle_after_rxd_kj"]["max"],
        se_settle_after_rxd_kj_corner=metrics["se_settle_after_rxd_kj"]["max_corner"],
        se0_from_j=(metrics["se0_from_j"]["min"], metrics["se0_from_j"]["max"]),
        se0_from_k=(metrics["se0_from_k"]["min"], metrics["se0_from_k"]["max"]),
        provisional_reasons=reasons,
    )


# ------------------------------------------------------------------ candidates


@dataclass(frozen=True)
class Candidate:
    key: str
    name: str
    ticks: int
    edges_per_period: int
    u: int
    dr0003_d: int | None

    @property
    def reference_mhz(self) -> float:
        return 12.0 * self.ticks / self.edges_per_period

    @property
    def divider(self) -> int:
        return self.ticks // self.edges_per_period

    @property
    def needs_duty_cycle_limit(self) -> bool:
        return self.edges_per_period == 2


CANDIDATES = (
    Candidate("4x-48mhz", "4 ticks per bit, 48 MHz (DR-0003 reference case)",
              4, 1, 2, 1),
    Candidate("8t-48mhz-ddr", "8 ticks per bit, both edges of 48 MHz",
              8, 2, 2, None),
    Candidate("6x-72mhz", "6 ticks per bit, 72 MHz (DR-0003 comparison row)",
              6, 1, 2, 2),
    Candidate("8x-96mhz", "8 ticks per bit, 96 MHz", 8, 1, 2, None),
    Candidate("12x-144mhz", "12 ticks per bit, 144 MHz", 12, 1, 2, None),
)


@dataclass(frozen=True)
class Budget:
    candidate: Candidate
    d: int
    fast_period_ns: float
    early_ns: float
    late_ns: float
    clock_allowance_ns: float
    asymmetry_ns: float
    duty_allowance_ns: float
    early_net_ns: float
    late_net_ns: float
    binding_side: str
    table74_consecutive_ns: float
    table74_paired_ns: float
    clock_explicit_consecutive_ns: float
    clock_explicit_paired_ns: float
    stress_residual_ns: float
    endpoint_residual_ns: float
    first_k_margin_ns: float
    first_k_rule: str
    max_se1_samples: int
    reference_mhz: float
    divider: int
    new_reference_vs_48mhz: bool
    clock_pin_edge_ratio: float
    fast_period_below_archived_tt_critical: bool

    @property
    def bit_budget_margin_ns(self) -> float:
        """The smallest steady-state margin over every accounting."""
        return min(self.table74_consecutive_ns, self.table74_paired_ns,
                   self.clock_explicit_consecutive_ns, self.clock_explicit_paired_ns)

    def bit_budget_closes(self) -> bool:
        """True when the steady-state bit budget has no negative margin."""
        return self.bit_budget_margin_ns >= 0


def span_duty_ns(cand, ticks, reference_mhz, t, override):
    if not cand.needs_duty_cycle_limit:
        return 0.0
    # A fall can move on *both* ends of a falling-to-falling interval.
    # Rising-edge interval error bounds the difference of ideal midpoints
    # too (each midpoint is the average of its two rising edges).
    # An override replaces the displacement of one falling edge.
    per_edge = override
    if per_edge is None:
        duty_fraction = duty_allowance_from_limit_ns(reference_mhz, t) * reference_mhz / 1000
        per_edge = duty_fraction * (1000 / reference_mhz + t["s1_jitter_interval_ns"].value)
    # For odd spans one endpoint is a rising edge. For even spans both
    # endpoints can fall.
    moved_ends = 1 if ticks % 2 else 2
    return moved_ends * per_edge


def clock_endpoints():
    for grid, source_ppm in (("host", HOST_PPM), ("stress", FS_FUNCTION_PPM)):
        for sign in (1, -1):
            source = 1 + sign * Fraction(source_ppm, 10**6)
            receiver = 1 - sign * Fraction(DEVICE_PPM, 10**6)
            yield grid, source, receiver


def intended_strobe_clearance(cand, d, skew, receiver, t, duty_override):
    """Early and late clearance of the intended strobe, plus its duty allowance."""
    tick = t["ui_ns"].value / (float(receiver) * cand.ticks)
    reference_mhz = cand.reference_mhz * float(receiver)
    if skew.sweep:
        duty = max(span_duty_ns(cand, span, reference_mhz, t, duty_override)
                   for span in (d, d + cand.u))
    elif not cand.needs_duty_cycle_limit:
        duty = 0.0
    elif duty_override is None:
        duty = duty_allowance_from_limit_ns(reference_mhz, t)
    else:
        duty = duty_override
    allowance = clock_allowance_ns(t) + duty
    return (d * tick - allowance,
            (cand.ticks - d - cand.u) * tick - allowance - skew.rxd_asymmetry_max, duty)


def rxd_run_windows(cand, d, receiver, t, duty_override):
    """Inclusive RXD crossing spacings (ns) guaranteeing m strobes for m bits."""
    n = cand.ticks
    tick = t["ui_ns"].value / (float(receiver) * n)
    reference_mhz = cand.reference_mhz * float(receiver)
    max_bits = int(t["free_run_ui"].value)

    def clock_error(ticks):
        # The cancellation deadline can lie beyond seven UI for a seven-bit
        # run. Split that span into windows covered by the S1 interval limit.
        interval_count = ceil(ticks / (max_bits * n))
        return (interval_count * clock_allowance_ns(t)
                + span_duty_ns(cand, ticks, reference_mhz, t, duty_override))

    windows = []
    for bits in range(1, max_bits + 1):
        # Edge wins ties. For capture indices a,b, exactly m strobes means
        # d+(m-1)N < b-a <= d+mN. Captures may slip independently by u-1.
        # Rounding crossings up on the common clock gives inclusive bounds
        # on physical spacing (see verification/rx-gate1.md).
        shortest = d + (bits - 1) * n + cand.u
        longest = d + bits * n - (cand.u - 1)
        windows.append((shortest * tick + clock_error(shortest),
                        longest * tick - clock_error(longest)))
    return windows


def paired_interval_errors(consecutive, paired):
    """Vertices for errors x,y with |x|, |y| <= consecutive and |x+y| <= paired."""
    for x in (-consecutive, consecutive):
        for y in (max(-consecutive, -paired - x), min(consecutive, paired - x)):
            yield x, y
            yield y, x  # the other two sides have |y| = consecutive


def payload_margins(pad_windows, reference_ui, consecutive, paired):
    # The middle edge resets the schedule, so each of the two runs has its
    # own 1..7 bit length and delay difference. We need the worst clearance
    # of either run. Minimize over lengths and both polarities first.
    short = min(m * reference_ui - lo for m, (lo, _) in enumerate(pad_windows, 1))
    long = min(hi - m * reference_ui for m, (_, hi) in enumerate(pad_windows, 1))

    def clearance(error):
        return min(short + error, long - error)

    # Each side is affine in its interval error, so their minimum on the
    # joint polygon is attained at a vertex. In particular (+C,-C) obeys
    # even a zero paired allowance, while fully displacing the middle edge.
    single = min(short, long) - consecutive
    joint = min(min(clearance(x), clearance(y))
                for x, y in paired_interval_errors(consecutive, paired))
    return single, joint


def endpoint_budget(cand, d, skew, source, receiver, t, duty_override, extra_late_skew_ns=0.0):
    """Intended-strobe clearance and payload count for each clock accounting, in ns."""
    ui = t["ui_ns"].value
    receiver_ui, source_ui = ui / float(receiver), ui / float(source)
    early, late, duty = intended_strobe_clearance(cand, d, skew, receiver, t, duty_override)
    late -= extra_late_skew_ns
    # A delay difference of either sign can shrink or stretch a pad run.
    asym = skew.rxd_asymmetry_max
    pad_windows = [(lo + asym + extra_late_skew_ns, hi - asym)
                   for lo, hi in rxd_run_windows(cand, d, receiver, t, duty_override)]
    line_c, line_p = t["tjr_consecutive_ns"].value, t["tjr_paired_ns"].value
    # Table 7-4 is relative to the receiver clock. Table 7-9 is relative to
    # nominal UI. The split check replaces its source-frequency allocation
    # (equal to the destination share) with the actual source period.
    accountings = (
        ("table74_ns", receiver_ui, t["t74_consecutive_ns"].value, t["t74_paired_ns"].value),
        ("line_envelope_ns", ui, line_c, line_p),
        ("split_clock_ns", source_ui, line_c - t["t74_dest_consecutive_ns"].value,
         line_p - t["t74_dest_paired_ns"].value),
    )
    intended, consecutive, paired = {}, {}, {}
    for name, period, c, p in accountings:
        drift = len(pad_windows) * (period - receiver_ui)
        intended[name] = min(early - max(0, drift), late + min(0, drift)) - c
        consecutive[name], paired[name] = payload_margins(pad_windows, period, c, p)
    return {"source_over_receiver": str(source / receiver),
            "signed_drift_7ui_ns": t["free_run_ui"].value * (source_ui - receiver_ui),
            "duty_ns": duty, "intended_strobe": intended,
            "consecutive": consecutive, "paired": paired}


def budget_for(cand: Candidate, d: int, skew: Skew, t: dict[str, Term],
               duty_allowance_ns: float | None = None,
               extra_late_skew_ns: float = 0.0) -> Budget:
    """One candidate at one `d`. `extra_late_skew_ns` is a negative control."""
    ui = t["ui_ns"].value
    tf = ui / cand.ticks
    if not 1 <= d or d + cand.u > cand.ticks:
        raise BudgetInputError(f"{cand.key}: d = {d} is outside 1..{cand.ticks - cand.u}")
    early = d * tf
    late = (cand.ticks - d - cand.u) * tf
    early_net, late_net, duty = intended_strobe_clearance(cand, d, skew, 1, t, duty_allowance_ns)
    late_net -= extra_late_skew_ns
    worst = min(early_net, late_net)
    side = "both" if early_net == late_net else ("early" if early_net < late_net else "late")
    drift_ui = t["free_run_ui"].value * ui
    if skew.sweep:
        nominal = endpoint_budget(cand, d, skew, 1, 1, t, duty_allowance_ns, extra_late_skew_ns)
        consecutive, paired = nominal["consecutive"], nominal["paired"]
        table_c, table_p = consecutive["table74_ns"], paired["table74_ns"]
        line_c, line_p = consecutive["line_envelope_ns"], paired["line_envelope_ns"]
    else:
        # Explicit reproduction of the #572 single-strobe comparisons.
        table_c = worst - t["t74_consecutive_ns"].value
        table_p = worst - t["t74_paired_ns"].value
        drift = drift_ui * t["device_ppm"].value * 1e-6
        line_c = worst - t["tjr_consecutive_ns"].value - drift
        line_p = worst - t["tjr_paired_ns"].value - drift
    return Budget(
        candidate=cand, d=d, fast_period_ns=tf, early_ns=early, late_ns=late,
        clock_allowance_ns=clock_allowance_ns(t), asymmetry_ns=skew.rxd_asymmetry_max,
        duty_allowance_ns=duty,
        early_net_ns=early_net, late_net_ns=late_net, binding_side=side,
        table74_consecutive_ns=table_c, table74_paired_ns=table_p,
        clock_explicit_consecutive_ns=line_c, clock_explicit_paired_ns=line_p,
        stress_residual_ns=(worst - drift_ui * abs(_rel_ppm(STRESS_RATIOS[0])) * 1e-6),
        endpoint_residual_ns=(worst - drift_ui * abs(_rel_ppm(HOST_ENDPOINT_RATIOS[0])) * 1e-6),
        first_k_margin_ns=late_net - t["first_bit_distortion_ns"].value,
        first_k_rule=("SOP-only sensitivity. For first-K detection and recovery from the "
                      "closing K-to-J edge run scripts/rx_sync_acquisition.py." if skew.sweep else
                      "SOP-only sensitivity: move the opening J-to-K edge, "
                      "hold the closing K-to-J edge nominal, and charge RXD "
                      "asymmetry and the S1 jitter and duty allowances. "
                      "Table 7-4 measures consecutive intervals from the "
                      "previous transition, so its full allowance would "
                      "count the SOP displacement again. First-K recognition "
                      "remains open pending a SYNC acquisition rule and validation."),
        max_se1_samples=(int(skew.false_se1_jk_max // tf) + 1
                         if skew.false_se1_jk_max > 0 else 0),
        reference_mhz=cand.reference_mhz, divider=cand.divider,
        new_reference_vs_48mhz=(cand.reference_mhz != 48.0),
        clock_pin_edge_ratio=((t["flops_stay_12mhz"].value
                               + cand.divider * (t["flops_migrate"].value
                                                 + t["flops_added_fast"].value)
                               + t["flops_added_slow"].value)
                              / t["flops_baseline"].value),
        fast_period_below_archived_tt_critical=(tf < 1000.0 / t["sta_fmax_tt_mhz"].value),
    )


def endpoint_budgets(cand, d, skew, t, duty_allowance_ns):
    return [{"grid": grid, **endpoint_budget(cand, d, skew, source, receiver, t, duty_allowance_ns)}
            for grid, source, receiver in clock_endpoints()]


def evaluate_delays(cand: Candidate, skew: Skew, t: dict[str, Term],
                    duty_allowance_ns: float | None = None) -> tuple[int, list[dict]]:
    """Choose the replay delay and report the tradeoff at every legal integer d."""
    delays = range(1, cand.ticks - cand.u + 1)
    if not skew.sweep:
        # Reproduce #572's nominal intended-strobe choice, including its earlier-d tie break.
        def nominal_clearance(d):
            early, late, _ = intended_strobe_clearance(cand, d, skew, 1, t, duty_allowance_ns)
            return min(early, late)

        return max(delays, key=nominal_clearance), []

    margins = []
    for d in delays:
        endpoints = endpoint_budgets(cand, d, skew, t, duty_allowance_ns)
        intended = min(value for row in endpoints for value in row["intended_strobe"].values())
        payload = min(value for row in endpoints for pattern in ("consecutive", "paired")
                      for value in row[pattern].values())
        _, late, _ = intended_strobe_clearance(cand, d, skew, 1, t, duty_allowance_ns)
        margins.append({"d": d, "intended_strobe_ns": intended, "payload_count_ns": payload,
                        "nominal_first_k_ns": late - t["first_bit_distortion_ns"].value})

    # Maximize payload count clearance among delays that clear the intended strobe.
    # If all miss that strobe, replay its least-negative margin. Keep the earlier d on ties.
    best = max(margins, key=lambda row: (min(0.0, row["intended_strobe_ns"]), row["payload_count_ns"]))
    return best["d"], margins


def choose_d(cand: Candidate, skew: Skew, t: dict[str, Term],
             duty_allowance_ns: float | None = None) -> int:
    return evaluate_delays(cand, skew, t, duty_allowance_ns)[0]


# ------------------------------------------------- one-sample-per-bit matrix

IDLE_BITS = 8
SYNC_BITS = 8


def _load_bit_model():
    path = ROOT / "verification" / "usb_bit_model.py"
    if not path.is_file():
        raise BudgetInputError(f"{path} is missing; the matrix model needs bit_stuff")
    spec = importlib.util.spec_from_file_location("usb_bit_model", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def matrix_ratio(label: str) -> Fraction:
    if "endpoint" in label:
        return (Fraction(10025, 9975) if label.startswith("+")
                else Fraction(9975, 10025))
    return 1 + Fraction(int(label), 10**6)


def matrix_payload(pattern: str, nbytes: int, seed: int) -> list[int]:
    """The matrix testbench's payload generator (verification/test_usb_rx_clock_tolerance.py)."""
    if pattern == "ones":
        return [0xFF] * nbytes
    if pattern == "zeros":
        return [0x00] * nbytes
    rng = random.Random(seed * 100003 + nbytes)
    return [rng.randrange(256) for _ in range(nbytes)]


def _scaled_round(k: int, period_ps: int, num: int, den: int) -> int:
    """round(k * period_ps * num / den), half to even, with integers only.

    Equal to `round(Fraction(k * period_ps) / Fraction(num, den))`, which is
    how the matrix testbench places host edges; `test_scaled_round_matches_fraction`
    pins that.
    """
    q, r = divmod(k * period_ps * num, den)
    twice = 2 * r
    if twice > den or (twice == den and q % 2):
        q += 1
    return q


def bit_starts(t0_ps: int, ratio: Fraction, nbits: int, period_ps: int) -> list[int]:
    """Start time (ps) of host bits 0..nbits on the matrix's absolute grid."""
    num, den = ratio.denominator, ratio.numerator
    return [t0_ps + _scaled_round(k, period_ps, num, den) for k in range(nbits + 1)]


def sample_counts(starts: list[int], period_ps: int,
                  sample_reads_new_bit: bool) -> tuple[list[int], list[int]]:
    """Samples per host bit for a free-running clock, and coincident edges.

    The DUT samples on rising edges n*T. A sample exactly on a bit boundary
    is scheduler-dependent (the matrix testbench says so and does not claim
    it): with `sample_reads_new_bit` it reads the bit that starts there,
    otherwise the bit that ends there. The caller runs both and checks that
    no verdict depends on the choice.
    """
    counts, coincident = [], []
    for k in range(len(starts) - 1):
        a, b = starts[k], starts[k + 1]
        if sample_reads_new_bit:
            n = -(-a // period_ps)
            counts.append(max(0, -(-b // period_ps) - n))
        else:
            n = a // period_ps + 1
            counts.append(max(0, b // period_ps + 1 - n))
        if a % period_ps == 0 or b % period_ps == 0:
            coincident.append(k)
    return counts, coincident


def wire_flags(case: dict, bit_model) -> list[bool]:
    """Which of the case's wire bits are stuffed zeros, per the testbench's model."""
    payload = matrix_payload(case["pattern"], case["post_sync_bytes"], case["seed"])
    bits = [(byte >> i) & 1 for byte in payload for i in range(8)]
    stuffed, flags = bit_model.bit_stuff(bits)
    if len(stuffed) != case["stuffed_wire_bits"]:
        raise BudgetInputError(
            f"payload regeneration gave {len(stuffed)} wire bits, the matrix "
            f"case says {case['stuffed_wire_bits']}")
    return flags


def verdict_from_counts(counts: list[int], flags: list[bool]) -> dict:
    """Phase-only verdict for the current RTL sampler (N = 1).

    The free-running clock has no window, so a packet survives while every
    bit whose mis-sampling changes the decoded output is sampled exactly
    once. Two rules say which bits those are; each names its mechanism in
    the RTL the matrix was measured on:

    R2  the EOP needs two consecutive SE0 samples (`usb_eop_detector`
        EOP_CYCLES = 2), so the two SE0 bits together must yield >= 2
    R3  a slip on the last wire bit is harmless: a repeated bit adds a 1 to
        a byte that never completes, and a dropped trailing stuffed zero
        removes no data bit (`bit_stuff` flags say which it is)
    """
    first = IDLE_BITS + SYNC_BITS
    last = first + len(flags) - 1
    if last + 3 >= len(counts):
        raise BudgetInputError("matrix case frame is shorter than its wire bits")
    slips = []
    for k in range(first, last + 1):
        n = counts[k]
        if n == 1:
            continue
        if k == last and (n == 2 or flags[-1]):
            continue
        slips.append({"bit": k, "samples": n})
    se0_samples = counts[last + 1] + counts[last + 2]
    if se0_samples < 2:
        slips.append({"bit": "eop", "se0_samples": se0_samples})
    return {"pass": not slips, "slips": slips}


def predict_one_sample_per_bit(case: dict, period_ps: int, bit_model,
                               sample_reads_new_bit: bool) -> dict:
    starts = bit_starts(case["first_edge_ps"], matrix_ratio(case["offset"]),
                        case["host_bit_periods"], period_ps)
    counts, coincident = sample_counts(starts, period_ps, sample_reads_new_bit)
    return {**verdict_from_counts(counts, wire_flags(case, bit_model)),
            "coincident": coincident}


def compare_matrix(cases: list[dict], period_ps: int, bit_model) -> dict:
    disagreements = []
    convention_dependent = []
    predicted_pass = 0
    by_length: dict[str, list[int]] = {}
    start_on_edge_cases = 0
    later_coincident_cases = 0
    for case in cases:
        starts = bit_starts(case["first_edge_ps"], matrix_ratio(case["offset"]),
                            case["host_bit_periods"], period_ps)
        flags = wire_flags(case, bit_model)
        a = verdict_from_counts(sample_counts(starts, period_ps, True)[0], flags)
        b = verdict_from_counts(sample_counts(starts, period_ps, False)[0], flags)
        if a["pass"] != b["pass"]:
            convention_dependent.append(_case_key(case))
        starts_on_edge = starts[0] % period_ps == 0
        later = any(s % period_ps == 0 for s in starts[1:])
        start_on_edge_cases += starts_on_edge
        later_coincident_cases += later and not starts_on_edge
        if a["pass"]:
            predicted_pass += 1
        slot = by_length.setdefault(str(case["post_sync_bytes"]), [0, 0, 0])
        slot[0] += 1
        slot[1] += a["pass"]
        slot[2] += case["pass"]
        if a["pass"] != case["pass"]:
            disagreements.append({**_case_key(case), "matrix_pass": case["pass"],
                                  "matrix_reason": case["reason"],
                                  "predicted_pass": a["pass"],
                                  "slips": a["slips"],
                                  "first_mismatch_index": case["first_mismatch_index"],
                                  "received_bytes": case["received_bytes"],
                                  "expected_bytes": case["expected_bytes"]})
    return {
        "cases": len(cases),
        "matrix_pass": sum(1 for c in cases if c["pass"]),
        "matrix_fail": sum(1 for c in cases if not c["pass"]),
        "predicted_pass": predicted_pass,
        "predicted_fail": len(cases) - predicted_pass,
        "disagreements": disagreements,
        "convention_dependent": convention_dependent,
        "start_on_sample_edge_cases": start_on_edge_cases,
        "in_frame_coincident_cases": later_coincident_cases,
        "by_length": by_length,
    }


def _case_key(case: dict) -> dict:
    return {"offset": case["offset"], "phase_eighths": case["phase_eighths"],
            "pattern": case["pattern"], "post_sync_bytes": case["post_sync_bytes"]}


def load_matrix(path: Path, root: Path = ROOT) -> tuple[dict, list[dict]]:
    p = path if path.is_absolute() else root / path
    if not p.is_file():
        raise BudgetInputError(f"matrix not found: {path}")
    doc = json.loads(p.read_text(encoding="utf-8"))
    if doc.get("schema") != MATRIX_SCHEMA:
        raise BudgetInputError(f"{p}: schema {doc.get('schema')!r} is not {MATRIX_SCHEMA!r}")
    return doc, doc["cases"]


# --------------------------------------------------------------------- report

METASTABILITY_OPEN = (
    "Open: no characterized flip-flop metastability data exists under "
    "`design/` or `sim/`, so the two-tick detection assumption (u = 2) is "
    "carried unverified on every candidate and u = 1 is not credited. "
    "Missing exactly: the selected GF180 synchronizer flop cell; its "
    "metastability constants (resolution time constant and aperture or "
    "setup/hold window) at each supported PVT corner; the settling-time "
    "budget (fast period minus routing and setup) at the selected rate; the "
    "sample frequency and worst-case input toggle rate; and the agreed "
    "target system late-event rate. No late-event rate or MTBF is computed "
    "here."
)


def build_report(skew: Skew, t: dict[str, Term], duty_allowance_ns: float | None,
                 matrix_result: dict | None, matrix_path: str) -> dict:
    budgets = []
    verdicts = {}
    bit_closing, unresolved, not_closing = [], [], []
    comparison_margins = {}
    all_endpoints = {}
    delay_margins = {}
    for cand in CANDIDATES:
        d, margins = evaluate_delays(cand, skew, t, duty_allowance_ns)
        budget = budget_for(cand, d, skew, t, duty_allowance_ns)
        budgets.append(budget)
        comparison_closes = False
        if skew.rxd_asymmetry_comparison_max is not None:
            other_skew = dataclasses.replace(skew, rxd_asymmetry_max=skew.rxd_asymmetry_comparison_max)
            comparison = budget_for(cand, d, other_skew, t, duty_allowance_ns)
            comparison_margins[cand.key] = comparison.table74_consecutive_ns
            comparison_closes = comparison.bit_budget_closes()
        closes = budget.bit_budget_closes()
        if skew.sweep:
            delay_margins[cand.key] = margins
            endpoints = endpoint_budgets(cand, d, skew, t, duty_allowance_ns)
            all_endpoints[cand.key] = endpoints
            closes = closes and all(value >= 0 for row in endpoints
                                    for pattern in ("intended_strobe", "consecutive", "paired")
                                    for value in row[pattern].values())
        if closes:
            bit_closing.append(cand.key)
            verdicts[cand.key] = "closes the bit budget (provisional)"
        elif comparison_closes:
            unresolved.append(cand.key)
            verdicts[cand.key] = "unresolved (depends on the observed RXD delays)"
        else:
            not_closing.append(cand.key)
            verdicts[cand.key] = "does not close"
    hand_rows = []
    for ticks, d, u, note in ((2, 1, 1, "rejected"), (3, 1, 1, ""),
                               (3, 1, 2, "fails if late resolution is credited"),
                               (4, 1, 2, "reference, u = 2"), (4, 2, 1, "reference, u = 1"),
                               (5, 2, 1, ""), (5, 2, 2, ""), (6, 2, 1, ""),
                               (6, 2, 2, "comparison")):
        tf = t["ui_ns"].value / ticks
        lo, hi = d, d + u
        window = min(lo, ticks - hi)
        hand_rows.append({
            "ticks": ticks, "d": d, "u": u, "note": note,
            "window_ticks": window,
            "window_ns": window * tf,
            "after_stress_drift_ns": window * tf - 7 * t["ui_ns"].value * abs(_rel_ppm(STRESS_RATIOS[0])) * 1e-6,
            "after_clock_allowance_ns": window * tf - clock_allowance_ns(t),
        })
    return {
        "reproduction_mode": skew.record_id == "zero-skew",
        "budget_scope": ("intended strobe and payload strobe count" if skew.sweep else
                         "historical single-strobe comparison (#572)"),
        "skew": {
            "record_id": skew.record_id, "source": skew.source,
            "netlist_kind": skew.netlist_kind, "dut_path": skew.dut_path,
            "dut_sha256": skew.dut_sha256, "testbench_path": skew.testbench_path,
            "testbench_sha256": skew.testbench_sha256,
            "pvt_points": skew.n_corners, "conditions": skew.conditions,
            "rxd_asymmetry_max_ns": skew.rxd_asymmetry_max,
            "rxd_asymmetry_corner": skew.rxd_asymmetry_corner,
            "rxd_asymmetry_comparison_max_ns": skew.rxd_asymmetry_comparison_max,
            "false_se1_jk_max_ns": skew.false_se1_jk_max,
            "false_se1_jk_corner": skew.false_se1_jk_corner,
            "false_se1_kj_max_ns": skew.false_se1_kj_max,
            "false_se1_kj_corner": skew.false_se1_kj_corner,
            "false_se0_max_ns": skew.false_se0_max,
            "false_se0_corner": skew.false_se0_corner,
            "se_settle_after_rxd_jk_max_ns": skew.se_settle_after_rxd_jk_max,
            "se_settle_after_rxd_jk_corner": skew.se_settle_after_rxd_jk_corner,
            "se_settle_after_rxd_kj_max_ns": skew.se_settle_after_rxd_kj_max,
            "se_settle_after_rxd_kj_corner": skew.se_settle_after_rxd_kj_corner,
            "sweep_bounds": ({k: [dataclasses.asdict(lo), dataclasses.asdict(hi)]
                              for k, (lo, hi) in skew.sweep.bounds.items()} if skew.sweep else None),
            "se0_from_j_ns": list(skew.se0_from_j) if skew.se0_from_j else None,
            "se0_from_k_ns": list(skew.se0_from_k) if skew.se0_from_k else None,
            "provisional_reasons": list(skew.provisional_reasons),
        },
        "terms": {k: {"value": v.value, "unit": v.unit, "source": v.source}
                  for k, v in t.items()},
        "stress_ppm": [_rel_ppm(r) for r in STRESS_RATIOS],
        "endpoint_ppm": [_rel_ppm(r) for r in HOST_ENDPOINT_RATIOS],
        "hand_table_reproduction": hand_rows,
        "budgets": [dataclasses.asdict(b) for b in budgets],
        "budget_verdicts": verdicts,
        "endpoint_budgets": all_endpoints,
        "delay_margins": delay_margins,
        "comparison_table74_consecutive_ns": comparison_margins,
        "closing_bit_budget": bit_closing, "unresolved_bit_budget": unresolved,
        "not_closing": not_closing,
        "first_k_rule": budgets[0].first_k_rule,
        "metastability": METASTABILITY_OPEN,
        "matrix": ({**matrix_result, "path": matrix_path}
                   if matrix_result is not None else None),
    }


def _fmt(x: float) -> str:
    return f"{x:+.2f}"


def render_markdown(report: dict) -> str:
    s = report["skew"]
    budgets = report["budgets"]
    t = report["terms"]
    out = []
    out.append("# DR-0003 gate 1 receive phase-error budget")
    out.append("")
    if report["reproduction_mode"]:
        out.append("**Reproduction mode (`--zero-skew`).** The figures below are "
                   "DR-0003's hand model with every receiver skew set to zero. "
                   "They reproduce the record's figures; they are not a budget.")
        out.append("")
    if s["netlist_kind"] != "none":
        out.append(f"Skew record: `{s['record_id']}` ({s['netlist_kind']}, "
                   f"{s['pvt_points']} PVT points, source `{s['source']}`).")
        out.append(f"DUT `{s['dut_path']}` sha256 `{s['dut_sha256'][:16]}...`; "
                   f"testbench `{s['testbench_path']}` sha256 "
                   f"`{s['testbench_sha256'][:16]}...`; both verified against the record.")
        c = s["conditions"]
        if s["sweep_bounds"]:
            out.append("Input conditions: 4 and 20 ns pad edges at 1.3 and 2.0 V crossover "
                       "and the shared-pad repeat. Delays run from crossover to output VDD/2.")
            out.append("")
            out.append("| Signed measurement | minimum ns (corner, stimulus) | maximum ns (corner, stimulus) |")
            out.append("|---|---|---|")
            for key, ends in s["sweep_bounds"].items():
                cells = [f"{v['ns']:.4f} (`{v['corner']}`, `{v['stimulus']}`)" for v in ends]
                out.append(f"| {key} | {cells[0]} | {cells[1]} |")
        else:
            out.append(f"Input conditions: host ramp {c['host_edge_ramp_ns']:g} ns linear, "
                       f"0 to {c['host_level_v']:g} V full swing behind "
                       f"{c['host_series_ohm']:g} ohm; pad and output crossings at "
                       f"{c['pad_and_output_crossing']}; process {c['process']}; "
                       f"temperature {c['temperature']}; supply {c['supply']}.")
        out.append("")
        out.append("## Skew read from the record (ns)")
        out.append("")
        out.append("| quantity | worst value | corner | enters as |")
        out.append("|---|---:|---|---|")
        skew_use = ("late side of the intended strobe and both payload spacing limits"
                    if s["sweep_bounds"] else "bit-timing margin, late side")
        out.append(f"| RXD rise/fall delay difference (magnitude) | {s['rxd_asymmetry_max_ns']:.2f} | "
                   f"`{s['rxd_asymmetry_corner']}` | {skew_use} |")
        out.append(f"| false SE1 run after J-to-K (RXDP fall minus RXDM rise) | "
                   f"{s['false_se1_jk_max_ns']:.2f} | `{s['false_se1_jk_corner']}` | SE0/SE1 qualification |")
        out.append(f"| false SE1 run after K-to-J (RXDM fall minus RXDP rise) | "
                   f"{s['false_se1_kj_max_ns']:.2f} | `{s['false_se1_kj_corner']}` | SE0/SE1 qualification |")
        se0_corner = f"`{s['false_se0_corner']}`" if s["false_se0_corner"] else "none observed"
        out.append(f"| false SE0 on measured J/K transitions | {s['false_se0_max_ns']:.2f} | "
                   f"{se0_corner} | SE0/SE1 qualification |")
        out.append(f"| SE pair settles after the RXD edge, J-to-K | "
                   f"{s['se_settle_after_rxd_jk_max_ns']:.2f} | `{s['se_settle_after_rxd_jk_corner']}` | "
                   "qualification |")
        out.append(f"| SE pair settles after the RXD edge, K-to-J | "
                   f"{s['se_settle_after_rxd_kj_max_ns']:.2f} | `{s['se_settle_after_rxd_kj_corner']}` | "
                   "qualification |")
        if s["se0_from_j_ns"] is not None:
            out.append(f"| SE0 at the SE outputs after the pad | J-to-SE0 {s['se0_from_j_ns'][0]:.2f} to "
                       f"{s['se0_from_j_ns'][1]:.2f}; K-to-SE0 {s['se0_from_k_ns'][0]:.2f} to "
                       f"{s['se0_from_k_ns'][1]:.2f} | see record | EOP qualifier (gate 3) |")
        out.append("")
    out.append("## Terms")
    out.append("")
    out.append("| term | value | unit | source |")
    out.append("|---|---:|---|---|")
    for k, v in t.items():
        out.append(f"| `{k}` | {v['value']:g} | {v['unit']} | {v['source']} |")
    out.append("")
    out.append("Not subtracted a second time: in the Table 7-4 accounting the source "
               "jitter, the source frequency error and the destination frequency error "
               f"({t['t74_dest_consecutive_ns']['value']:g} / "
               f"{t['t74_dest_paired_ns']['value']:g} ns) are inside the "
               f"{t['t74_consecutive_ns']['value']:g} / {t['t74_paired_ns']['value']:g} ns limits; in "
               "the clock-explicit accounting the source terms are inside the Table 7-9 "
               "limits and only the receiver clock's drift is modeled, over 7 UI "
               "per run because a rule that re-centers on every transition never "
               "free-runs 14 UI. The adjacent-period and interval jitter limits "
               "require separate checks. The interval limit bounds strobe displacement.")
    if s["sweep_bounds"]:
        out.append("A cancellation span extending beyond the seven-UI interval limit "
                   "uses two bounded windows. Both-edge duty error depends on the "
                   "parity of each span.")
    else:
        out.append("These historical single-strobe comparisons reproduce #572.")
    out.append("")
    out.append("## Candidates (ns of margin)")
    if report["delay_margins"]:
        out.extend(["", "Each delay below is tested at all four clock endpoints. The intended-strobe "
                    "and payload-count columns give the minima across the three clock accountings. "
                    "The SYNC replay uses the best payload margin that clears the intended strobe. "
                    "If every delay misses the intended strobe, it uses the smallest intended-strobe deficit.",
                    "", "| candidate | d (ticks) | intended strobe | payload count | nominal first K (SOP-only) |",
                    "|---|---:|---:|---:|---:|"])
        for key, margins in report["delay_margins"].items():
            for row in margins:
                out.append(f"| {key} | {row['d']} | {_fmt(row['intended_strobe_ns'])} | "
                           f"{_fmt(row['payload_count_ns'])} | {_fmt(row['nominal_first_k_ns'])} |")
        out.extend(["", "At the replay delay, E and L describe the intended strobe at nominal clocks. "
                    "The consecutive and paired columns give the clearance for exactly one payload "
                    "strobe per bit. The verdict also checks all four clock endpoints."])
    out.append("")
    out.append("| candidate | d | duty allowance | early E | late L | binding side | Table 7-4 consecutive | Table 7-4 paired | clock-explicit consecutive / paired | first K (SOP-only) | bit-budget verdict |")
    out.append("|---|---:|---:|---:|---:|---|---:|---:|---|---:|---|")
    for b in budgets:
        out.append(f"| {b['candidate']['name']} | {b['d']} | {b['duty_allowance_ns']:.2f} | "
                   f"{b['early_net_ns']:.2f} | "
                   f"{b['late_net_ns']:.2f} | {b['binding_side']} | "
                   f"{_fmt(b['table74_consecutive_ns'])} | {_fmt(b['table74_paired_ns'])} | "
                   f"{_fmt(b['clock_explicit_consecutive_ns'])} / {_fmt(b['clock_explicit_paired_ns'])} | "
                   f"{_fmt(b['first_k_margin_ns'])} | {report['budget_verdicts'][b['candidate']['key']]} |")
    out.append("")
    out.append(f"Closes the bit budget: {', '.join(report['closing_bit_budget']) or 'none'}. "
               f"Unresolved: {', '.join(report['unresolved_bit_budget']) or 'none'}. Does not close: "
               f"{', '.join(report['not_closing']) or 'none'}. No candidate is selected.")
    if report["unresolved_bit_budget"]:
        comparison = ", ".join(
            f"{key} {_fmt(report['comparison_table74_consecutive_ns'][key])} ns"
            for key in report["unresolved_bit_budget"])
        out.append("")
        out.append("The two recorded RXD fall/rise comparisons have PVT maxima of "
                   f"{s['rxd_asymmetry_max_ns']:.2f} and "
                   f"{s['rxd_asymmetry_comparison_max_ns']:.2f} ns. The table charges "
                   "the larger value. At the same d with the smaller value, the "
                   f"unresolved rows have these Table 7-4 consecutive margins: {comparison}.")
    out.append("")
    out.append("Early E is `d` ticks after the reference edge less the clock allowance; "
               "late L is the ticks before the next boundary less the clock allowance "
               "and the RXD rise/fall asymmetry; a both-edges scheme also loses the "
               "duty-cycle allowance from both. First K: "
               f"{report['first_k_rule']}")
    out.append("")
    if report["endpoint_budgets"]:
        out.extend(["## Opposing clock endpoints", "",
                    ("Each pair gives consecutive / paired payload strobe-count margins in ns. "
                    "The middle crossing resets the counter. Opposite interval errors can "
                    "exhaust both consecutive limits with zero paired error. Drift is signed over "
                    "seven UI. Table 7-4 includes both clocks. The line-envelope check "
                    "charges Table 7-9 plus destination drift. The split check replaces the "
                    "source frequency share (1.5 / 3 ns) with explicit source and receiver "
                    "clocks, retaining 17 / 6 ns of non-frequency input jitter. It resets "
                    "at every transition. Stress uses ±2500 ppm on both clocks."), "",
                    "| candidate | grid | source / receiver | drift (ns) | intended strobe (Table 7-4) | Table 7-4 | line envelope | split |",
                    "|---|---|---|---:|---:|---:|---:|---:|"])
        for key, rows in report["endpoint_budgets"].items():
            for row in rows:
                pairs = [f"{row['consecutive'][k]:+.2f} / {row['paired'][k]:+.2f}"
                         for k in ("table74_ns", "line_envelope_ns", "split_clock_ns")]
                out.append(f"| {key} | {row['grid']} | {row['source_over_receiver']} | "
                           f"{row['signed_drift_7ui_ns']:+.3f} | "
                           f"{row['intended_strobe']['table74_ns']:+.2f} | " + " | ".join(pairs) + " |")
        out.append("")
    out.append("## Clock generation and distribution cost")
    out.append("")
    out.append("| candidate | reference | divider | new reference vs 48 MHz | fast tick (ns) | clock-pin edges vs baseline | fast tick below archived tt critical period |")
    out.append("|---|---|---:|---|---:|---:|---|")
    for b in budgets:
        out.append(f"| {b['candidate']['name']} | {b['reference_mhz']:g} MHz | /{b['divider']} | "
                   f"{'yes' if b['new_reference_vs_48mhz'] else 'no'} | {b['fast_period_ns']:.2f} | "
                   f"{b['clock_pin_edge_ratio']:.2f}x | "
                   f"{'yes' if b['fast_period_below_archived_tt_critical'] else 'no'} |")
    out.append("")
    out.append("Every candidate needs the S1 external clock DR-0003 proposes, which is "
               "a new reference against the ratified single 12 MHz clock of spec §3 "
               "(a §7 amendment and a DR-0004 pin row). 'New reference vs 48 MHz' marks "
               "the candidates that also change the frequency of the 48 MHz reference "
               "case. The clock-pin edge estimate counts each fast flop once per "
               "reference period. A separately mapped falling-edge bank adds its "
               "own flop count at that same period. The archived whole-PHY "
               "critical period is "
               f"{1000.0 / t['sta_fmax_tt_mhz']['value']:.2f} ns at tt_025C_1v80 and "
               f"{1000.0 / t['sta_fmax_ss_mhz']['value']:.2f} ns at ss_125C_1v62; no "
               "recorded slack covers the migrating RX flops at any fast period here "
               "(gate 4).")
    out.append("")
    out.append("## Qualification for the recorded stimulus")
    out.append("")
    out.append("| candidate | false SE1 samples after the measured J-to-K edge at nominal tick spacing |")
    out.append("|---|---:|")
    for b in budgets:
        out.append(f"| {b['candidate']['name']} | up to {b['max_se1_samples']} |")
    out.append("")
    if s["sweep_bounds"]:
        out.append("Both polarities and unequal SE capture are evaluated in the gate 1 "
                   "SYNC evidence. The receiver-skew sweep contains no genuine EOP transition.")
    else:
        out.append("The overlap measurements cover the recorded transitions. Whether "
                   "false SE0 or SE1 can affect a data strobe or UTMI LineState across "
                   "USB edge rates and crossovers remains open (#573). Genuine SE0 "
                   "onset at the single-ended outputs is a separate measurement. "
                   "An RXD edge during EOP remains unbounded because the record has "
                   "no SE0-to-RXD delay column.")
    out.append("")
    out.append("## DR-0003 hand table, reproduced")
    out.append("")
    out.append("| ticks | d | u | window (ns) | after 7-UI stress drift (ns) | after clock allowance (ns) |")
    out.append("|---:|---:|---:|---:|---:|---:|")
    for r in report["hand_table_reproduction"]:
        out.append(f"| {r['ticks']} | {r['d']} | {r['u']} | {r['window_ns']:.2f} | "
                   f"{r['after_stress_drift_ns']:.2f} | {r['after_clock_allowance_ns']:.2f} |")
    out.append("")
    out.append("## Metastability")
    out.append("")
    out.append(report["metastability"])
    m = report["matrix"]
    if m is not None:
        out.append("")
        out.append("## One-sample-per-bit model against the committed matrix")
        out.append("")
        out.append(f"`{m['path']}`: {m['cases']} cases; matrix {m['matrix_pass']} pass / "
                   f"{m['matrix_fail']} fail; model {m['predicted_pass']} pass / "
                   f"{m['predicted_fail']} fail; {len(m['disagreements'])} disagreements; "
                   f"{m['start_on_sample_edge_cases']} cases (its phase-0 grid) start "
                   "the frame exactly on a sample edge and "
                   f"{m['in_frame_coincident_cases']} others put a later host edge on "
                   "one (the matrix testbench calls such samples scheduler-dependent); "
                   f"{len(m['convention_dependent'])} verdicts depend on which side of "
                   "such a coincidence the sample is read. The "
                   "matrix was measured on the 12 MHz, one-sample-per-bit RTL and holds "
                   "no oversampled data: it is not evidence for or against any "
                   "candidate above.")
        for n, (tot, pred, meas) in sorted(m["by_length"].items(), key=lambda kv: int(kv[0])):
            out.append(f"- {n} byte(s): {tot} cases, model {pred} pass, matrix {meas} pass")
        if m["disagreements"]:
            out.append(f"Disagreements ({len(m['disagreements'])}, first 40):")
            for dg in m["disagreements"][:40]:
                out.append(f"- {dg}")
    out.append("")
    out.append("## Why every verdict is provisional")
    out.append("")
    for reason in s["provisional_reasons"]:
        out.append(f"- {reason}")
    out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--skew-record", default=DEFAULT_SKEW_RECORD)
    parser.add_argument("--zero-skew", action="store_true")
    parser.add_argument("--matrix", default=DEFAULT_MATRIX)
    parser.add_argument("--no-matrix", action="store_true")
    parser.add_argument("--duty-allowance-ns", type=float, default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.duty_allowance_ns is not None and (
                not isfinite(args.duty_allowance_ns) or args.duty_allowance_ns < 0):
            raise BudgetInputError("--duty-allowance-ns must be finite and nonnegative")
        skew = zero_skew() if args.zero_skew else load_skew(Path(args.skew_record), args.root)
        t = terms()
        matrix_result, bit_model = None, None
        if not args.no_matrix:
            doc, cases = load_matrix(Path(args.matrix), args.root)
            bit_model = _load_bit_model()
            matrix_result = compare_matrix(cases, doc["device_period_ps"], bit_model)
        report = build_report(skew, t, args.duty_allowance_ns, matrix_result,
                              args.matrix)
    except BudgetInputError as exc:
        print(f"rx_phase_budget: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=1, default=str))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
