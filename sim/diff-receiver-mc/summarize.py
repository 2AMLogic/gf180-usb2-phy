#!/usr/bin/env python3
"""Per-PVT-point summary and gate check for a differential-receiver MC campaign.

    python3 sim/diff-receiver-mc/summarize.py WORKDIR [--schematic-yield PATH] [--expected-n N] [-o OUT]

WORKDIR is what ``build_requests.py`` wrote and ``klt sim --format json``
reported into: ``<variant>/report.json`` beside ``<variant>/deck-provenance.json``
for each variant present. The staged request and worker report for each job
go in ``<variant>/fleet/<job_id>/{request,report}.json``. A full report is tens of MB, so the
reports are not committed; this writes the compact document that is. For every
variant it records the DUT provenance and the report's sha256, then for each
of the 45 PVT points and each measurement the n, mean, sample sigma, min and
max calculated from the individual draws. ``--schematic-yield`` sets the
pooled figures beside a committed ``klt yield``
report's ``distribution`` block.

The ``gates`` block is the issue #579 acceptance criteria, evaluated on
whatever the reports hold. The nine ratified measurements are pinned from
``sim/diff-receiver-sensitivity/testbench/tb.json``, never read off a report,
so a report carrying fewer rows cannot pass by its own account:

* ``complete`` (per variant): the exact request grid, N at each point equal
  to ``--expected-n`` (default 100), all nine ratified measurements and
  limits, the builder's mismatch variation mode and strength, and no errored or
  inconclusive units. Only the injected controls may have measured limit
  failures.
* ``deck_provenance_tied`` (per variant): the deck digest in every worker
  report, and in the variant's sidecar, equals that of the deck rebuilt from
  the testbench, variant settings and the repository's current selected
  extraction (``SELECTED_DUT``).
* ``fleet_provenance`` (per variant): the reported fleet jobs account for
  every draw exactly once, and no draws come from a client checkpoint.
* ``process_sections`` (per variant): the executed requests select the
  builder's model-section bundle for each process corner.
* ``measurement_definitions`` (per variant): the executed requests use all
  nine measurement cards and their limits from the request builder.
* ``analysis`` (per variant): the executed requests run the testbench's
  analysis on its supply and temperature axes, with no per-point override.
* ``model_library`` (per variant): every worker hashed the model files it was
  sent, and they are exactly what ``klt`` stages from this PDK (batch dry run).
* ``seed_schedule`` (per variant): the seeds at every point and sample index
  are the ones ``klt`` plans for the builder's request (same dry run).
* ``schematic_comparison``: ``--schematic-yield`` is readable and yields all
  nine pooled comparisons.
* ``reports_readable``: every report and sidecar present could be parsed. An
  unreadable variant is named and the others are still summarized.
* ``negative_control``: compare each injected control with mismatch using
  ``klt yield-samples`` and ``klt yield`` (requires klayout-tools[yield]).
  Require detection on all threshold and low rows for ``degraded`` and
  all high rows for ``degraded_neg``;
* ``control_sigma_zero``: ``control`` sigma exactly 0 for every one of the
  nine measurements at every point;
* ``mismatch_vth_sigma_positive``: ``mismatch`` sigma > 0 for the three
  ``vth_*`` rows at every point (``hi_*``/``lo_*`` are reported, not required);
* ``same_dut_all_variants``, ``same_n_all_variants``,
  ``same_seed_all_variants``: every present variant's DUT record, N and seed
  (from the report's own ``environment.monte_carlo``) are identical.
* ``same_draw_seeds_all_variants`` checks that each report records one seed
  tuple per PVT point and sample index, and the sorted tuples have the same
  digest.

Grading needs the PDK and the ``klt`` that submitted the campaign on ``PATH``:
the seed schedule and staged model files come from its dry run. The worker
request shape checked here is klt 0.9.2's; 0.10.0's shard requests carry a
subset of the same keys.

Exit status is 0 only for all four variants at N=100 with every gate passing.
Smaller pilots can be evaluated at their own N and always exit 1.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parent
REPO = SIM.parent
sys.path.insert(0, str(SIM))

from harness import corners, klt_backend, mc_requests, testbench  # noqa: E402
from harness.pdk import find_pdk  # noqa: E402

_spec = importlib.util.spec_from_file_location("diff_receiver_mc_build", HERE / "build_requests.py")
builder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(builder)

VARIANTS = ("mismatch", "control", "degraded", "degraded_neg")
INPUT_GATES = ("complete", "deck_provenance_tied", "fleet_provenance", "process_sections",
               "measurement_definitions", "analysis", "model_library", "seed_schedule")
PER_VARIANT_GATES = (*INPUT_GATES, "negative_control")
CAMPAIGN_GATES = ("same_dut_all_variants", "schematic_comparison", "same_n_all_variants", "same_seed_all_variants",
                  "same_draw_seeds_all_variants")
CAMPAIGN_N = 100

# The extraction the campaign is about. Its digest is read when grading, so a
# run on an earlier extraction at the same path does not count.
SELECTED_DUT = "layout/analog/extracted/differential_receiver_parasitic_reordered.spice"
MODEL_LIB_NAME = Path(klt_backend.MODELS_LIB).name


# The nine ratified rows, pinned here rather than read off a report: a report
# carrying fewer measurements must not be "complete" by its own account.
_TB = json.loads((SIM / "diff-receiver-sensitivity" / "testbench" / "tb.json").read_text())
EXPECTED_ROWS = tuple(_TB["checks"])
EXPECTED_MEASUREMENTS = mc_requests.measurement_definitions(_TB)
EXPECTED_LIMITS = {m["name"]: m["limits"] for m in EXPECTED_MEASUREMENTS}
VTH_ROWS = tuple(r for r in EXPECTED_ROWS if r.startswith("vth_"))
INJECTED_ROWS = {
    "degraded": tuple(r for r in EXPECTED_ROWS if r.startswith(("vth_", "lo_"))),
    "degraded_neg": tuple(r for r in EXPECTED_ROWS if r.startswith("hi_")),
}

# Use the request builder's process and supply expansion and klt's
# unsampled corner ID format (the harness log filenames use a different format).
PROCESS_CORNERS = corners.resolve_corners(_TB["corners"])
EXPECTED_SECTIONS = {c.name: list(c.sections) for c in PROCESS_CORNERS}
SUPPLY_SOURCE = _TB.get("klt_supply_source", "vsup")
EXPECTED_GRID = {
    f"{p.corner.name}/{p.vdd:.3f}V/{p.temp_c:g}C": (p.corner.name, p.vdd, p.temp_c)
    for p in corners.build_grid(
        PROCESS_CORNERS,
        _TB["temperatures_c"],
        corners.supply_points(_TB["nominal_supply_v"], _TB["supply_tolerance"]),
    )
}
EXPECTED_POINTS = EXPECTED_GRID.keys()
_ANALYSIS = _TB["analyses"][0].split(None, 1)
EXPECTED_ANALYSIS = {"kind": _ANALYSIS[0], "args": _ANALYSIS[1]}
EXPECTED_SUPPLIES = sorted(corners.supply_points(_TB["nominal_supply_v"], _TB["supply_tolerance"]))
EXPECTED_TEMPERATURES = sorted(_TB["temperatures_c"])
# Everything klt 0.9.2 puts in a worker request for this campaign. Anything else
# could change what was simulated, so it is not accepted unexamined.
REQUEST_KEYS = {"netlist", "engine", "models", "analysis", "measurements", "options", "backend",
                "corners", "monte_carlo", "_explicit_points", "_staged_model_inputs"}
OPTION_KEYS = {"timeout_s", "keep_artifacts", "waveforms", "max_workers", "stage_model_inputs"}
POINT_KEYS = {"process", "process_sections", "process_section_libs", "supply_v", "temperature_c",
              "sample_index", "mc_seed", "variant", "mc_injected", "supply_waveforms"}

JOB_ID = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*")
SHA256 = re.compile(r"[0-9a-f]{64}")
# These fields survive klt's assembly of the collected draws. Artifact paths
# and diagnostics can be rewritten during collection.
DRAW_FIELDS = ("process", "supply_v", "temperature_c", "monte_carlo", "status", "measurements")


def seed_digest(seeds_by_draw: dict) -> str:
    encoded = json.dumps(sorted(seeds_by_draw.items()), separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def expected_inputs(expected_n: int) -> dict:
    """What the campaign must have run, derived from the repository and ``klt``.

    Decks are rebuilt from the testbench and the selected extraction. The seed
    schedule and the staged model files (source and shipped digests, under the
    names klt ships them as) come from a batch dry run of the builder's request,
    which submits nothing. Nothing here is read from the campaign workdir. On
    any failure the result holds ``error`` and the gates that need it stay open.
    """
    try:
        tb = testbench.load(builder.SOURCE_TB, dut=SELECTED_DUT)
        pdk = find_pdk()
        inputs = {v: builder.build_inputs(tb, pdk, v, expected_n, mc_requests.DEFAULT_SEED,
                                          mc_requests.DEFAULT_TIMEOUT_S) for v in VARIANTS}
        deck, request = inputs["mismatch"]
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "body.spice").write_bytes(deck.encode())
            (Path(tmp) / "request.json").write_text(json.dumps(request))
            dry = json.loads(subprocess.check_output(
                ["klt", "sim", "request.json", "--backend", "batch", "--dry-run", "--format", "json"],
                cwd=tmp, stderr=subprocess.PIPE,
            ))
        schedule = {
            (unit["corner_id"].rpartition("/mc")[0], unit["sample_index"]):
                (unit["rndseed"], unit["process_seed"], unit["mismatch_seed"])
            for unit in dry["units"]
        }
        staged = {e["name"]: {"sha256": e["sha256"], "source_sha256": e["source_sha256"]}
                  for e in dry["staged_files"]}
        if len(schedule) != len(EXPECTED_POINTS) * expected_n or MODEL_LIB_NAME not in staged:
            raise ValueError("klt dry run lacks the full seed schedule or the staged model library")
        return {
            "deck_sha256": {v: hashlib.sha256(d.encode()).hexdigest() for v, (d, _) in inputs.items()},
            "seed_schedule_sha256": seed_digest(schedule),
            "staged_model_files": staged,
        }
    except subprocess.CalledProcessError as exc:
        return {"error": exc.stderr.decode(errors="replace").strip() or str(exc)}
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {exc}"}


def summarize_monte_carlo(variant: str, settings: dict, draws: list[dict]) -> dict:
    """Resolve klt's optional override of the builder's gf180 mismatch switch."""
    deck_scale = 0 if variant == "control" else 1
    override = {k: settings[k] for k in ("mismatch_scale", "mismatch_param") if k in settings}
    effective = deck_scale
    if override:
        effective = override.get("mismatch_scale")
        if type(effective) not in (int, float) or override.get("mismatch_param") != "sw_stat_mismatch":
            effective = None

    def draw_confirms_scale(draw: dict) -> bool:
        sample = draw.get("monte_carlo")
        if not isinstance(sample, dict):
            return False
        if not override:
            return "mismatch_scale" not in sample
        sample_scale = sample.get("mismatch_scale")
        return type(sample_scale) in (int, float) and sample_scale == effective

    return {
        **{k: settings.get(k) for k in ("n", "seed", "vary")},
        **override,
        "expected_mismatch_scale": deck_scale,
        "effective_mismatch_scale": effective,
        "unconfirmed_draw_scales": sum(not draw_confirms_scale(draw) for draw in draws),
    }


def physical_point(record: dict) -> tuple | None:
    supplies = record.get("supply_v")
    process, temp = record.get("process"), record.get("temperature_c")
    if (not isinstance(supplies, dict) or supplies.keys() != {SUPPLY_SOURCE}
            or type(supplies[SUPPLY_SOURCE]) not in (int, float)
            or not isinstance(process, str) or type(temp) not in (int, float)):
        return None
    return process, supplies[SUPPLY_SOURCE], temp


def summarize_draw_seeds(draws: list[dict], expected_n: int) -> dict:
    """Digest the klt seed records in PVT point and sample index order."""
    seeds_by_draw = {}
    invalid = 0
    for draw in draws:
        record = draw.get("monte_carlo")
        corner_id = draw.get("corner_id")
        if not isinstance(record, dict) or not isinstance(corner_id, str):
            invalid += 1
            continue
        point, separator, suffix = corner_id.rpartition("/mc")
        index = record.get("sample_index")
        seeds = tuple(record.get(field) for field in ("seed", "process_seed", "mismatch_seed"))
        if (not separator or point not in EXPECTED_POINTS or physical_point(draw) != EXPECTED_GRID[point]
                or type(index) is not int
                or not 0 <= index < expected_n or suffix != str(index)
                or any(type(seed) is not int for seed in seeds) or (point, index) in seeds_by_draw):
            invalid += 1
            continue
        seeds_by_draw[point, index] = seeds
    # The allowed keys are exactly EXPECTED_POINTS × range(expected_n).
    expected_draws = len(EXPECTED_POINTS) * expected_n
    return {
        "complete": invalid == 0 and len(seeds_by_draw) == expected_draws,
        "recorded_draws": len(seeds_by_draw),
        "expected_draws": expected_draws,
        "invalid_or_duplicate_draws": invalid,
        "sha256": seed_digest(seeds_by_draw),
    }


def read_job_evidence(path: Path) -> tuple[dict, str | None]:
    """Read a collected input or output and hash the bytes we actually checked."""
    try:
        raw = path.read_bytes()
        doc = json.loads(raw)
    except (OSError, ValueError):
        return {}, None
    if not isinstance(doc, dict):
        return {}, None
    return doc, hashlib.sha256(raw).hexdigest()


def process_sections_match(request: dict, worker_draws: list[dict]) -> bool:
    """Check the request that ran, including klt's expanded shard format."""
    if "_explicit_points" not in request:
        axes = request.get("corners")
        process = axes.get("process") if isinstance(axes, dict) else None
        if not isinstance(process, list) or len(process) != len(EXPECTED_SECTIONS):
            return False
        return all({"name": name, "sections": sections} in process
                   for name, sections in EXPECTED_SECTIONS.items())

    # On a shard, klt sends resolved points in place of the process axes.
    # Match their coordinates and sample indices to the worker's results.
    points = request["_explicit_points"]
    if not isinstance(points, list) or not points:
        return False
    requested = Counter()
    for point in points:
        if not isinstance(point, dict):
            return False
        coords = physical_point(point)
        index = point.get("sample_index")
        if (coords is None or type(index) is not int or coords[0] not in EXPECTED_SECTIONS
                or point.get("process_sections") != EXPECTED_SECTIONS[coords[0]]
                or point.get("process_section_libs") is not None):
            return False
        requested[coords, index] += 1
    reported = Counter()
    for draw in worker_draws:
        mc = draw.get("monte_carlo")
        if not isinstance(mc, dict) or type(mc.get("sample_index")) is not int:
            return False
        reported[physical_point(draw), mc["sample_index"]] += 1
    return requested == reported


