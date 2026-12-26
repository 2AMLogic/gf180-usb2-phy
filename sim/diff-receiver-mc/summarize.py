#!/usr/bin/env python3
"""Per-PVT-point summary and gate check for a differential-receiver MC campaign.

    python3 sim/diff-receiver-mc/summarize.py WORKDIR [--schematic-yield PATH] [--expected-n N] [-o OUT]

WORKDIR is what ``build_requests.py`` wrote and ``klt sim --format json``
reported into: ``<variant>/report.json`` beside ``<variant>/deck-provenance.json``
for each variant present. A full ``klt sim`` report is tens of MB, so the
reports are not committed; this writes the compact document that is. For every
variant it records the DUT provenance and the report's sha256, then for each
of the 45 PVT points and each measurement the n, mean, sample sigma, min and
max that the report already carries in ``measurements[].monte_carlo.by_corner``
-- nothing is recomputed from raw samples. The pooled figures are the same
report's ``monte_carlo`` roll-up over all points, and ``--schematic-yield``
sets them beside a committed ``klt yield`` report's ``distribution`` block.

The ``gates`` block is the issue #579 acceptance criteria, evaluated on
whatever the reports hold. The nine ratified measurements are pinned from
``sim/diff-receiver-sensitivity/testbench/tb.json``, never read off a report,
so a report carrying fewer rows cannot pass by its own account:

* ``complete`` (per variant): all 45 points present, N at each equal to
  ``--expected-n`` (default 100), all nine measurements at every point, no
  errored, inconclusive or failed unit, and every limit equal to the
  ratified one;
* ``deck_provenance_tied`` (per variant): the report's
  ``environment.netlist_sha256`` (the deck the fleet staged) equals
  ``deck-provenance.json``'s ``body_spice_sha256``, and the DUT is classed
  ``extracted``;
* ``control_sigma_zero``: ``control`` sigma exactly 0 for every one of the
  nine measurements at every point;
* ``mismatch_vth_sigma_positive``: ``mismatch`` sigma > 0 for the three
  ``vth_*`` rows at every point (``hi_*``/``lo_*`` are reported, not required);
* ``same_dut_all_variants``, ``same_n_all_variants``,
  ``same_seed_all_variants``: every present variant's DUT record, N and seed
  (from the report's own ``environment.monte_carlo``) are identical, because
  "control 0, mismatch above 0" is only evidence about one deck if the
  variants ran the same deck, draws and seed.

Exit status is 0 when every variant is present and every gate passes, 1
otherwise; a gate whose variant is absent is not evaluated, so a pilot's own
gates can be read off the document while its exit status stays 1.
Negative-control detection (``degraded``, ``degraded_neg``) is `klt yield`'s
verdict, not this script's, and stays in its committed report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parent

VARIANTS = ("mismatch", "control", "degraded", "degraded_neg")
PER_VARIANT_GATES = ("complete", "deck_provenance_tied")
# What the four variants must share for "control sigma 0, mismatch sigma > 0"
# to be evidence about one deck: the same netlist, the same N and the same seed.
CAMPAIGN_GATES = ("same_dut_all_variants", "same_n_all_variants", "same_seed_all_variants")
EXPECTED_POINTS = 45
DEFAULT_N = 100
VTH_ROWS = ("vth_cm080_mv", "vth_cm165_mv", "vth_cm250_mv")
STAT_KEYS = ("n", "errored", "inconclusive", "mean", "stddev", "min", "max")


# The nine ratified rows, pinned here rather than read off a report: a report
# carrying fewer measurements must not be "complete" by its own account.
_TB = json.loads((SIM / "diff-receiver-sensitivity" / "testbench" / "tb.json").read_text())
EXPECTED_ROWS = tuple(_TB["checks"])


def ratified_limits(name: str) -> dict:
    """The tb.json check for ``name`` with ``scale`` divided out, as klt reports it."""
    scale = _TB["klt_measure"][name].get("scale", 1.0)
    check = _TB["checks"][name]
    return {"min": check["min"] / scale, "max": check["max"] / scale}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_variant(workdir: Path, variant: str) -> dict:
    d = workdir / variant
    report_path, prov_path = d / "report.json", d / "deck-provenance.json"
    if not report_path.is_file() or not report_path.read_text().strip():
        return {}  # absent, or a `klt sim` client still running with stdout redirected here
    report = json.loads(report_path.read_text())
    provenance = json.loads(prov_path.read_text()) if prov_path.is_file() else None
    # The report names the deck it staged by digest; that is what ties the
    # provenance record to what the fleet actually simulated.
    staged = (report.get("environment") or {}).get("netlist_sha256")
    if provenance and staged and staged != provenance.get("body_spice_sha256"):
        raise SystemExit(f"{report_path}: staged netlist sha256 {staged} differs from deck-provenance.json")
    deck = d / "body.spice"
    if provenance and deck.is_file() and sha256_file(deck) != provenance.get("body_spice_sha256"):
        raise SystemExit(f"{deck}: sha256 differs from deck-provenance.json")
    # Points keep the report's own order (its process-corner order, then
    # supply, then temperature), the order the request declared them in.
    points: dict[str, dict] = {}
    pooled, limits = {}, {}
    for m in report["measurements"]:
        mc = m["monte_carlo"]
        pooled[m["name"]] = {k: mc[k] for k in STAT_KEYS}
        limits[m["name"]] = m["limits"]
        for c in mc["by_corner"]:
            points.setdefault(c["corner_id"], {})[m["name"]] = {k: c[k] for k in STAT_KEYS}
    runtimes = [c["runtime_s"] for c in report["corners"] if c.get("runtime_s") is not None]
    fleet = ((report.get("environment") or {}).get("remote") or {}).get("fleet") or []
    mc_env = (report.get("environment") or {}).get("monte_carlo") or {}
    return {
        "deck_provenance": provenance,
        "staged_deck_sha256": staged,
        "deck_provenance_tied": bool(provenance and staged and staged == provenance.get("body_spice_sha256")),
        "report_sha256": sha256_file(report_path),
        "status": report["status"],
        "units": {k: report[k] for k in ("corner_count", "passed", "failed", "errored", "inconclusive")},
        "monte_carlo": {k: mc_env.get(k) for k in ("n", "seed", "vary")},
        "klt_version": (report.get("provenance") or {}).get("klt_version"),
        "engine_version": (report.get("environment") or {}).get("engine_version"),
        # one entry per shard that ran; a shard lost before launch is a null in the fleet array
        "jobs": [{"job_id": f.get("job_id"), "state": f.get("state"), "instance_type": f.get("instance_type"),
                  "elapsed_seconds": f.get("elapsed_seconds")} for f in fleet if f],
        "unit_runtime_s": {"min": min(runtimes), "max": max(runtimes)} if runtimes else None,
        "limits": limits,
        "pooled": pooled,
        "points": points,
    }


def gate_complete(variant: dict, expected_n: int) -> dict:
    points, names, units = variant["points"], list(variant["pooled"]), variant["units"]
    ns = {c["n"] for stats in points.values() for c in stats.values()}
    required_rows = set(EXPECTED_ROWS)
    rows_ok = set(names) == required_rows
    bad_points = sorted(
        p for p, stats in points.items()
        if stats.keys() != required_rows or any(c["errored"] or c["inconclusive"] for c in stats.values())
    )
    limits_ok = variant["limits"] == {name: ratified_limits(name) for name in EXPECTED_ROWS}
    ok = (
        len(points) == EXPECTED_POINTS and rows_ok and not bad_points
        and ns == {expected_n} and (variant.get("monte_carlo") or {}).get("n") == expected_n
        and units["errored"] == 0 and units["inconclusive"] == 0
        and units["failed"] == 0 and units["passed"] == units["corner_count"]
        and limits_ok and variant["status"] == "pass"
    )
    return {
        "ok": ok,
        "points_present": len(points),
        "n_per_point": sorted(ns),
        "expected_n": expected_n,
        "measurements_present": names,
        "all_ratified_measurements_present": rows_ok,
        "units": units,
        "limits_match_ratified_spec": limits_ok,
        "points_incomplete_or_errored": bad_points,
        "status": variant["status"],
    }


def gate_sigma(variant: dict, rows: tuple[str, ...], exactly_zero: bool) -> dict:
    def violations(stats: dict) -> list[str]:
        return [r for r in rows if r not in stats or stats[r]["stddev"] is None
                or (stats[r]["stddev"] != 0.0 if exactly_zero else not stats[r]["stddev"] > 0.0)]
    per_point = {p: violations(stats) for p, stats in variant["points"].items()}
    bad = {p: v for p, v in per_point.items() if v}
    sigmas = {r: [s[r]["stddev"] for s in variant["points"].values() if r in s and s[r]["stddev"] is not None] for r in rows}
    return {"ok": not bad and len(variant["points"]) == EXPECTED_POINTS, "rows": list(rows), "violations": bad,
            "max_sigma_over_points": {r: max(v) if v else None for r, v in sigmas.items()}}


def gate_same(variants: dict, field: str, label: str) -> dict:
    """One value of ``field`` across every present variant, taken from the report's own record."""
    values = {v: d["monte_carlo"].get(field) for v, d in variants.items()}
    ok = all(type(value) is int for value in values.values()) and len(set(values.values())) == 1
    return {"ok": ok, "by_variant": values, "what": label}


