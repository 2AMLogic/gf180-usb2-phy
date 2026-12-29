#!/usr/bin/env python3
"""Receive phase-error budget for DR-0003 gate 1 (issue #572).

DR-0003's "Phase-error budget" is a hand analysis with the receiver skew
left out. This script computes the budget from the shared-pad record and
receiver edge/crossover sweep so it can be re-run when either changes (#573).

Model (DR-0003, "Phase-error budget"). The receiver re-centers its phase
counter on every J/K transition and samples `d` fast ticks after the tick
that first sees the transition. With `u` ticks of detection uncertainty the
data sample lands in `(d, d + u]` ticks after the transition as the input
synchronizer sees it. With `T_f` the fast-clock period:

    early margin  E = d * T_f              strobe after the reference edge
    late margin   L = (N - d - u) * T_f    strobe before the next boundary

The S1 interval-error allowance (1.0 ns) comes off both sides once. The
adjacent-period change has a separate pin limit. Receiver skew comes
off the late side only, because the reference edge opens the eye and the
next transition closes it sooner or later by the difference between the two
polarities' receiver delays. Whichever polarity has the shorter bit cell loses
that difference, so for a J/K source of RXD the term is the magnitude
`abs(fall - rise)`, never the signed value.

Three accountings, none of which subtracts a term twice:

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
    stress          DR-0003's two-clock stress grid: a frequency-only
                    residual, not a USB limit.

How each skew term enters, for a J/K source of RXD (DR-0003's proposal):

    abs(rxd fall - rise)       bit-timing margin, late side; timed from the
                               D+/D- differential crossover (sweep). The
                               shared-pad record times RXD from
                               D+ VDD/2, so its figure is a bench comparison
                               and its contribution is unverified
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
    python3 scripts/rx_phase_budget.py [--skew-record PATH] [--receiver-skew-record PATH] [--zero-skew]
        [--matrix PATH | --no-matrix] [--duty-allowance-ns X] [--json]
Exit codes: 0 budget computed, 1 input error (missing or malformed skew
record, hash mismatch, matrix mismatch), 2 usage error.
"""

from __future__ import annotations

import argparse
import ast
import dataclasses
import hashlib
import importlib.util
import json
import math
import random
import re
import sys
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
from harness.report import worker_pdk, worker_reports  # noqa: E402

LOADED_DUT = "layout/analog/extracted/shared_pad_dut_extracted.spice"
# Only a reviewed (path, SHA-256) pair can establish that the bench connects
# all five cells and times RXD from crossover. Neither current bench does both.
LOADED_CROSSOVER_BENCHES: frozenset[tuple[str, str]] = frozenset()
TESTBENCH_INVENTORY = "signoff/evidence/inventory-testbenches.json"
DEFAULT_SKEW_RECORD = "sim/shared-pad-bus/records/20261229-180628-39ca034.md"
DEFAULT_RECEIVER_SKEW_RECORD = "sim/receiver-skew/records/20261229-180628-39ca034.md"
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

# Coverage a loaded sweep needs before it can close a candidate. Held
# here, not read from the record: a subset record declares a subset grid.
# Stimuli: sim/receiver-skew/testbench (edge time x crossover, plus the repeated
# shared-pad case). Grid: spec/usb2-device-phy.md §8.1.
REQUIRED_STIMULI = ("e4_x13", "e4_x20", "e20_x13", "e20_x20", "spb")
REQUIRED_CORNERS = tuple(
    f"{process}_{temp}c_{supply}v"
    for process in ("tt", "ss", "ff", "fs", "sf")
    for temp in ("-40", "27", "125")
    for supply in ("2.97", "3.30", "3.63"))