def analysis_matches(request: dict) -> bool:
    """Check the effective analysis, supply and temperature of a worker request."""
    options = request.get("options", {})
    if (request.get("analysis") != EXPECTED_ANALYSIS or not request.keys() <= REQUEST_KEYS
            or not isinstance(options, dict) or not options.keys() <= OPTION_KEYS):
        return False
    if "_explicit_points" in request:
        points = request["_explicit_points"]
        return isinstance(points, list) and bool(points) and all(
            isinstance(point, dict) and point.keys() <= POINT_KEYS
            and point.get("variant") is None and point.get("mc_injected") is None
            and not point.get("supply_waveforms")
            and (coords := physical_point(point)) is not None
            and coords[1] in EXPECTED_SUPPLIES and coords[2] in EXPECTED_TEMPERATURES
            for point in points
        )
    axes = request.get("corners")
    if not isinstance(axes, dict) or axes.keys() != {"process", "supply_v", "temperature_c"}:
        return False
    try:
        return (axes["supply_v"].keys() == {SUPPLY_SOURCE}
                and sorted(axes["supply_v"][SUPPLY_SOURCE]) == EXPECTED_SUPPLIES
                and sorted(axes["temperature_c"]) == EXPECTED_TEMPERATURES)
    except (AttributeError, TypeError):
        return False


