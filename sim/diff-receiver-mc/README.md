# diff-receiver-mc — Monte Carlo for the differential receiver (T1 item 6, analog)

Classification and rationale: `spec/decisions/0011-analog-statistical-rows.md`.
The §4 differential input sensitivity is decided by MOS-pair mismatch, so the
45-corner matrix in `sim/diff-receiver-sensitivity/` cannot validate it alone.

`build_requests.py` writes four `klt sim` requests (one self-contained
`body.spice` each, DUT and testbench taken unmodified from
`sim/diff-receiver-sensitivity/`):

| variant | deck switch | purpose |
|---|---|---|
| `mismatch` | `sw_stat_mismatch = 1` | measurement: N samples at each of the 45 PVT points (5 MOS process corners × 3 temperatures × 3 supplies), `vary: "mismatch"`, recorded seed |
| `control` | `sw_stat_mismatch = 0` | deterministic control: same seeds, deck mismatch off; every sigma must be exactly 0 |
| `degraded` | `sw_stat_mismatch = 1`, +0.125 V in series with D+ and -0.125 V in series with D- of every receiver (+0.25 V differential, common mode unchanged) | seeded known-bad variant for `klt yield-samples --negative-control`: pushes the threshold and `lo_*` rows out of limits |
| `degraded_neg` | `sw_stat_mismatch = 1`, -0.125 V in series with D+ and +0.125 V in series with D- (-0.25 V differential) | the same for the three `hi_*` rows, which the +offset variant leaves in limits |

### Why the injected offset is split across both input legs (#600)

Until #600 the offset was a single +0.25 V source in series with D+ (and
-0.25 V for `degraded_neg`). That also lifts the common mode by 0.125 V, and
at the 2.5 V common-mode point next to the 2.97 V rail the receiver's
input-referred threshold follows the absolute input voltage closely: at
`fs/2.970V/125C` the switching point moved to where D- sits at 2.75 V, and
`vth_cm250_mv` shifted by -0.45 V for a 0.25 V source (-0.522 V against an
un-injected -0.073 V), past the bench's +/-0.5 V sweep. On the extracted
N=100 campaign the `WHEN ... CROSS=1` measurement then found no crossing on
97 of 4500 draws (96 of 100 at that point, 1 at `fs/2.970V/27C`) and errored,
so the schema-2 `complete` and `negative_control` gates could not pass. The
same happened on the schematic deck on 2026-11-05 (91 errored), which the
limit-scale grader of the day accepted as a caveat.

With +V/2 in the D+ leg and -V/2 in the D- leg, D+ - D- gains V and (D+ + D-)/2
stays at the value `vcm<k>` sets. The receiver then switches at the same
input voltages as it does un-injected, so the threshold moves by exactly the
injected differential. Local single-point probes at `fs/2.970V/125C` (extracted
netlist, nominal devices):

| injection | `vth_cm080` | `vth_cm165` | `vth_cm250` |
|---|---|---|---|
| none | -0.022 | -0.030 | -0.073 |
| +0.25 V in the D+ leg | -0.265 | -0.287 | **-0.522** (no crossing in +/-0.5 V) |
| +0.125 V / -0.125 V | -0.273 | -0.277 | -0.338 |

The split form was additive at every probed point (`ff`, `fs`, `ss` at
2.970 V / 125 C, `fs` at 2.970 V / 27 C), with `lo_*` at -0.2 V reading 1.0
(out of limits) on all of them, and `degraded_neg` keeps its `hi_*` failure
(`hi_*` at +0.2 V reads 0.0 wherever the un-injected threshold is above
-0.05 V, as before). Lowering the shared constant to 0.20 V was rejected:
at `tt/2.970V/-40C`, whose -0.016 V threshold is the closest to the limit,
`degraded_neg` then switches at +0.18 V and `hi_*` at +0.2 V reads 1.0, in
limits, so the three `hi_*` rows would no longer be detected. The limits in
`tb.json`, the bench's sweep and the grader's zero-error rule are unchanged.

Limits on each measurement are copied from the ratified-spec `checks` in
`sim/diff-receiver-sensitivity/testbench/tb.json`; nothing is widened. `klt sim`
reports the raw `.meas` value and does not apply `scale`, so the limits are
divided by `scale` (the threshold rows are `.meas` volts against +/-0.2 V). That
mapping is `klt_backend.measurement()`, the same one the 45-corner path uses --
one implementation, covered by `sim/tests/test_klt_backend.py`, so it cannot drift
here the way it did for the first 2026-11-05 campaign below.

## Netlist under test

By default the DUT is the schematic netlist the bench names. `--dut` selects
another one, for example the post-layout extraction:

```bash
python3 sim/diff-receiver-mc/build_requests.py "$WORK" --n 100 \
  --dut layout/analog/extracted/differential_receiver_parasitic_reordered.spice
```

Each variant directory gets `deck-provenance.json` (DUT path and sha256 and the
generated `body.spice` sha256). The DUT must be the selected extraction,
`layout/analog/extracted/differential_receiver_parasitic_reordered.spice`, at
its current content. A run on an earlier version of that file does not count.
With klt 0.9.2 the client report's
`environment.netlist_sha256` describes the client's deck. In an attach it
hashes the file present at collection time. To prove what ran, the summary
checks the deck digest from each job's own worker report against the deck it
rebuilds from the testbench, the selected extraction and the variant settings.
The sidecar must agree, but it is not the source of the expected value.