def compare_schematic(variant: dict, schematic: dict) -> dict:
    """Pooled mean/sigma of each measurement against a committed ``klt yield`` report."""
    out = {}
    for m in schematic["measurements"]:
        p, s = variant["pooled"].get(m["name"]), m["distribution"]
        if p is None:
            continue
        out[m["name"]] = {
            "extracted_mean": p["mean"], "extracted_sigma": p["stddev"], "extracted_n": p["n"],
            "schematic_mean": s["mean"], "schematic_sigma": s["stddev"], "schematic_n": m["n"],
            "mean_shift": p["mean"] - s["mean"],
            "sigma_ratio": p["stddev"] / s["stddev"] if s["stddev"] else None,
        }
    return out


def build(workdir: Path, schematic_yield: Path | None, expected_n: int = DEFAULT_N) -> dict:
    variants = {v: d for v in VARIANTS if (d := load_variant(workdir, v))}
    duts = {}
    for v, d in variants.items():
        provenance = d["deck_provenance"] or {}
        identity = {k: provenance.get(k) for k in ("dut", "dut_sha256", "dut_provenance_class")}
        if all(isinstance(value, str) and value.strip() for value in identity.values()):
            duts[v] = identity
    gates = {
        "complete": {v: gate_complete(d, expected_n) for v, d in variants.items()},
        "deck_provenance_tied": {
            v: {"ok": v in duts and d["deck_provenance_tied"] and duts[v]["dut_provenance_class"] == "extracted",
                "dut": (d["deck_provenance"] or {}).get("dut"), "dut_sha256": (d["deck_provenance"] or {}).get("dut_sha256"),
                "staged_deck_sha256": d["staged_deck_sha256"]}
            for v, d in variants.items()
        },
    }
    if "control" in variants:
        gates["control_sigma_zero"] = gate_sigma(variants["control"], EXPECTED_ROWS, True)
    if "mismatch" in variants:
        gates["mismatch_vth_sigma_positive"] = gate_sigma(variants["mismatch"], VTH_ROWS, False)
    distinct_duts = {json.dumps(x, sort_keys=True) for x in duts.values()}
    gates["same_dut_all_variants"] = {
        "ok": len(duts) == len(variants) and len(distinct_duts) == 1, "what": "DUT path, sha256 and provenance class",
        "distinct_duts": sorted(distinct_duts),
    }
    gates["same_n_all_variants"] = gate_same(variants, "n", "samples per point (environment.monte_carlo.n)")
    gates["same_seed_all_variants"] = gate_same(variants, "seed", "Monte Carlo seed (environment.monte_carlo.seed)")
    out = {
        "schema_version": 1,
        "dut_by_variant": duts,
        "expected_n": expected_n,
        "variants": variants,
        "gates": gates,
    }
    if schematic_yield and "mismatch" in variants:
        out["pooled_vs_schematic"] = {
            "schematic_report": schematic_yield.name,
            "schematic_report_sha256": sha256_file(schematic_yield),
            "mismatch": compare_schematic(variants["mismatch"], json.loads(schematic_yield.read_text())),
        }
    evaluated = [g for k in PER_VARIANT_GATES for g in gates[k].values()] + [
        g for k, g in gates.items() if k not in PER_VARIANT_GATES
    ]
    # A pilot (some variants absent) can show every gate it has passing; it is
    # still not a campaign, so the overall verdict needs all four variants.
    out["all_gates_pass"] = set(variants) == set(VARIANTS) and all(g["ok"] for g in evaluated)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("workdir", type=Path)
    ap.add_argument("--schematic-yield", type=Path, default=HERE / "results" / "20261105-n100" / "yield.json",
                    help="committed `klt yield` report to compare pooled figures with")
    ap.add_argument("--expected-n", type=int, default=DEFAULT_N,
                    help="samples per point every variant must show (default: the campaign's 100)")
    ap.add_argument("-o", "--output", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)
    doc = build(args.workdir, args.schematic_yield, args.expected_n)
    text = json.dumps(doc, indent=2) + "\n"
    if args.output:
        args.output.write_text(text)
    else:
        sys.stdout.write(text)
    return 0 if doc["all_gates_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