def worker_model_inputs(job: dict) -> dict | None:
    """``{name: sha256}`` the worker hashed among the model files staged to it."""
    environment = job.get("worker_environment")
    if not isinstance(environment, dict):
        return None
    pdk, inputs = environment.get("pdk"), environment.get("model_inputs")
    if not isinstance(pdk, dict) or pdk.get("models_staged") is not True or not isinstance(inputs, list):
        return None
    if any(not isinstance(e, dict) or not isinstance(e.get("name"), str) for e in inputs):
        return None
    digests = {e["name"]: e.get("sha256") for e in inputs}
    return digests if len(digests) == len(inputs) else None


def summarize_fleet(variant_dir: Path, fleet: list, draws: list[dict]) -> tuple[list[dict], bool]:
    """Account for the collected draws using the artifacts from each fleet job."""
    collected = {cid: draw for draw in draws if isinstance(cid := draw.get("corner_id"), str)}
    covered = Counter()
    jobs = []
    for job in fleet:
        if not isinstance(job, dict) or not job:
            continue
        record = {k: job.get(k) for k in ("provider", "job_id", "state", "instance_type", "elapsed_seconds")}
        jobs.append(record)
        job_id = record["job_id"]
        if record["provider"] != "aws-batch-fleet" or not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
            continue
        path = variant_dir / "fleet" / job_id
        request, request_sha = read_job_evidence(path / "request.json")
        worker, report_sha = read_job_evidence(path / "report.json")
        environment = worker.get("environment")
        if not isinstance(environment, dict):
            environment = {}
        worker_draws = worker.get("corners")
        measurements = request.get("measurements")
        record.update(request_sha256=request_sha, report_sha256=report_sha,
                      netlist_sha256=environment.get("netlist_sha256"),
                      models_lib_sha256=environment.get("models_lib_sha256"),
                      model_inputs_sha256=worker_model_inputs(job),
                      analysis_matches=analysis_matches(request),
                      measurement_definitions_match=(
                          isinstance(measurements, list) and len(measurements) == len(EXPECTED_MEASUREMENTS)
                          and all(m in measurements for m in EXPECTED_MEASUREMENTS)
                      ),
                      worker_draws=0, matching_draws=0, process_sections_match=False)
        if not isinstance(worker_draws, list) or any(not isinstance(draw, dict) for draw in worker_draws):
            continue
        record["worker_draws"] = len(worker_draws)
        record["process_sections_match"] = process_sections_match(request, worker_draws)
        for draw in worker_draws:
            corner_id = draw.get("corner_id")
            merged = collected.get(corner_id) if isinstance(corner_id, str) else None
            if merged is not None and all(draw.get(field) == merged.get(field) for field in DRAW_FIELDS):
                record["matching_draws"] += 1
                covered[corner_id] += 1

    all_covered = (bool(draws) and len(collected) == len(draws) and covered == Counter(collected.keys())
                   and all(job.get("worker_draws", 0) == job.get("matching_draws", 0) > 0 for job in jobs))
    return jobs, all_covered