The summarizer also runs `klt sim --backend batch --dry-run` on the builder's
request, which submits nothing, for the planned seed schedule and the staged
model files. Grade with the PDK installed and the same `klt` on `PATH` that
submitted the campaign (the grader's worker-request shape was written against
0.9.2 and also accepts 0.10.0's shard requests; the fleet runner image has run
0.10.0 since before 2026-12-28 and refuses a 0.9.2 client). If either
derivation fails, the gates that need it stay open and record the error.

The current schema-2 grader,
`summarize.py WORKDIR --expected-n 100 -o summary.json`, derives a
per-point document from the four `report.json` files: for each variant, the
provenance and report sha256, then n / mean / sample sigma / min / max from the
draws for each PVT point and measurement. It also shows pooled statistics
beside the schematic `results/20261105-n100/yield.json` and records the issue
#579 gates. A successful campaign needs all nine pooled comparisons; an
unreadable or partial `--schematic-yield` report is recorded under
`schematic_comparison` and the measured variants are still summarized.

Each variant must cover the exact 45-point request grid at the expected N
with all nine measurements and limits from `tb.json`. Each uploaded request
must use the builder's SPICE measurement definitions and process sections,
including the expanded points sent to shards. It must also run the testbench's
analysis on its supply and temperature axes, with no per-point override.
The requests set `options.stage_model_inputs`, so each job is sent the model
files and hashes what it read. Those digests must match the files klt stages
from this PDK: `sm141064.ngspice` and the files it loads, under the names klt
gives them (source names that alias one file ship once). A runner that does
not report them leaves the gate open. A report or sidecar that
cannot be parsed is listed under `reports_readable`, the other variants are
still summarized, and the output file is replaced atomically. The worker reports must
account for every collected draw exactly once, including its seeds, status
and measurements. The summary records each job's request, report and model
library digests for audit.

In klt 0.9.2 the job IDs cover the draws dispatched in that invocation.
On a resume, `environment.resume.resumed_corners` counts draws
copied from a checkpoint whose report entries carry no originating job ID.
A positive count fails the fleet gate. A resume that reports zero reused
draws can pass with complete job evidence, including on attach. Per-point
statistics are available even when some job artifacts are missing.

All four variants must use the request builder's `mismatch` variation mode and
share the extracted DUT, N and base seed. The summarizer also compares the
ngspice, process and mismatch seeds for every PVT point and sample index.
It records a digest of the ordered seed records for each variant, which must
also equal the digest of klt's planned schedule for the builder's request.
`sw_stat_mismatch` must be 0 for `control` and 1 for the other three variants.
The summary records the effective strength from the generated deck setting or
the report's explicit `monte_carlo.mismatch_scale` override. An override must
name the gf180 switch, match the variant's strength and agree with every draw.
`control` must have zero sigma on every row at every point. `mismatch` must
have positive sigma on each `vth_*` row at every point.

Both nominal runs must pass their limits. Measured limit failures count as
completed draws for the injected controls. Errors and inconclusive units fail
completeness for every variant. The summarizer runs `klt yield-samples` with
`mismatch` as nominal, checks the two source digests against the summary, then
records `klt yield`'s detection verdicts. It requires `detected` on all six
`vth_*` and `lo_*` rows for `degraded` and all three `hi_*` rows for
`degraded_neg`. Only a complete N=100 campaign with every gate passing exits
0. A smaller `--expected-n` evaluates pilot coverage and still exits 1.

### Grader version of the December results

The committed `summary.json` files in
`results/20261226-extracted-pilot/` and
`results/20261226-extracted-n100-partial/` are historical schema-1 outputs.
Their seven recorded gates and partial statistics come from the earlier
grader. Both record `all_gates_pass: false`. The raw client and worker reports
and worker requests are absent from the committed evidence, and these
summaries have no schema-2 regrade.
The following schema-2 gates have no verdict in either historical summary:

- `fleet_provenance`, `process_sections`, `measurement_definitions`, `analysis`
- `model_library`, `seed_schedule`, `same_draw_seeds_all_variants`
- `reports_readable`, `negative_control`, `schematic_comparison`

The schema-1 `deck_provenance_tied` gate checked the client netlist digest
against the sidecar. Schema 2 additionally binds the executed worker deck
to the repository-derived expected deck. The schema-1 completeness and
sigma gates used report rollups and a point count. Schema 2 requires the
exact grid and individual draws. Read the recorded results in that
historical scope. Reports from jobs run without model staging still yield
per-point diagnostics and leave the model gate open.

Both December 28 campaigns used the klt 0.9.2 delivery of the receiver
(DUT SHA-256 `d308795d1b3ed5eac3152b9ca8783ff4247f7f016a4d31777ba6cbb16a1fd74d`)
and recorded verdicts for all seventeen schema-2 gate families. In the first campaign
(`results/20261228-extracted-n100/`), 97 single-leg `degraded` draws errored
at the sweep edge. Its `complete` and `negative_control` gates failed for
that variant. The repeat with split offsets
(`results/20261228-extracted-n100-controls/`) recorded 4,500 measured
limit failures and zero errors for `degraded`. All seventeen gates passed.