class BudgetInputError(Exception):
    """An input is missing, unreadable or inconsistent; never a fallback."""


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
    window of 1 to 7*N ticks. This bounds accumulated phase error directly.
    The separate cycle-to-cycle limit constrains adjacent period differences.
    """
    return t["s1_jitter_interval_ns"].value


def duty_allowance_from_limit_ns(reference_mhz: float, t: dict[str, Term]) -> float:
    """Peak falling-edge phase error the proposed S1 duty limit permits."""
    worst_pct = max(50.0 - t["s1_duty_min_pct"].value,
                    t["s1_duty_max_pct"].value - 50.0)
    return worst_pct / 100.0 * 1000.0 / reference_mhz


# ----------------------------------------------------------------- skew record

@dataclass(frozen=True)
class RecordSource:
    record_id: str
    source: str
    netlist_kind: str
    dut_path: str
    dut_sha256: str
    testbench_path: str
    testbench_sha256: str


@dataclass(frozen=True)
class Skew(RecordSource):
    """Skew and line-state measurements from the shared-pad bus."""

    n_corners: int
    conditions: dict[str, object]
    rxd_asymmetry_max: float
    rxd_asymmetry_corner: str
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
    se0_from_j: tuple[float, float]
    se0_from_k: tuple[float, float]
    provisional_reasons: tuple[str, ...]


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


def _declared_corner_ids(text: str, path: Path) -> set[str]:
    """Every process x temperature x supply corner-id the record declares."""
    grid = _corner_grid(text, path)
    values = {key: [v.split()[0] for v in str(grid[key]).split(",") if v.strip()]
              for key in ("process", "temperature", "supply")}
    return {f"{p}_{temp}c_{volt}v" for p in values["process"]
            for temp in values["temperature"] for volt in values["supply"]}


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
        false_se1_jk_max=0.0, false_se1_jk_corner="",
        false_se1_kj_max=0.0, false_se1_kj_corner="",
        false_se0_max=0.0, false_se0_corner="",
        se_settle_after_rxd_jk_max=0.0, se_settle_after_rxd_jk_corner="",
        se_settle_after_rxd_kj_max=0.0, se_settle_after_rxd_kj_corner="",
        se0_from_j=(0.0, 0.0), se0_from_k=(0.0, 0.0),
        provisional_reasons=reasons,
    )


def _read_skew_record(record_path: Path, root: Path) -> tuple[RecordSource, str, list[dict[str, str]]]:
    """Read a passing result table and verify its DUT and testbench."""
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
    declared = _declared_corner_ids(text, path)
    for required in ("corner-id", "pass/fail"):
        if required not in names:
            raise BudgetInputError(f"{path}: result table lacks {required}")
    data = []
    for row in rows:
        if len(row) != len(names):
            raise BudgetInputError(f"{path}: corner row {row[:1]} has "
                                   f"{len(row)} cells, header has {len(names)}")
        values = dict(zip(names, row))
        if values["pass/fail"].upper() != "PASS":
            raise BudgetInputError(f"{path}: corner {row[0]} is not PASS, so its skew is not usable")
        data.append(values)
    ids = [values["corner-id"] for values in data]
    duplicates = sorted({c for c in ids if ids.count(c) > 1})
    missing = sorted(declared - set(ids))
    unexpected = sorted(set(ids) - declared)
    if duplicates or missing or unexpected:
        raise BudgetInputError(
            f"{path}: result table does not match the declared "
            f"{len(declared)}-corner PVT grid (missing {missing}, duplicate "
            f"{duplicates}, undeclared {unexpected})")
    source = RecordSource(record.group(1), str(record_path), netlist_kind, dut_rel,
                          dut_sha, tb_rel, tb_sha)
    return source, text, data


def _measurement(row: dict[str, str], name: str, path: Path) -> float:
    if name not in row:
        raise BudgetInputError(f"{path}: result table lacks column {name}")
    try:
        value = float(row[name])
    except ValueError:
        raise BudgetInputError(f"{path}: non-numeric {name} at {row['corner-id']}") from None
    if not math.isfinite(value):
        raise BudgetInputError(f"{path}: non-finite {name} at {row['corner-id']}")
    return value


def load_skew(record_path: Path, root: Path = ROOT) -> Skew:
    """Read the shared-pad bit-timing and qualification measurements."""
    source, text, rows = _read_skew_record(record_path, root)
    corners = [row["corner-id"] for row in rows]

    def col(name: str) -> list[float]:
        return [_measurement(row, name, record_path) for row in rows]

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
    tb_file = root / source.testbench_path
    conditions = dict(_testbench_conditions(tb_file.read_text(encoding="utf-8"), tb_file))
    conditions.update(_corner_grid(text, record_path))
    conditions["pvt_points"] = len(corners)
    reasons = (
        "the shared-pad bus has one input condition: host ramp {ramp:g} ns linear, 0 to {level:g} V "
        "full swing behind {ohm:g} ohm, both pads switching together (no "
        "pad-side DP/DM skew); the driver limits of spec/usb2-device-phy.md "
        "§6 span 4-20 ns (10-90 %) and crossover 1.3-2.0 V, and #573 sweeps "
        "them on the receivers alone".format(
            ramp=conditions["host_edge_ramp_ns"],
            level=conditions["host_level_v"],
            ohm=conditions["host_series_ohm"]),
        "delays are measured at VDD/2 crossings only; output transition "
        "durations and the synchronizer flop's input threshold are not in "
        "the record",
        "false SE0 and SE1 still need to be bounded on the loaded shared pads "
        "across edge rates and crossovers for the data strobe and line-state qualifier",
        "the shared-pad record covers full swing. The receiver-only sweep tests "
        "the static 2.4/2.1 V and 2.1/2.4 V cases. Dynamic differential-range "
        "timing and DR-0004 decision 4 remain open",
        "the shared-pad comparison times RXD from D+ crossing VDD/2. "
        "Only delays from the D+/D- differential crossover enter the budget",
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
        **dataclasses.asdict(source),
        n_corners=len(corners), conditions=conditions,
        rxd_asymmetry_max=metrics["rxd_asymmetry"]["max"],
        rxd_asymmetry_corner=metrics["rxd_asymmetry"]["max_corner"],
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


@dataclass(frozen=True)
class Asymmetry:
    corner: str
    asymmetry_ns: float


@dataclass(frozen=True)
class ReceiverSweep(RecordSource):
    pvt_points: int
    cases: dict[str, Asymmetry]
    d_plus_referenced_cases: dict[str, Asymmetry]
    missing_stimuli: tuple[str, ...]
    missing_corners: tuple[str, ...]
    worker_pdk: str | None
    submitter_pdk: str | None
    pdk_pin: str
    model_comparison: str
    stamp_conflict: bool

    @property
    def complete(self) -> bool:
        return not (self.missing_stimuli or self.missing_corners)

    @property
    def loaded(self) -> bool:
        return (self.netlist_kind == "extracted" and self.dut_path == LOADED_DUT
                and (self.testbench_path, self.testbench_sha256) in LOADED_CROSSOVER_BENCHES)

    @property
    def verified_models(self) -> bool:
        return (self.worker_pdk is not None and self.worker_pdk == self.submitter_pdk == self.pdk_pin
                and not self.stamp_conflict and self.model_comparison == "match")


def _execution_provenance(text: str, path: Path) -> tuple[str | None, str, bool]:
    """Require a library match from every job and preserve unavailable reasons."""
    match = re.search(r"^- klt sim: .*?, remote `(.+)`$", text, re.M)
    if not match:
        return None, "unavailable", False
    try:
        remote = ast.literal_eval(match[1]) or {}
        identity = worker_pdk(remote)
        statuses = set()
        reason = "unavailable"
        stamp_conflict = False
        for job, environment in worker_reports(remote):
            stamp = environment.get("pdk_stamp_comparison")
            if stamp is not None and stamp.get("status") != "match":
                stamp_conflict = True
            comparison = job.get("models_lib_comparison") or {}
            status = comparison.get("status")
            statuses.add(status)
            if status == "not_comparable":
                reason = comparison.get("reason") or "unavailable"
    except (ValueError, SyntaxError, TypeError, AttributeError) as exc:
        raise BudgetInputError(f"{path}: malformed worker provenance") from exc
    revision = identity[1] if identity and identity[0] == "gf180mcuD" else None
    if "mismatch" in statuses:
        return revision, "mismatch", stamp_conflict
    if statuses == {"match"}:
        return revision, "match", stamp_conflict
    return revision, reason, stamp_conflict


def load_receiver_sweep(record_path: Path, root: Path = ROOT) -> ReceiverSweep:
    """Largest same-corner RXD polarity difference per sweep stimulus.

    `cases` time RXD from the D+/D- differential crossover, the instant the
    USB jitter limits refer to, and feed the budget. The D+ VDD/2 offset
    changes sign with edge polarity, so referring to D+ changes the width of
    the modeled bit cell: `d_plus_referenced_cases` are for comparison with
    D+-timed bench measurements only.

    A sweep short of `REQUIRED_STIMULI` or `REQUIRED_CORNERS` still loads, for
    diagnostic margins, and names what it lacks.
    """
    source, text, rows = _read_skew_record(record_path, root)
    revision, comparison, stamp_conflict = _execution_provenance(text, record_path)
    submitter = re.search(r"^- Submitter PDK: gf180mcuD @ open_pdks `([0-9a-f]{40})`$", text, re.M)
    try:
        pin = json.loads((root / TESTBENCH_INVENTORY).read_text())["pins"]["gf180mcu_open_pdks"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise BudgetInputError(f"{TESTBENCH_INVENTORY}: cannot read the PDK pin") from exc
    # Either polarity, from its switching check or its RXD delay, identifies a
    # stimulus. A missing partner then fails the measurement read instead of
    # dropping a case.
    stimuli = dict.fromkeys(
        match[1] or match[2] for name in rows[0]
        if (match := re.fullmatch(
            r"sw_(.+)_(?:jk|kj)|dly_rxd_(?:fall|rise)_(.+)_(?:jk|kj)_ns", name)))
    if not stimuli:
        raise BudgetInputError(f"{record_path}: no receiver-skew transition cases")
    cases, d_plus_cases = {}, {}
    for case in stimuli:
        differences, d_plus = [], []
        for row in rows:
            fall = _measurement(row, f"dly_rxd_fall_{case}_jk_ns", record_path)
            rise = _measurement(row, f"dly_rxd_rise_{case}_kj_ns", record_path)
            differences.append(Asymmetry(row["corner-id"], abs(fall - rise)))
            if case == "spb":
                # The repeated shared-pad stimulus records D+ delays directly.
                fall = _measurement(row, "pad_rxd_fall_spb_jk_ns", record_path)
                rise = _measurement(row, "pad_rxd_rise_spb_kj_ns", record_path)
            else:
                fall -= _measurement(row, f"ref_dp_{case}_jk_ns", record_path)
                rise -= _measurement(row, f"ref_dp_{case}_kj_ns", record_path)
            d_plus.append(Asymmetry(row["corner-id"], abs(fall - rise)))
        cases[case] = max(differences, key=lambda entry: entry.asymmetry_ns)
        d_plus_cases[case] = max(d_plus, key=lambda entry: entry.asymmetry_ns)
    # Both polarities must actually switch all three outputs (bit mask 7).
    missing_stimuli = tuple(
        case for case in REQUIRED_STIMULI
        if not all(f"sw_{case}_{edge}" in row
                   and _measurement(row, f"sw_{case}_{edge}", record_path) == 7
                   for row in rows for edge in ("jk", "kj")))
    present = {row["corner-id"] for row in rows}
    return ReceiverSweep(**dataclasses.asdict(source), pvt_points=len(rows), cases=cases,
                         d_plus_referenced_cases=d_plus_cases,
                         worker_pdk=revision, submitter_pdk=submitter[1] if submitter else None,
                         pdk_pin=pin, model_comparison=comparison, stamp_conflict=stamp_conflict,
                         missing_stimuli=missing_stimuli,
                         missing_corners=tuple(c for c in REQUIRED_CORNERS if c not in present))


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


def budget_for(cand: Candidate, d: int, skew: Skew, t: dict[str, Term],
               duty_allowance_ns: float | None = None,
               extra_late_skew_ns: float = 0.0) -> Budget:
    """One candidate at one `d`. `extra_late_skew_ns` is a negative control."""
    ui = t["ui_ns"].value
    tf = ui / cand.ticks
    if not 1 <= d or d + cand.u > cand.ticks:
        raise BudgetInputError(f"{cand.key}: d = {d} is outside 1..{cand.ticks - cand.u}")
    # Only a both-edges scheme samples on the edge whose position the duty
    # cycle moves. `duty_allowance_ns` overrides the proposed S1 limit.
    if not cand.needs_duty_cycle_limit:
        duty = 0.0
    elif duty_allowance_ns is None:
        duty = duty_allowance_from_limit_ns(cand.reference_mhz, t)
    else:
        duty = float(duty_allowance_ns)
    clock = clock_allowance_ns(t)
    asym = skew.rxd_asymmetry_max
    early = d * tf
    late = (cand.ticks - d - cand.u) * tf
    early_net = early - clock - duty
    late_net = late - clock - asym - extra_late_skew_ns - duty
    worst = min(early_net, late_net)
    side = "both" if early_net == late_net else ("early" if early_net < late_net else "late")
    drift_ui = t["free_run_ui"].value * ui
    return Budget(
        candidate=cand, d=d, fast_period_ns=tf, early_ns=early, late_ns=late,
        clock_allowance_ns=clock, asymmetry_ns=asym,
        duty_allowance_ns=duty,
        early_net_ns=early_net, late_net_ns=late_net, binding_side=side,
        table74_consecutive_ns=worst - t["t74_consecutive_ns"].value,
        table74_paired_ns=worst - t["t74_paired_ns"].value,
        clock_explicit_consecutive_ns=(worst - t["tjr_consecutive_ns"].value
                                       - drift_ui * t["device_ppm"].value * 1e-6),
        clock_explicit_paired_ns=(worst - t["tjr_paired_ns"].value
                                  - drift_ui * t["device_ppm"].value * 1e-6),
        stress_residual_ns=(worst - drift_ui * abs(_rel_ppm(STRESS_RATIOS[0])) * 1e-6),
        endpoint_residual_ns=(worst - drift_ui * abs(_rel_ppm(HOST_ENDPOINT_RATIOS[0])) * 1e-6),
        first_k_margin_ns=late_net - t["first_bit_distortion_ns"].value,
        first_k_rule=("SOP-only sensitivity: move the opening J-to-K edge, "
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


def choose_d(cand: Candidate, skew: Skew, t: dict[str, Term],
             duty_allowance_ns: float | None = None) -> int:
    """The `d` that maximizes the Table 7-4 consecutive margin.

    Ties go to the earlier strobe, which leaves the most room for the
    first-K check and matches the hand table's choices.
    """
    best_d, best_key = None, None
    for d in range(1, cand.ticks - cand.u + 1):
        b = budget_for(cand, d, skew, t, duty_allowance_ns)
        key = (min(b.table74_consecutive_ns, b.table74_paired_ns), -b.early_net_ns)
        if best_key is None or key > best_key:
            best_d, best_key = d, key
    assert best_d is not None
    return best_d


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
                 matrix_result: dict | None, matrix_path: str,
                 receiver_sweep: ReceiverSweep | None = None) -> dict:
    budgets = []
    verdicts = {}
    bit_closing, not_closing, incomplete, diagnostic = [], [], [], []
    zero = skew.record_id == "zero-skew"
    if zero:
        stimuli = {"zero_skew": skew}
    elif receiver_sweep is None:
        raise BudgetInputError("no sweep of crossover-referenced RXD delays")
    else:
        stimuli = {case: dataclasses.replace(skew, rxd_asymmetry_max=entry.asymmetry_ns)
                   for case, entry in receiver_sweep.cases.items()}
    # One strobe must work for every stimulus. Only the late margin depends
    # on asymmetry, and it decreases monotonically with its magnitude.
    worst_case = max(stimuli, key=lambda case: stimuli[case].rxd_asymmetry_max)
    stimulus_margins = {case: {} for case in stimuli}
    for cand in CANDIDATES:
        d = choose_d(cand, stimuli[worst_case], t, duty_allowance_ns)
        for case, stimulus in stimuli.items():
            stimulus_margins[case][cand.key] = budget_for(
                cand, d, stimulus, t, duty_allowance_ns).table74_consecutive_ns
        budget = budget_for(cand, d, stimuli[worst_case], t, duty_allowance_ns)
        budgets.append(budget)
        # A negative margin stands on partial coverage: more stimuli or corners
        # can only raise the worst asymmetry. A passing one does not.
        if zero:
            verdicts[cand.key] = "zero-skew reproduction"
        elif not budget.bit_budget_closes():
            not_closing.append(cand.key)
            verdicts[cand.key] = "does not close"
        elif not receiver_sweep.complete:
            incomplete.append(cand.key)
            verdicts[cand.key] = "incomplete coverage (diagnostic margin, no verdict)"
        elif not receiver_sweep.loaded:
            diagnostic.append(cand.key)
            verdicts[cand.key] = "positive on receiver-only stimuli (provisional; shared-pad unverified)"
        elif not receiver_sweep.verified_models:
            diagnostic.append(cand.key)
            verdicts[cand.key] = "positive on loaded pad (provisional; pinned models unverified)"
        else:
            bit_closing.append(cand.key)
            verdicts[cand.key] = "closes the steady-state bit budget (provisional)"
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
    reasons = list(skew.provisional_reasons)
    loaded = receiver_sweep is not None and receiver_sweep.loaded
    if receiver_sweep and not loaded:
        reasons.append("the loaded shared-pad crossover delays are unverified")
    if receiver_sweep and not receiver_sweep.verified_models:
        reasons.append("the sweep has no verified model-library match at the repository PDK pin")
    return {
        "reproduction_mode": zero,
        "skew": {
            "record_id": skew.record_id, "source": skew.source,
            "netlist_kind": skew.netlist_kind, "dut_path": skew.dut_path,
            "dut_sha256": skew.dut_sha256, "testbench_path": skew.testbench_path,
            "testbench_sha256": skew.testbench_sha256,
            "pvt_points": skew.n_corners, "conditions": skew.conditions,
            "rxd_asymmetry_max_ns": skew.rxd_asymmetry_max,
            "rxd_asymmetry_corner": skew.rxd_asymmetry_corner,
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
            "se0_from_j_ns": list(skew.se0_from_j),
            "se0_from_k_ns": list(skew.se0_from_k),
            "provisional_reasons": reasons,
        },
        "terms": {k: {"value": v.value, "unit": v.unit, "source": v.source}
                  for k, v in t.items()},
        "stress_ppm": [_rel_ppm(r) for r in STRESS_RATIOS],
        "endpoint_ppm": [_rel_ppm(r) for r in HOST_ENDPOINT_RATIOS],
        "hand_table_reproduction": hand_rows,
        "budgets": [dataclasses.asdict(b) for b in budgets],
        "budget_verdicts": verdicts,
        "receiver_sweep": dataclasses.asdict(receiver_sweep) if receiver_sweep else None,
        "stimulus_table74_consecutive_ns": {} if zero else stimulus_margins,
        "shared_pad_crossover_asymmetry": "measured" if loaded else "unverified",
        "closing_bit_budget": bit_closing,
        "diagnostic": diagnostic,
        "not_closing": not_closing,
        "incomplete": incomplete,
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
        out.append(f"Input conditions: host ramp {c['host_edge_ramp_ns']:g} ns linear, "
                   f"0 to {c['host_level_v']:g} V full swing behind "
                   f"{c['host_series_ohm']:g} ohm; pad and output crossings at "
                   f"{c['pad_and_output_crossing']}; process {c['process']}; "
                   f"temperature {c['temperature']}; supply {c['supply']}.")
        out.append("")
        out.append("## Shared-pad skew (ns)")
        out.append("")
        out.append("| quantity | worst value | corner | enters as |")
        out.append("|---|---:|---|---|")
        out.append(f"| RXD rise/fall delay difference (magnitude) | {s['rxd_asymmetry_max_ns']:.2f} | "
                   f"`{s['rxd_asymmetry_corner']}` | D+-referenced bench comparison, not a budget input |")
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
               "for both patterns because a rule that re-centers on every "
               "transition never free-runs 14 UI. The S1 interval-error bound "
               "costs 1.0 ns once. A one-tick window measures period error "
               "relative to the mean. Cycle-to-cycle jitter measures the change "
               "between adjacent periods and needs a separate pin check.")
    out.append("")
    loaded = report["shared_pad_crossover_asymmetry"] == "measured"
    scope = "loaded shared pad" if loaded else "receiver-only stimuli"
    scope += ", timed from differential crossover"
    if report["reproduction_mode"]:
        scope = "zero skew"
    out.append(f"## Candidates ({scope}, ns of margin)")
    out.append("")
    sweep = report["receiver_sweep"]
    if sweep:
        out.append(f"Sweep worker open_pdks `{sweep['worker_pdk'] or 'unknown'}`, "
                   f"submitter `{sweep['submitter_pdk'] or 'unknown'}`, "
                   f"repository pin `{sweep['pdk_pin']}`, model library comparison "
                   f"`{sweep['model_comparison']}`. Closure requires a verified loaded "
                   "crossover bench and matching models at the pin.")
        if sweep["stamp_conflict"]:
            out.append("A worker reported a conflicting or unverified PDK stamp comparison.")
        out.append("")
    if sweep and (sweep["missing_stimuli"] or sweep["missing_corners"]):
        out.append("**Incomplete receiver sweep: the margins below are diagnostic and "
                   "no candidate closes on them.** Missing stimuli: "
                   f"{', '.join(sweep['missing_stimuli']) or 'none'}. Missing §8.1 "
                   f"corners: {len(sweep['missing_corners'])} of {len(REQUIRED_CORNERS)}.")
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
               f"Positive diagnostic margins: {', '.join(report['diagnostic']) or 'none'}. "
               f"Does not close: "
               f"{', '.join(report['not_closing']) or 'none'}. Incomplete coverage: "
               f"{', '.join(report['incomplete']) or 'none'}. No candidate is selected.")
    out.append("")
    out.append("Early E is `d` ticks after the reference edge less the clock allowance; "
               "late L is the ticks before the next boundary less the clock allowance "
               "and the RXD rise/fall asymmetry; a both-edges scheme also loses the "
               "duty-cycle allowance from both. First K: "
               f"{report['first_k_rule']}")
    out.append("")
    if sweep:
        out.append("## Table 7-4 consecutive margin by stimulus (ns)")
        out.append("")
        out.append(f"Sweep `{sweep['source']}` on `{sweep['dut_path']}`, {sweep['pvt_points']} PVT points. "
                   "RXD delays are timed from the D+/D- differential crossover. The D+ "
                   "column refers the same delays to D+ VDD/2, for bench comparison only. "
                   "The sweep's spb case repeats the shared-pad stimulus.")
        out.append("")
        keys = [b["candidate"]["key"] for b in budgets]
        out.append("| stimulus | max asymmetry (ns) | corner | D+-referenced (ns) | "
                   + " | ".join(keys) + " |")
        out.append("|---|---:|---|---:|" + "---:|" * len(keys))
        for case, entry in sweep["cases"].items():
            margins = report["stimulus_table74_consecutive_ns"][case]
            out.append(f"| {case} | {entry['asymmetry_ns']:.4f} | `{entry['corner']}` | "
                       f"{sweep['d_plus_referenced_cases'][case]['asymmetry_ns']:.4f} | "
                       + " | ".join(_fmt(margins[key]) for key in keys) + " |")
        out.append("")
        out.append("Each column uses one strobe delay across all rows. Each polarity pair "
                   "comes from one stimulus at one corner.")
        if not loaded:
            out.append("The loaded five-block shared pad's crossover-referenced delays are unverified.")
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
    parser.add_argument("--skew-record", default=DEFAULT_SKEW_RECORD, help="shared-pad-bus record")
    parser.add_argument("--receiver-skew-record", default=DEFAULT_RECEIVER_SKEW_RECORD,
                        help="receiver-skew edge and crossover sweep record")
    parser.add_argument("--zero-skew", action="store_true")
    parser.add_argument("--matrix", default=DEFAULT_MATRIX)
    parser.add_argument("--no-matrix", action="store_true")
    parser.add_argument("--duty-allowance-ns", type=float, default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        skew = zero_skew() if args.zero_skew else load_skew(Path(args.skew_record), args.root)
        sweep = (None if args.zero_skew
                 else load_receiver_sweep(Path(args.receiver_skew_record), args.root))
        t = terms()
        matrix_result, bit_model = None, None
        if not args.no_matrix:
            doc, cases = load_matrix(Path(args.matrix), args.root)
            bit_model = _load_bit_model()
            matrix_result = compare_matrix(cases, doc["device_period_ps"], bit_model)
        report = build_report(skew, t, args.duty_allowance_ns, matrix_result,
                              args.matrix, sweep)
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