def sample_statistics(samples: list, row: str) -> dict:
    values = []
    inconclusive = 0
    for corner_status, measurements in samples:
        result = measurements.get(row, {})
        measurement_status = result.get("status")
        value = result.get("value")
        if corner_status == "inconclusive" or measurement_status == "inconclusive":
            inconclusive += 1
        elif measurement_status in ("pass", "fail") and type(value) in (int, float) and math.isfinite(value):
            values.append(value)
    n = len(values)
    return {
        "n": n, "errored": len(samples) - n - inconclusive, "inconclusive": inconclusive,
        "mean": statistics.fmean(values) if n else None,
        "stddev": statistics.stdev(values) if n >= 2 else None,
        "min": min(values, default=None), "max": max(values, default=None),
    }


def summarize_statistics(draws: list[dict], rows: dict) -> tuple[dict, dict]:
    """Summarize the same draws that the fleet gate matches to worker reports."""
    groups = {}
    for draw in draws:
        corner_id = draw.get("corner_id")
        if not isinstance(corner_id, str):
            continue
        point = corner_id.rpartition("/mc")[0] or corner_id
        measurements = {m["name"]: m for m in draw.get("measurements", [])}
        groups.setdefault(point, []).append((draw.get("status"), measurements))
    samples = [sample for group in groups.values() for sample in group]
    points = {point: {row: sample_statistics(group, row) for row in rows} for point, group in groups.items()}
    pooled = {row: sample_statistics(samples, row) for row in rows}
    return points, pooled