## Run (fleet only)

The fleet runner checks the submitting client's klt major.minor version.
The split-offset campaign used klt 0.10.0 for both submission and grading.
To reproduce that historical run, use that version of `klt` on `PATH` and
the builder and DUT from `aac0b39c`. Running the commands below in the
current tree instead measures the klt 0.10.10 delivery.

```bash
set -e
python3 sim/diff-receiver-mc/build_requests.py "$WORK" --n 100 --timeout-s 75 \
  --dut layout/analog/extracted/differential_receiver_parasitic_reordered.spice
klt sim --dry-run --backend batch "$WORK/mismatch/request.json"
for variant in mismatch control degraded degraded_neg; do
  dir="$WORK/$variant"
  klt sim --backend batch --format json --max-units-per-job 900 \
    --max-concurrent-jobs 5 --wait-for-capacity 1500 \
    -o "$dir/out" "$dir/request.json" > "$dir/report.json" || {
      rc=$?
      # Injected controls should exit 3 (measured limit failure). Collect
      # exit 4 (errored unit) for diagnosis too. It fails the completeness gate.
      if [[ $rc != [34] || $variant != degraded* ]]; then exit "$rc"; fi
    }
done
```

Set `FLEET_JOBS_URI` to the S3 URI of the jobs prefix used by this run
(the batch job URI with the final job ID removed): `s3://<BATCH_JOB_BUCKET>/<BATCH_JOBS_PREFIX>`
from the fleet config beside `$KLT_BATCH_PROVISION_SCRIPT`. Use the same AWS
profile and region as the batch invocation (`BATCH_SUBMIT_PROFILE` and
`BATCH_REGION` from that file). The bucket name embeds the fleet's account
id, so it is not written here. Collect both files from each job listed in the client
report and keep them in the work directory with the raw reports.

```bash
for variant in mismatch control degraded degraded_neg; do
  dir="$WORK/$variant"
  [[ -s "$dir/report.json" ]] || continue
  jq -r '
    .environment.remote // {} | .fleet // [.] | .[] |
    select(.provider == "aws-batch-fleet") | .job_id | strings |
    select(test("^[A-Za-z0-9_-][A-Za-z0-9._-]*$"))
  ' "$dir/report.json" | while IFS= read -r job; do
    dest="$dir/fleet/$job"
    mkdir -p "$dest"
    for artifact in inputs/request.json outputs/report.json; do
      name="${artifact##*/}"
      if aws s3 cp "${FLEET_JOBS_URI%/}/$job/$artifact" "$dest/$name.tmp" --only-show-errors; then
        mv "$dest/$name.tmp" "$dest/$name"
      fi
    done
  done
done
uv run --no-project --with "klayout-tools[yield]==0.10.0" \
  python sim/diff-receiver-mc/summarize.py "$WORK" --expected-n 100 -o "$WORK/summary.json"
```

The final command supplies the native yield extension in a throwaway
environment. After a fleet run stops early, the same block collects the
available artifacts and writes a summary of the measured points and open gates.

## Differential receiver evidence for `6.analog`