def load_variant(workdir: Path, variant: str, expected_n: int = CAMPAIGN_N) -> dict:
    d = workdir / variant
    report_path, prov_path = d / "report.json", d / "deck-provenance.json"
    raw = report_path.read_bytes() if report_path.is_file() else b""
    if not raw.strip():
        return {}  # absent, or a `klt sim` client still running with stdout redirected here
    report = json.loads(raw)
    provenance = json.loads(prov_path.read_text()) if prov_path.is_file() else None
    if provenance is not None and not isinstance(provenance, dict):
        raise ValueError(f"{prov_path.name} is not a JSON object")
    # During --attach klt hashes the client's present deck. Only the worker
    # report shows which deck the corresponding job actually read.
    environment = report.get("environment") or {}
    deck = d / "body.spice"
    draws = report["corners"]
    limits = {m["name"]: m["limits"] for m in report["measurements"]}
    points, pooled = summarize_statistics(draws, limits)
    counts = Counter(draw.get("status") for draw in draws)
    runtimes = [c["runtime_s"] for c in draws if c.get("runtime_s") is not None]
    # klt reports a single job in remote or a list in remote.fleet.
    remote = environment.get("remote")
    if not isinstance(remote, dict):
        remote = {}
    fleet = remote.get("fleet", [remote] if remote.get("job_id") else [])
    if not isinstance(fleet, list):
        fleet = []
    jobs, worker_draws_cover_report = summarize_fleet(d, fleet, draws)
    # klt omits the resume block on a fresh run. A present block must
    # report its reused count, even for a resume that dispatched every draw.
    resume = environment.get("resume", {"resumed_corners": 0})
    return {
        "deck_provenance": provenance,
        "client_deck_sha256": environment.get("netlist_sha256"),
        "local_deck_sha256": hashlib.sha256(deck.read_bytes()).hexdigest() if deck.is_file() else None,
        "report_sha256": hashlib.sha256(raw).hexdigest(),
        "status": report["status"],
        "units": {"corner_count": len(draws), "passed": counts["pass"], "failed": counts["fail"],
                  "errored": counts["error"], "inconclusive": counts["inconclusive"]},
        "monte_carlo": summarize_monte_carlo(variant, environment.get("monte_carlo") or {}, draws),
        "draw_seeds": summarize_draw_seeds(draws, expected_n),
        "klt_version": (report.get("provenance") or {}).get("klt_version"),
        "engine_version": environment.get("engine_version"),
        "engine_host": environment.get("engine_host"),
        "backend": (environment.get("backend") or {}).get("resolved"),
        "reported_shards": len(fleet),
        "resumed_corners": resume.get("resumed_corners") if isinstance(resume, dict) else None,
        "jobs": jobs,
        "staged_model_inputs": environment.get("staged_model_inputs"),
        "worker_draws_cover_report": worker_draws_cover_report,
        "unit_runtime_s": {"min": min(runtimes), "max": max(runtimes)} if runtimes else None,
        "limits": limits,
        "pooled": pooled,
        "points": points,
    }


def gate_complete(variant: dict, expected_n: int, *, injected: bool = False) -> dict:
    points, names, units = variant["points"], list(variant["pooled"]), variant["units"]
    missing = sorted(EXPECTED_POINTS - points.keys())
    unexpected = sorted(points.keys() - EXPECTED_POINTS)
    ns = {c["n"] for stats in points.values() for c in stats.values()}
    required_rows = set(EXPECTED_ROWS)
    rows_ok = set(names) == required_rows
    bad_points = sorted(
        p for p, stats in points.items()
        if stats.keys() != required_rows or any(c["errored"] or c["inconclusive"] for c in stats.values())
    )
    limits_ok = variant["limits"] == EXPECTED_LIMITS
    measured = units["passed"] + units["failed"]
    status_ok = variant["status"] == ("fail" if units["failed"] else "pass")
    monte_carlo = variant["monte_carlo"]
    vary_ok = monte_carlo["vary"] == mc_requests.VARY
    strength_ok = (
        monte_carlo["effective_mismatch_scale"] == monte_carlo["expected_mismatch_scale"]
        and monte_carlo["unconfirmed_draw_scales"] == 0
    )
    ok = (
        not missing and not unexpected and rows_ok and not bad_points
        and ns == {expected_n} and monte_carlo["n"] == expected_n and vary_ok and strength_ok
        and units["errored"] == 0 and units["inconclusive"] == 0
        and measured == units["corner_count"] == len(EXPECTED_POINTS) * expected_n
        and (injected or units["failed"] == 0) and status_ok and limits_ok
    )
    return {
        "ok": ok,
        "points_present": len(points),
        "missing_points": missing,
        "unexpected_points": unexpected,
        "n_per_point": sorted(ns),
        "expected_n": expected_n,
        "measurements_present": names,
        "all_ratified_measurements_present": rows_ok,
        "variation_mode_matches": vary_ok,
        "mismatch_strength_matches": strength_ok,
        "units": units,
        "limits_match_ratified_spec": limits_ok,
        "points_incomplete_or_errored": bad_points,
        "status": variant["status"],
    }


def gate_fleet_provenance(variant: dict) -> dict:
    batch_job_ids = [
        job["job_id"] for job in variant["jobs"]
        if job["provider"] == "aws-batch-fleet"
        and isinstance(job["job_id"], str) and JOB_ID.fullmatch(job["job_id"])
    ]
    host, backend, reported = variant["engine_host"], variant["backend"], variant["reported_shards"]
    resumed = variant["resumed_corners"]
    return {
        "ok": (
            host == "worker" and backend == "batch" and len(set(batch_job_ids)) == reported > 0
            and type(resumed) is int and resumed == 0 and variant["worker_draws_cover_report"]
        ),
        "engine_host": host,
        "backend": backend,
        "reported_shards": reported,
        "resumed_corners": resumed,
        "batch_job_ids": batch_job_ids,
        "worker_draws_cover_report": variant["worker_draws_cover_report"],
    }


def gate_deck_provenance(name: str, variant: dict, inputs: dict) -> dict:
    selected = REPO / SELECTED_DUT
    selected_sha = hashlib.sha256(selected.read_bytes()).hexdigest() if selected.is_file() else None
    provenance = variant["deck_provenance"] or {}
    expected = inputs.get("deck_sha256", {}).get(name)
    client = variant["client_deck_sha256"]
    local = variant["local_deck_sha256"]
    jobs = {job["job_id"]: job.get("netlist_sha256") for job in variant["jobs"]
            if isinstance(job["job_id"], str)}
    return {
        "ok": (
            provenance.get("variant") == name and provenance.get("dut_provenance_class") == "extracted"
            and selected_sha is not None and provenance.get("dut") == SELECTED_DUT
            and provenance.get("dut_sha256") == selected_sha
            and expected is not None and provenance.get("body_spice_sha256") == expected
            and client == expected and local in (None, expected)
            and variant["worker_draws_cover_report"] and all(digest == expected for digest in jobs.values())
        ),
        "selected_dut": SELECTED_DUT,
        "selected_dut_sha256": selected_sha,
        "expected_deck_sha256": expected,
        "recorded_deck_sha256": provenance.get("body_spice_sha256"),
        "expected_inputs_error": inputs.get("error"),
        "client_deck_sha256": client,
        "local_deck_sha256": local,
        "worker_deck_sha256_by_job": jobs,
    }


def gate_worker_request(variant: dict, match_field: str) -> dict:
    unverified = [job["job_id"] for job in variant["jobs"] if not job.get(match_field)]
    return {
        "ok": variant["worker_draws_cover_report"] and not unverified,
        "unverified_job_ids": unverified,
    }