The [2026-11-05 schematic regrade](results/20261105-n100-regrade/) (#189)
previously contributed to the `6.analog` verdict. The 0.10.10 delivery
withdraws the schematic citations and grades the item `unmet` / `no_evidence`.
That run corrected the threshold limits to match the measured units (volts)
and used known-bad controls.
DR-0011 classifies the pull-up and single-ended rows separately (#212).

**Post-layout mismatch coverage is pending for the klt 0.10.10 delivery.**
The current `differential_receiver_parasitic_reordered.spice` has SHA-256
`7e3e3bc5eff6a7097e58a83421284997183f93eb3c56928f99f5129964da6536`.
Its [differential sensitivity record](../diff-receiver-sensitivity/records/20261229-180628-39ca034.md)
covers the 45 deterministic PVT corners.

The two December 28 Monte Carlo campaigns measured the earlier extraction
(`d308795d…1fd74d`). On that DUT the [split-offset repeat](results/20261228-extracted-n100-controls/summary.json)
recorded 4,500 passing draws each for mismatch and deterministic control
(100 per PVT point), compared all nine measurements with the schematic,
and detected the injected offset on all six `vth_*`/`lo_*` rows and all
three `hi_*` rows.

Attempts, newest first (append-only; N=100, 4500 units per variant unless noted):

| date | submission | outcome |
|---|---|---|
| 2026-12-28 (extracted, four variants) | **Extracted netlist** (sha256 `d308795d...1fd74d`), `build_requests.py --n 100 --timeout-s 75 --dut …` with the split +/-0.125 V control offset of #600. Client klt 0.10.0 (`uvx --from "klayout-tools[yield]==0.10.0"`): the fleet runner image runs 0.10.0 and its job harness refuses a 0.9.2 client (`batch_runner_version_mismatch`, exit 87; one `m6i.4xlarge` launch spent before the client was switched). `klt sim --backend batch --max-units-per-job 900 --max-concurrent-jobs 5 --wait-for-capacity 1500`, one variant at a time in the order `degraded`, `mismatch`, `degraded_neg`, `control`, no `--resume`, no `lost_shard`, every shard admitted within 2 min of submission. Jobs, 29 to 51 s each for 900 units: `degraded` `klt-sim-dcbda8f6f224`, `-efc5a0afe0cd`, `-01b58bb9952c`, `-366581687fff`, `-d830f56b84d5` (all `m6i.4xlarge`); `mismatch` `klt-sim-d3eac789710f`, `-6b678f276d29`, `-3a7a1003143d`, `-dbfddca26ca1`, `-eb98cee18bed` (all `m6i.4xlarge`); `degraded_neg` `klt-sim-59996166d82a`, `-41e7914d948c`, `-833dd3e10f27`, `-430390fbb962` (`m6i.4xlarge`), `-17a58d22b556` (`c7i.4xlarge`); `control` `klt-sim-635db6edc243`, `-d9f48b559a0d`, `-f0636d112d71`, `-223a7bbf3052`, `-143071dd207a` (all `c7i.4xlarge`). Graded with klt 0.10.0 on `PATH` (same version as the submission, so the planned seed schedule is the one run). Report sha256 `377456fc…` for `mismatch`, `b56ae97c…` for `control`, `868301aa…` for `degraded`, `54197067…` for `degraded_neg`. Committed in `results/20261228-extracted-n100-controls/` (`deck-provenance.json` per variant, `summary.json`, `yield-degraded-pos.json`, `yield-degraded-neg.json`; raw reports not committed). | **Campaign complete, every schema-2 gate `ok`, `all_gates_pass: true`, summarizer exit 0.** `mismatch` 4500 / 4500 pass at all 45 points, `vth_*` sample sigma 0.0045 to 0.0076 V above 0 at 45 / 45; pooled against the schematic n = 4500 the means agree within 0.2 mV on all nine rows (`vth_cm080_mv` −0.0224 / 0.0065 vs −0.0224 / 0.0066, `vth_cm165_mv` −0.0251 / 0.0068 vs −0.0251 / 0.0068, `vth_cm250_mv` −0.0305 / 0.0118 vs −0.0303 / 0.0113), and the 18 points of the partial run reproduce its committed means and sigmas exactly. `control` 4500 / 4500 pass, sigma exactly 0.0 on all 9 measurements at all 45 points. `degraded` **4500 fail / 0 errored / 0 inconclusive** (4403 / 97 with the single-leg offset): every `vth_*` and `lo_*` draw out of limits, the closest `vth_*` draw −0.2494 V, `lo_*` 1.0; `vth_cm250_mv` at `fs/2.970V/125C` −0.3522 to −0.3129 V (mean −0.3352, sigma 0.0076), inside the ±0.5 V sweep where the single-leg offset left it at −0.456 V or beyond. `degraded_neg` 4500 fail / 0 errored: `hi_cm080` 4500 and `hi_cm165` 4499 draws out of limits, `hi_cm250` 4353 (the rest at `fs/2.970V/125C` (99), `fs/2.970V/27C` (47) and `fs/3.630V/125C` (1), where the un-injected threshold is below −0.05 V, as with the single-leg offset). `klt yield`: `detected` on all six `vth_*` / `lo_*` rows for `degraded` and all three `hi_*` rows for `degraded_neg`, `sample_size.verdict` `sufficient`, n = 4500 per row. `complete`, `fleet_provenance`, `deck_provenance_tied`, `process_sections`, `measurement_definitions`, `analysis`, `model_library`, `seed_schedule` and `negative_control` ok for every variant; `control_sigma_zero`, `mismatch_vth_sigma_positive`, `same_dut` / `same_n` / `same_seed` / `same_draw_seeds_all_variants`, `reports_readable` and `schematic_comparison` ok. Unit timing: ngspice `runtime_s` 0.165 to 0.368 s. |
| 2026-12-28 (extracted, N = 100, schema 2) | **Extracted netlist**, `--dut layout/analog/extracted/differential_receiver_parasitic_reordered.spice` (sha256 `d308795d...1fd74d`), `build_requests.py --n 100 --timeout-s 75`, all four variants one at a time (`mismatch`, `control`, `degraded`, `degraded_neg`), each `klt sim --backend batch --format json --max-units-per-job 900 --max-concurrent-jobs 5 --wait-for-capacity 1500`, no `--resume`. Client klt `0.10.15.dev183+ge5995b9c21b3` (the fleet runner is klt 0.10.0; a 0.9.x client is refused by the runner's major.minor gate), ngspice 47. 20 shards, all `m6i.4xlarge` on Spot, 8 workers, **29 to 67 s each for 900 units**; every launch admitted on the first attempt (`capacity_wait.waited_s` 0), the whole campaign ran 07:12 to 07:24 UTC. `mismatch` `klt-sim-88714d5f5161`, `-7aebc49c4ec8`, `-30299b526c73`, `-2aa1572b0b20`, `-e309b43804b3`; `control` `klt-sim-d5f77fcd5139`, `-73620df79604`, `-1392d970b057`, `-abf50fac0fcd`, `-cd93732b4aff`; `degraded` `klt-sim-5a6f1ea22a0d`, `-655e5e102a69`, `-2604b163e6d7`, `-8f05016a9af3`, `-ac3408b10192`; `degraded_neg` `klt-sim-8221c588c5e1`, `-faafd71a901d`, `-a77763bffbfc`, `-c5cfb896a67b`, `-97b489631599`. The staged request and worker report of each job were collected from the jobs prefix. Graded with `summarize.py WORKDIR --expected-n 100` under `uv run --no-project --with "klayout-tools[yield]==0.9.2"`: exit 1. Committed in `results/20261228-extracted-n100/` (`deck-provenance.json` per variant, schema-2 `summary.json`; raw reports not committed). Report sha256 `c5ef9a78...a1b55` `mismatch`, `9b90eb59...d59fb` `control`, `1c6d440d...9db8` `degraded`, `4efdf881...d7b5` `degraded_neg`; deck sha256 `3ba30e80...7e907` `mismatch`, `a4cb230d...` `control`, `3e584958...` `degraded`, `d38cc59c...` `degraded_neg`; seed-schedule sha256 `9b2e72ee...c2dd` in all four variants. | **Campaign complete; one gate open, not cited (#600).** 4500 / 4500 units per variant, and the 5 worker reports of each variant cover every draw exactly once with no checkpoint copy. Every worker deck digest equals the deck rebuilt from the testbench, the selected extraction and the variant settings; all 20 jobs hashed the three model files klt stages from this PDK; the seeds at all 4500 (point, sample) pairs equal klt's planned schedule in every variant; every executed request carries the builder's nine measurement cards and limits, its process-section bundle and its `dc vsw -0.5 0.5 0.001` analysis. `mismatch`: 4500 pass, 0 errored; `vth_cm080_mv`, `vth_cm165_mv`, `vth_cm250_mv` sample sigma 0.0045 to 0.0064, 0.0046 to 0.0061 and 0.0045 to 0.0076 V over the 45 points, above 0 at 45 / 45; `hi_*` sigma 0 at 121 of 135 point-rows, `lo_*` up to 2.6e-6 V, rail noise as on the schematic deck. `control`: 4500 pass, sigma exactly 0.0 on all 9 measurements at **45 / 45 points** (the four `ss` points missing from the December runs are now measured). Pooled over 4500 draws against the schematic n = 4500: `vth_cm080_mv` mean -0.0224 / sigma 0.0065 (schematic -0.0224 / 0.0066), `vth_cm165_mv` -0.0251 / 0.0068 (-0.0251 / 0.0068), `vth_cm250_mv` -0.0305 / 0.0118 (-0.0303 / 0.0113): mean shifts at most 0.23 mV, sigma ratios 0.99 to 1.04, rail rows at 1.0 / 0.0 V in both. `degraded_neg`: 4500 measured limit failures, 0 errored, `klt yield` `detected` on all three `hi_*` rows. `degraded`: 4403 measured limit failures and **97 errored** draws, all `vth_cm250_mv` `out of interval` at `fs/2.970V/125C` (96) and `fs/2.970V/27C` (1): the +0.25 V offset moves that point's crossing past the bench's -0.5 V sweep edge (91 errored on the schematic regrade too). `complete[degraded]` and `negative_control[degraded]` are therefore open and `all_gates_pass` is false; every other gate passes on every variant. Run directly as a diagnostic, `klt yield` reports `detected` on all six `vth_*` / `lo_*` rows with `vth_cm250_mv` at n = 4403; that is not a gate verdict. No limit was changed and no draw was dropped. |
| 2026-12-26 (extracted, partial) | **Extracted netlist**, same DUT and `build_requests.py --n 100 --timeout-s 75 --dut …` as the pilot below. `--max-units-per-job 900` (5 shards per variant), `--max-concurrent-jobs 5` (`control`) / `3` (`mismatch`), `--wait-for-capacity 1500`; `control` resumed once for its unlaunched shards. Six shards ran, all `m6i.4xlarge`, 8 workers, **30 to 32 s each for 900 units**: `control` `klt-sim-6466d0cf414a`, `-7316020ad2bd`, `-e9a0fcc0a3a8`, `-77a048ebaf3f` (4 of 5; `-5fa871cfa6f1` cancelled unlaunched); `mismatch` `klt-sim-9fa6260c4986`, `-d5b7e785a2d9` (2 of 5; three cancelled unlaunched). Committed in `results/20261226-extracted-n100-partial/` (`deck-provenance.json` per variant, `summary.json`; report sha256 `d224e085…` for `control`, `da22dad8…` for `mismatch`). | **Incomplete, not cited.** `control` 3600 / 4500 units, **36 of 45 points at N = 100** (tt, ff, fs, sf): sigma exactly 0.0 on all 9 measurements at every one of them. `mismatch` 1800 / 4500 units, **18 of 45 points at N = 100** (tt, fs): `vth_*` sample sigma 0.0045 to 0.0076 V, above 0 at all 18; `hi_cm080` non-zero at 1 of 18 (3.6e-7 V), `lo_cm250` up to 2.6e-6 V, rail noise as before. Pooled over the 18 points (n = 1800) against the schematic n = 4500: `vth_cm080_mv` mean −0.0233 / sigma 0.0060 (schematic −0.0224 / 0.0066), `vth_cm165_mv` −0.0263 / 0.0062 (−0.0251 / 0.0068), `vth_cm250_mv` −0.0351 / 0.0151 (−0.0303 / 0.0113) -- a partial, 18-point comparison, not the pooled one the issue asks for. The schema-1 summary records `complete` false for both and `all_gates_pass` false. Admission: 0 of 10 shards in the first 70 min, then 6 in the next 35; the remaining 4 were cancelled at the end of the session so none outlives it. `degraded` / `degraded_neg` not submitted. |
| 2026-12-25/26 (extracted pilot) | **Extracted netlist**, `--dut layout/analog/extracted/differential_receiver_parasitic_reordered.spice` (sha256 `d308795d...1fd74d`). `mismatch`: `--n 2 --timeout-s 75 --max-units-per-job 15`, 6 shards (`klt-sim-393b62c1dda8`, `-e598cce19d0c`, `-43a3eb5855fc`, `-4a682cd50b6b`, `-93268c7f2586`, `-a5a7f4b49821`), all `done` on `m6i.4xlarge` in 2 m 24 s. `control`: `--n 4 --timeout-s 75 --max-units-per-job 46`, 4 shards; 1 admitted (`klt-sim-70635e7a8931`, `c7i.4xlarge`, 13 s), the other 3 refused `batch_no_capacity` for 25 min and were cancelled. Committed in `results/20261226-extracted-pilot/` (`deck-provenance.json` per variant, `summary.json` with report sha256 `f641b211...cd327` for `mismatch` and `ee7838e6...025e` for `control`; raw reports not committed). | **Pilot incomplete. The 45-point control gate remains open.** `mismatch` 90 / 90 units pass at 45 / 45 points; `vth_cm080_mv`, `vth_cm165_mv`, `vth_cm250_mv` sample sigma above 0 at 45 / 45 points (largest 0.0134 V at n = 2); `hi_*` sigma 0 at 43 / 45, `lo_*` 1e-13 to 1.1e-6 V, numerical noise at the rail as on the schematic deck. `control` 45 / 180 units (12 of 45 points, n = 2 to 4): sigma exactly 0.0 on all 9 measurements at all 12 points with data. The partial N=100 run covers 36/45 control points. Seven overlap with the pilot, giving 41/45 distinct control points across the two runs. Both schema-1 client netlist digests equal their sidecars' `body_spice_sha256`. **Unit timing on the extracted deck, measured on the fleet:** ngspice `runtime_s` 0.165 to 0.329 s per unit (110 units); a 15-unit shard 10 to 32 s, a 45-unit shard 13 s, with 8 workers per instance. Launch admission, not unit time, is the whole cost: 1 of 4 pilot shards admitted in 25 min, while `klt sim --list-jobs` showed nine other clients' jobs launching between 07:08 and 07:42 UTC the same morning. |
| 2026-11-05 (regrade) | throwaway `uvx --from "klayout-tools[yield]==0.9.0" klt` (the `[yield]` extra resolved), `build_requests.py --n 100 --timeout-s 75` after the limit-scale fix, `klt sim --backend batch --max-units-per-job 46 --max-concurrent-jobs 8 --wait-for-capacity 3000`, one variant at a time, no `--resume`: `mismatch` (4500 / 4500 pass), `degraded` (+0.25 V, 4409 fail / 91 errored: no threshold crossing in the sweep at `vth_cm250`), `degraded_neg` (-0.25 V, 4500 fail). Graded with `klt yield-samples --negative-control degraded --measurement <vth_*,lo_*>` and `--negative-control degraded_neg --measurement <hi_*>`, then `klt yield`. Report sha256: `mismatch` `e020179f...37c99e`, `degraded` `07a16343...187552`, `degraded_neg` `f1ac53d7...6799a`; committed yield reports in `results/20261105-n100-regrade/`. The `control` variant (`sw_stat_mismatch = 0`) was not re-run: the first row's sigma-exactly-0 result is unchanged by a limits-only fix. | **Campaign complete and graded `met`.** Seed 20261017, N=4500 per measurement, `sample_size.verdict` `sufficient` and empirical yield 1.0 (95 % lower bound 99.918 %) on all 9 measurements; negative control `detected` on all 9 (the +offset report on the 6 threshold / `lo_*` rows, the -offset report on the 3 `hi_*` rows; a single control cannot degrade both because each moves only one side). `klt signoff --manifest` renders `6.analog` `met`. Caveats: the two reports each cover a subset of rows because `klt signoff` requires every measurement in a cited report to detect its control; the controls are known-bad by construction and prove the detector, not receiver margin; normality is rejected, so read the empirical estimate. Found while regrading: the first row's `vth_*` samples were volts graded against +/-200, which is why no `vth` row could fail there. |
| 2026-11-05 | throwaway `uvx --from "klayout-tools[yield]==0.9.0" klt` (the `[yield]` extra resolved; `klt-yield-native` imports). `build_requests.py --n 100 --timeout-s 75`, `klt sim --dry-run --backend batch` first, then `mismatch` alone, waited to completion, then `control` alone, each with `--max-units-per-job 46 --max-concurrent-jobs 8 --wait-for-capacity 3000` (98 jobs per variant; `mismatch` first job `klt-sim-e1df254992d0`, `control` first job `klt-sim-d219f57f492e`; all 196 jobs `done`, no `--resume` needed, no `lost_shard`). Graded with `klt yield-samples ... --negative-control ... --format json` then `klt yield --format json`. Report sha256: `mismatch` `30e7309a...c422a438`, `control` `5d43e2a2...e18942f261`, derived `samples.json` `2d3dcb8b...c91e`, `yield.json` (as committed, before the `<work>` path scrub) `6730f824...ac4`. | **Campaign complete (4500 / 4500 passed per variant, 0 errored), grading `unmet`.** Seed 20261017, N=4500 per measurement, `sample_size.verdict` `sufficient` on all 9 measurements, empirical yield 1.0 (lower bound 99.918 % at 95 %). Within each of the 45 PVT points the `control` sigma is exactly 0 and the `mismatch` sigma is non-zero (e.g. `vth_cm080_mv` 0.0057 at `tt/2.970V/-40C`, against limits +/-200). `klt yield` nevertheless reports `negative_control.verdict = not_detected` (`degradation_detected: false`) on every measurement: its negative control must be a seeded *known-bad* variant whose yield degrades, and `sw_stat_mismatch = 0` is a better-than-nominal variant, so nominal and control yields are both 1.0 and statistically indistinguishable. Nothing here is a failure of the receiver: no sample left its limits. It is also not `6.analog` evidence: a degraded control (for example an injected input offset sized to push some samples out of limits) has to be designed and run, which changes the control variant in `build_requests.py` and is outside this PR. Normality is rejected (Anderson-Darling) and samples are pooled across 45 corners; the empirical estimate is the one to read. |
| 2026-11-02 | `mismatch` only, throwaway `uvx --from klayout-tools==0.8.0 klt sim --backend batch` (0.8.0 was uploaded 2026-10-24, after the #4019 merge of 2026-10-21), `--timeout-s 75 --max-units-per-job 46 --max-concurrent-jobs 8 --wait-for-capacity 3000`; 98 jobs. Run 1 first job `klt-sim-9c8ea782c148`; resume 1 and resume 2 (same flags plus `--resume`) re-submitted the lost shards (114 distinct job ids over the three invocations, e.g. `klt-sim-da89e3d33db5`, `klt-sim-ad6b0a47c058`, `klt-sim-3a2b1ad8bf5c`, `klt-sim-5b4d34950fb5`, `klt-sim-d5a97ec713ea`, `klt-sim-3537ad93dc0d`, `klt-sim-08f86a70c41b`) | **Outcome C, incomplete.** Run 1: 3404 / 4500 units passed, 1096 `lost_shard`. Resume 1: 4317 / 4500 passed, 183 not (`batch_job_interrupted` 137, `batch_poll_timeout` 46). Resume 2 refused: `--resume: shard map ... was written for a different request` (resume 1 had rewritten the shard map for the 183 remaining units; filed as klayout-tools#4821). Many jobs hit Spot `interrupted` after 676-1598 s. No unit failed a limit; the sample set is incomplete (4317 of 4500, so some PVT points have fewer than 100 draws) and is **not** evidence for `6.analog`. `control` was not submitted (it follows a finished `mismatch`); `klt yield` was not run. The `[yield]` extra still does not resolve (klt-yield-native not on the package index; tracked as klayout-tools#4671), so grading needs another route. No local grid was run. |
| 2026-10-21 | none submitted (issue #189 Revision 3 step 1) | Not run, outcome C. The klayout-tools#4018 fix landed as PR #4019 (merge commit `e345e690cab3`, 2026-10-21T01:51:46Z), but the latest release is v0.7.0 (PyPI upload 2026-10-08, 2396 commits behind that merge); no released `klayout-tools` carries it. Running the campaign on an unfixed tool would repeat the `lost_shard` / stalled-resume attempts above, so no fleet job was submitted and no local grid was run. Resubmit with a release that contains #4019. |
| 2026-10-20/21 | `mismatch`, `--resume --wait-for-capacity 3000 --max-units-per-job 46 --max-concurrent-jobs 8`, re-attaching to the attempt below | Stalled: shards sat at `no status.json yet` for over an hour with no further shard completing; killed by hand, so no report was written. Filed as klayout-tools#4018. `control` was not submitted. |
| 2026-10-20 | `mismatch`, `options.timeout_s` 75, `--max-units-per-job 46 --max-concurrent-jobs 8` (98 jobs) | `status: error`: 1971 / 4500 units passed, 2529 `lost_shard`. Refusals: `8 or 9 instance(s) already running + 1 requested exceeds BATCH_MAX_CONCURRENT_INSTANCES=8` (1425 units) and `224 vCPU already running ... exceeds BATCH_MAX_VCPU=224` (1104 units). The caps are fleet-wide and shared with other clients. Not usable as evidence (incomplete per point). Passing units took 16-44 s each on the fleet. |
| 2026-10-20 | **pilot**: `mismatch`, `--n 2` (90 units), `--max-units-per-job 11`, `options.timeout_s` 300; 9 jobs including `klt-sim-e3b87a8cfb4b`, `klt-sim-a62ee60389af`, `klt-sim-776f33a63c73`, `klt-sim-c0afa192932d`, `klt-sim-05ff85faed98`, `klt-sim-b12b8bdbc411`, `klt-sim-afd11d6bfc84`, `klt-sim-aa114b0ebc35`, `klt-sim-85ad9dc677aa` | 80 / 90 units passed (per-unit fleet time 16.4-23.2 s, median 21.0 s; 2 units per instance in parallel); the 9th job was `lost_shard` (9 jobs exceeded the 8-instance cap, `--max-concurrent-jobs` was not passed). A measurement, not evidence for `6.analog`. |
| 2026-10-20 | `mismatch` + `control` at once, `--max-units-per-job 150 --max-concurrent-jobs 8`, `options.timeout_s` 20 (jobs `klt-sim-859a5a27c9fe` and `klt-sim-b0e86edf3f53` among 30 shards each) | `status: error`: 30 / 21 units passed. `timeout` (ngspice killed at 20 s on the fleet; the pilot above shows a unit needs 16-23 s there, not the 0.57 s seen locally), `measurement ... produced no value` (follows the timeouts), and `lost_shard` (two concurrent client invocations went over `BATCH_MAX_CONCURRENT_INSTANCES=8`). |
| 2026-10-20 | `mismatch` and `control` as one job each (`klt-sim-a6b680424799`, `klt-sim-c7bb42741f01`) | client `timeout` at 3412 s; submit warned the 4500-unit job exceeds the fleet's 3600 s whole-job ceiling. |
| 2026-10-17 | `mismatch`, n=2 (`klt-sim-7272c1a5d04f`) | `interrupted` (Spot reclaim) about 200 s in; the client was terminated while waiting. |

Sizing taken from the pilots (use when the fleet has capacity):

- Schematic deck: slowest pilot unit 23.2 s; `--timeout-s 75` is about 3.2x
  that (the 4500-unit run saw units up to 43.8 s under load, still inside
  75 s). `--max-units-per-job <= (3600 - 120) / 75 = 46` (98 jobs per variant).
  Pass `--timeout-s 75` to `build_requests.py`; the default stays 300.
- Extracted deck (2026-12-25/26): ngspice reports 0.165 to 0.329 s per
  unit, so `--timeout-s 75` holds with the same margin, and the 46-unit
  serial bound is far more conservative than the fleet needs (units run
  8-wide on an instance). Measured on the fleet: a 900-unit shard runs in
  **30 to 32 s** on an `m6i.4xlarge` (six shards), job time after boot. So
  the extracted campaign uses `--max-units-per-job 900` (5 shards per
  variant; klt warns that the serial bound `900 x 75 + 120` exceeds the
  3600 s ceiling and submits anyway -- the measured bound is about 100x
  inside it). Launch admission, not unit time, is the whole cost: the
  2026-12-26 run waited 70 min for its first shard and then got six in
  35 min. Keep the combined `--max-concurrent-jobs` across running clients
  at or below 8, the fleet's instance cap, and cancel any shard left
  unlaunched at the end of a session.
- Extracted deck (2026-12-28, full campaign): the same sizing, confirmed on
  20 shards. Unit runtime 0.165 to 0.343 s; shard time 29 to 67 s (two
  `degraded` shards ran 50 and 67 s; every other shard 29 to 46 s). All 20
  launches were admitted on the first attempt (`capacity_wait.waited_s` 0
  against `--wait-for-capacity 1500`) with 23 of 64 fleet instances in use
  at submit time, and the four variants ran back to back in 12 minutes.
  Admission is still the only unpredictable term; a 0.10.x client is
  required (see Run).

What the next attempt has to respect:

- The campaign itself has run (2026-12-28). What remains is the `degraded`
  control (#600): whatever changes it -- offset, sweep or grader -- needs
  its decision first, then a re-run of at least that variant with the
  same DUT, N, seed and shard settings, the artifacts collected, and a
  re-grade of all four variants with `summarize.py --expected-n 100`.
- Submit one variant at a time in the order shown above.
- Pass `--max-concurrent-jobs` (at most 8) and `--wait-for-capacity`, and expect the
  shared fleet to refuse launches while other clients hold instances; run it
  when the fleet is quiet and with a released `klayout-tools` that contains the
  klayout-tools#4018 fix (PR #4019; not in v0.7.0).
- Do not lower N or drop PVT points to get a result; a reduced run is a pilot
  and is never cited as `6.analog`.

Remaining after this record: `6.digital` (cite once the pinned grader renders the
"not applicable" outcome), the single-ended receiver rows (#212), the D+
pull-up row (PDK-blocked, DR-0011) and the `degraded` control's sweep-edge
errors (#600).