def gate_model_library(variant: dict, inputs: dict) -> dict:
    """Tie the files each worker hashed to the model files klt stages from this PDK.

    Staging may rewrite include paths, so the shipped bytes can differ from the
    PDK file: the report's record of both must equal the dry run's, and the
    worker's digest must match the shipped one.
    """
    expected = inputs.get("staged_model_files") or {}
    reported = variant["staged_model_inputs"]
    reported = {e["name"]: {"sha256": e.get("sha256"), "source_sha256": e.get("source_sha256")}
                for e in reported if isinstance(e, dict) and isinstance(e.get("name"), str)
                } if isinstance(reported, list) else {}
    shipped = {name: entry["sha256"] for name, entry in expected.items()}
    staged_ok = bool(expected) and reported == expected
    jobs = {job["job_id"]: job for job in variant["jobs"] if isinstance(job["job_id"], str)}
    unverified = sorted(
        job_id for job_id, job in jobs.items()
        if not staged_ok or job.get("model_inputs_sha256") != shipped
        or job.get("models_lib_sha256") != shipped[MODEL_LIB_NAME]
    )
    return {
        "ok": variant["worker_draws_cover_report"] and staged_ok and not unverified,
        "expected_models_lib_sha256": expected.get(MODEL_LIB_NAME, {}).get("source_sha256"),
        "expected_model_files_sha256": {n: e["source_sha256"] for n, e in expected.items()},
        "staged_model_files_match": staged_ok,
        "expected_inputs_error": inputs.get("error"),
        "unverified_job_ids": unverified,
        "worker_models_lib_sha256_by_job": {j: job.get("models_lib_sha256") for j, job in jobs.items()},
    }


def gate_seed_schedule(variant: dict, inputs: dict) -> dict:
    """Every (point, sample index) must carry the seeds klt plans for the builder's request."""
    expected, seeds = inputs.get("seed_schedule_sha256"), variant["draw_seeds"]
    return {
        "ok": expected is not None and seeds["complete"] and seeds["sha256"] == expected,
        "expected_sha256": expected,
        "sha256": seeds["sha256"],
        "expected_inputs_error": inputs.get("error"),
    }


def gate_sigma(variant: dict, rows: tuple[str, ...], exactly_zero: bool) -> dict:
    def violations(stats: dict) -> list[str]:
        return [r for r in rows if r not in stats or stats[r]["stddev"] is None
                or (stats[r]["stddev"] != 0.0 if exactly_zero else not stats[r]["stddev"] > 0.0)]
    per_point = {p: violations(stats) for p, stats in variant["points"].items()}
    bad = {p: v for p, v in per_point.items() if v}
    sigmas = {r: [s[r]["stddev"] for s in variant["points"].values() if r in s and s[r]["stddev"] is not None] for r in rows}
    return {"ok": not bad and variant["points"].keys() == EXPECTED_POINTS, "rows": list(rows), "violations": bad,
            "max_sigma_over_points": {r: max(v) if v else None for r, v in sigmas.items()}}


def run_yield(nominal: Path, control: Path, rows: tuple[str, ...], hashes: dict) -> dict:
    """Grade the paired reports and reject a replacement during sample derivation."""
    samples = subprocess.check_output([
        "klt", "yield-samples", "--format", "json", str(nominal),
        "--negative-control", str(control), "--measurement", ",".join(rows),
    ], stderr=subprocess.PIPE)
    sources = json.loads(samples)["derivation"]
    if any(sources[role]["content_hash"] != f"sha256:{digest}" for role, digest in hashes.items()):
        raise ValueError("yield-samples source digest differs from the summarized report")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "samples.json"
        path.write_bytes(samples)
        return json.loads(subprocess.check_output(
            ["klt", "yield", "--format", "json", str(path)], stderr=subprocess.PIPE,
        ))


def gate_negative_control(workdir: Path, variants: dict, gates: dict, name: str) -> dict:
    rows = INJECTED_ROWS[name]
    for v in ("mismatch", name):
        if v not in variants or any(not gates[key][v]["ok"] for key in INPUT_GATES):
            return {"ok": False, "rows": list(rows), "error": f"{v} missing, incomplete or unverified"}
    control = variants[name]
    hashes = {"nominal": variants["mismatch"]["report_sha256"], "negative_control": control["report_sha256"]}
    try:
        report = run_yield(workdir / "mismatch" / "report.json", workdir / name / "report.json", rows, hashes)
        measurements = {m["name"]: m for m in report["measurements"]}
    except subprocess.CalledProcessError as exc:
        return {"ok": False, "rows": list(rows), "error": exc.stderr.decode(errors="replace").strip()}
    except (OSError, ValueError, KeyError) as exc:
        return {"ok": False, "rows": list(rows), "error": str(exc)}

    # Require the detector to have graded the entire pair.
    draws = control["units"]["corner_count"]
    verdicts, incomplete = {}, []
    for row in rows:
        nominal = measurements.get(row, {})
        injected = nominal.get("negative_control") or {}
        verdicts[row] = injected.get("verdict")
        if nominal.get("n") != draws or injected.get("n") != draws:
            incomplete.append(row)
    return {
        "ok": not incomplete and control["units"]["failed"] > 0 and all(v == "detected" for v in verdicts.values()),
        "incomplete_rows": incomplete,
        "verdicts": verdicts,
    }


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
            "mean_shift": p["mean"] - s["mean"] if p["mean"] is not None and s["mean"] is not None else None,
            "sigma_ratio": p["stddev"] / s["stddev"] if p["stddev"] is not None and s["stddev"] else None,
        }
    return out


def gate_schematic(variant: dict, path: Path | None) -> tuple[dict, dict | None]:
    """All nine pooled comparisons must exist; an unreadable report is recorded, not raised."""
    if path is None:
        return {"ok": False, "error": "no schematic yield report given"}, None
    try:
        raw = path.read_bytes()
        comparison = compare_schematic(variant, json.loads(raw))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}, None
    missing = sorted(set(EXPECTED_ROWS) - comparison.keys())
    incomplete = sorted(
        row for row, figures in comparison.items()
        if any(type(figures[k]) not in (int, float) or not math.isfinite(figures[k])
               for k in ("extracted_mean", "extracted_sigma", "schematic_mean", "schematic_sigma"))
    )
    return {"ok": not missing and not incomplete, "missing_rows": missing, "incomplete_rows": incomplete}, {
        "schematic_report": path.name,
        "schematic_report_sha256": hashlib.sha256(raw).hexdigest(),
        "mismatch": comparison,
        "missing_rows": missing,
    }


def build(workdir: Path, schematic_yield: Path | None, expected_n: int = CAMPAIGN_N) -> dict:
    variants, unreadable = {}, {}
    for v in VARIANTS:
        # A truncated or malformed input must end up in a failed summary, not in
        # a traceback that leaves an earlier passing summary on disk.
        try:
            if d := load_variant(workdir, v, expected_n):
                variants[v] = d
        except Exception as exc:  # noqa: BLE001
            unreadable[v] = f"{type(exc).__name__}: {exc}"
    duts = {}
    for v, d in variants.items():
        provenance = d["deck_provenance"] or {}
        identity = {k: provenance.get(k) for k in ("dut", "dut_sha256", "dut_provenance_class")}
        if all(isinstance(value, str) and value.strip() for value in identity.values()):
            duts[v] = identity
    inputs = expected_inputs(expected_n) if variants else {}
    gates = {
        "complete": {v: gate_complete(d, expected_n, injected=v in INJECTED_ROWS) for v, d in variants.items()},
        "fleet_provenance": {v: gate_fleet_provenance(d) for v, d in variants.items()},
        "deck_provenance_tied": {v: gate_deck_provenance(v, d, inputs) for v, d in variants.items()},
        "process_sections": {
            v: {**gate_worker_request(d, "process_sections_match"), "expected_sections": EXPECTED_SECTIONS}
            for v, d in variants.items()
        },
        "measurement_definitions": {
            v: gate_worker_request(d, "measurement_definitions_match") for v, d in variants.items()
        },
        "analysis": {
            v: {**gate_worker_request(d, "analysis_matches"), "expected": EXPECTED_ANALYSIS}
            for v, d in variants.items()
        },
        "model_library": {v: gate_model_library(d, inputs) for v, d in variants.items()},
        "seed_schedule": {v: gate_seed_schedule(d, inputs) for v, d in variants.items()},
    }
    gates["negative_control"] = {
        v: gate_negative_control(workdir, variants, gates, v) for v in INJECTED_ROWS if v in variants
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
    draw_seed_digests = {v: d["draw_seeds"]["sha256"] for v, d in variants.items()}
    gates["same_draw_seeds_all_variants"] = {
        "ok": len(set(draw_seed_digests.values())) == 1
        and all(d["draw_seeds"]["complete"] for d in variants.values()),
        "sha256_by_variant": draw_seed_digests,
    }
    gates["reports_readable"] = {"ok": not unreadable, "unreadable": unreadable}
    comparison = None
    if "mismatch" in variants:
        gates["schematic_comparison"], comparison = gate_schematic(variants["mismatch"], schematic_yield)
    else:
        gates["schematic_comparison"] = {"ok": False, "error": "no readable mismatch variant"}
    out = {
        "schema_version": 2,
        "dut_by_variant": duts,
        "expected_n": expected_n,
        "variants": variants,
        "gates": gates,
    }
    if comparison is not None:
        out["pooled_vs_schematic"] = comparison
    evaluated = [g for k in PER_VARIANT_GATES for g in gates[k].values()] + [
        g for k, g in gates.items() if k not in PER_VARIANT_GATES
    ]
    out["all_gates_pass"] = expected_n == CAMPAIGN_N and set(variants) == set(VARIANTS) and all(
        g["ok"] for g in evaluated
    )
    return out


def write_atomically(path: Path, text: str) -> None:
    """Replace ``path`` in one step so a partial summary is never left behind."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("workdir", type=Path)
    ap.add_argument("--schematic-yield", type=Path, default=HERE / "results" / "20261105-n100" / "yield.json",
                    help="committed `klt yield` report to compare pooled figures with")
    ap.add_argument("--expected-n", type=int, default=CAMPAIGN_N,
                    help="samples per point for individual gates (only N=100 can pass the campaign)")
    ap.add_argument("-o", "--output", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)
    doc = build(args.workdir, args.schematic_yield, args.expected_n)
    text = json.dumps(doc, indent=2) + "\n"
    if args.output:
        write_atomically(args.output, text)
    else:
        sys.stdout.write(text)
    return 0 if doc["all_gates_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
