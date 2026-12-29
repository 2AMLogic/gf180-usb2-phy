# §8.2 coverage — which spec row is substantiated by which record

`spec/usb2-device-phy.md` §8.2 names the quantities every electrical claim
against this block must carry, and §8.1 fixes the 45-corner PVT matrix each of
them must be run over. This file is the **index** from those rows to the
append-only evidence that answers them. It is not the characterization report
(that is issue #27's artifact, and it will aggregate rather than replace this);
it exists so that "does every §8.2 row have a recorded pass/fail?" is a
question with a one-page answer instead of a directory crawl.

**Physical delivery, 2026-12-26 (#538).** The [0.10.10 extraction](../verification/records/analog-extraction/records/20261226-063504-39be4407.md)
changed all five netlists and both composite DUTs. The December 27 records
(differential sensitivity, shared-pad ownership, receiver skew) and the
December 28 records (driver signal quality, jitter and disabled leakage, D+ and
D− single-ended thresholds, D+ pull-up tolerance) match the current DUT hashes.
Historical verdicts below apply to the DUT and environment in each cited record.

Every row below was run over the **full 45-corner matrix** of §8.1 — 5 process
corners (`tt`, `ff`, `ss`, `fs`, `sf`) × 3 temperatures (−40, 27, 125 °C) × 3
supplies (2.97, 3.30, 3.63 V). No subset justification is claimed by any of
these records, because none of them is a subset.

- **PDK used for post-layout PVT.** All nine runs report an executing worker with gf180mcuD at
  open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`. The repository
  and the T1 item 9 testbench inventory pin `c6d73a35f524070e85faff4a6a9eef49553ebc2b`.
  The §4 receiver, §5 pull-up and §6 driver verdicts on the delivered
  extraction are **unconfirmed** until rerun at the pin. The table retains
  the values observed on the workers. Item 9 inventories the tools and
  benches needed to reproduce a run. Its grade does not identify the models
  that a batch worker executed.

  - On December 27 the submitter used the repository pin. The differential
    sensitivity worker returned a model-library hash (`f6f4a96e…`) that
    **differed** from the submitter's. The shared-pad and receiver-skew
    records report `runner_hash_unavailable`.
  - On December 28 both submitter and workers reported `f6eeac7d`. The two
    single-ended threshold records report matching worker and submitter
    library hashes on that revision. The other four records report
    `runner_hash_unavailable`. None establishes model equivalence to the pin.
- **Simulator**: ngspice-47
- **Netlist provenance**: Each record identifies its measured DUT by SHA-256.
  The testbenches instantiate positionally, so each single-block DUT uses the
  extracted netlist with the `.SUBCKT` ports reordered to match the schematic.
  The composite DUTs combine those reordered netlists.
  The December 7 driver records measured the #484 re-route at klt 0.9.2
  ([extraction](../verification/records/analog-extraction/records/20261207-005100-0c9c9ef5.md)).
  The November 17 single-ended receiver and pull-up records measured the
  klt 0.9.0 streams. The December 6 and 7 extraction checks established
  equivalence through the 0.9.2 delivery (`20261207-005100-0c9c9ef5` and
  `20261207-005101-0c9c9ef5`). The December 26 delivery changed those DUTs,
  and the December 28 runs measure the new ones.
  T1 item `7.analog` remains `unmet`/`no_evidence` pending a citable
  `klt pex` report per block. The [digital STA record](../verification/records/post-layout-pvt/records/20261226-084814-d4982817.md)
  covers three liberty corners on the #586 layout. It uses lumped
  capacitance and an ideal clock, with 7 unannotated and 3 partially
  unannotated drivers. See `manifests/README.md` item 5.digital.

  **History of the driver rows (2026-11-17, issue #51):** on the extraction
  of the first routed driver layout the same §6 rows **failed post-layout** —
  trise 27.7–32.1 ns and tfall 28.5–33.0 ns against the 4–20 ns limits, the
  rise crossover above the 2.0 V ceiling at 15 of 45 corners and the fall
  crossover below the 1.3 V floor at 14 (`20261117-005434-45b284d`) —
  root-caused in that extraction record to the routing's own output-path
  series resistance (~250 Ω into the 50 pF load; the star arm feeding the
  `rm1` series resistor on `DP_OUTINT` 211 Ω; an LVS-level extraction of the
  same stream reproduces the schematic timing, so the devices are not the
  cause). A failing post-layout row is a result, not a regression to hide
  (per #53's "Do not"); the fix was the layout re-route of issue #484, not a
  limit. Before that, the klt 0.9.2 regeneration of 2026-11-20 (issue #483)
  had moved every stream's bytes while DRC, LVS, ERC and the resistor
  dimensions were re-measured on the new bytes and the extraction was not —
  its two records were superseded without a re-run
  (`verification/records/analog-extraction/records/20261120-191509-372cca1d.md`,
  `20261120-191510-372cca1d.md`) until the two `20261206-0825xx-f234c33`
  records above closed that gap.

  **History (schematic-era state, 2026-08 → 2026-09):** the DUT of every
  experiment in the table was then the generated export under
  `design/netlist/`, not a post-layout extraction; issue #52 closed
  (PR #57, 2026-08-26) without ever committing a GDS/OASIS for any of the
  five analog blocks, and the remaining friction was tracked at
  klayout-tools#1424 (a DRC regression, closed `NOT_PLANNED`/refuted
  2026-08-26 but re-confirmed by issue #61 on 2026-09-05 to still reproduce
  byte-for-byte against the exact commit the refutation's source inspection
  covered). gf180-usb2-phy#56's `dplus_pullup` design decision was resolved
  (operator ruling 2026-09-05, FLATTEN —
  `spec/decisions/0001-dplus-pullup-switch-device-flattening.md`): that
  block's switch devices were drawn one device per gate, `klt` ingested and
  placed it, and the §5 row was re-run against the flattened netlist. It
  then had a committed layout *plan* — but a plan is not a layout:
  `dplus_pullup` routed **6 of 21 nets** and the three receiver plans
  **1 of 8/9/9**, with both supplies and every ladder node unrouted, so
  there was no analog extraction to compare against and issue #53's analog
  acceptance criterion stayed unattempted. The two upstream gaps that held
  the routed-net count down were klayout-tools#1531 and #1467, both open at
  the time; the full per-net evidence is
  `verification/records/analog-layout/records/20260909-215500-29c5780.md`.
  (The digital half has had a committed,
  DRC-clean, LVS-matched layout and, as of issue #53's `post-layout-pvt`
  experiment, a SPEF post-layout STA re-run whose record reported 364/366 design
  nets *name-annotated*:
  `verification/records/post-layout-pvt/records/20260905-182000-80d4593.md`.
  **Name annotation is not attached capacitance.** A later record found the
  same extraction recipe reported full name annotation while OpenSTA applied
  no wire parasitics (`delay_changed: false`); the 364/366 figure was not
  re-checked for attachment.
  That record superseded an earlier, partial attempt
  (`20260825-233200-1c84648.md`, 186/366 nets name-annotated, filed as
  klayout-tools#1422 and fixed by #1423); the later
  record above shows that fix changed name matching, not attached
  capacitance. No row in *this* table is
  a digital timing row, so neither post-layout-pvt record changes any
  verdict below; both are cited here only so "post-layout re-verification"
  for the digital half is discoverable from this index.)

## The table

The record column points to the December 29 provenance corrections for the
nine December 27–28 runs. Each correction supersedes its original record and
references the same stored snapshot and 45 logs. The Environment section
identifies the worker PDK and lists the submitter's revision separately.

| §8.2 row | Verified against | Experiment | Record | Verdict |
|---|---|---|---|---|
| Rise/fall time | §6 (4–20 ns into 50 pF) | `sim/driver-signal-quality/` | `20261229-180628-39ca034` (supersedes `20261228-174901-662bffd`; DUT is the committed extraction on the klt 0.10.10 delivery) | **Unconfirmed** at the repository PDK pin. Across 45 worker corners, rise time was 10.10–14.68 ns and fall time was 9.93–14.53 ns (fastest `ff_-40c_3.63v`, slowest `ss_125c_2.97v`) against the 4–20 ns limits. History: Earlier extraction **PASS** 45/45 post-layout — rise 10.11–14.69 ns (fastest `ff_-40c_3.63v`, slowest `ss_125c_2.97v`), fall 9.92–14.52 ns (same corners) against the 4–20 ns limits. History: **FAIL** 45/45 on the previous routing (`20261117-005434-45b284d`: rise 27.7–32.1 ns, fall 28.5–33.0 ns; the star arm feeding the `rm1` series resistor 211 Ω on `DP_OUTINT`, 337 Ω on `DM_OUTINT` — 51 Ω and 48 Ω on the re-routed stream). Schematic verdict kept as history: **PASS** 45/45 — rise 4.04–8.65 ns, fall 4.12–8.77 ns (`20261104-204550-2d31f87`). No limit relaxed. |
| Crossover voltage | §6 (1.3–2.0 V) | `sim/driver-signal-quality/` | `20261229-180628-39ca034` (supersedes `20261228-174901-662bffd`; DUT is the committed extraction on the klt 0.10.10 delivery) | **Unconfirmed** at the repository PDK pin. Across 45 worker corners, rise crossover was 1.425–1.824 V and fall crossover was 1.444–1.843 V (min `fs_-40c_2.97v`, max `sf_125c_3.63v`) against the 1.3–2.0 V window. History: Earlier extraction **PASS** 45/45 post-layout — rise crossing 1.414–1.817 V (min `fs_-40c_2.97v`, max `sf_125c_3.63v`), fall crossing 1.449–1.852 V (same corners) against the 1.3–2.0 V window. History: **FAIL** 29/45 corners on the previous routing (`20261117-005434-45b284d`: rise crossing up to 2.090 V, fall crossing down to 1.265 V). Schematic history: **PASS** 45/45 — 1.419–1.941 V (`20261104-204550-2d31f87`) |
| Rise/fall matching | §6 (within 10 % of each other) | `sim/driver-signal-quality/` | `20261229-180628-39ca034` (supersedes `20261228-174901-662bffd`; DUT is the committed extraction on the klt 0.10.10 delivery) | **Unconfirmed** at the repository PDK pin. Across 45 worker corners, the ratio was 0.982–1.050 (min `sf_125c_2.97v`, max `fs_-40c_2.97v`). History: Earlier extraction **PASS** 45/45 post-layout — ratio 0.984–1.052 (min `sf_125c_2.97v`, max `fs_-40c_2.97v`); on the re-routed stream the series-resistor head arms of `DP_OUTINT` and `DM_OUTINT` match to 3 Ω, so the layout adds almost no rise/fall asymmetry of its own. History: **PASS** 45/45 on the previous routing (0.963–0.983). Schematic history: **PASS** 45/45 — 0.930–1.068 (`20261104-204550-2d31f87`, the issue #277 fix; [TXOE trf fix comparison note](notes/20261104-txoe-trf-fix-comparison.md)) |
| Full-speed signal quality | §6 rows as a set + monotonic single-zero-crossing transition | `sim/driver-signal-quality/` | `20261229-180628-39ca034` (supersedes `20261228-174901-662bffd`; DUT is the committed extraction on the klt 0.10.10 delivery) | **Unconfirmed** at the repository PDK pin. **Monotonicity unverified** on all deliveries. The 45 worker corners met the §6 numeric limits. At every corner `xing_extra_ps` = 0, with `dp_over_mv` 0.19 to 0.70 and `dp_under_mv` −0.30 to −0.14. The earlier extraction (`20261207-010219-330eed6`) gave the same crossover and rail results at 45/45. The previous routing **failed** on rise/fall and crossover (`20261117-005434-45b284d`). The schematic (`20261104-204550-2d31f87`) passed the measured checks at 45/45. |
| Driver-output timing jitter | §8.2: within ±2.0 ns consecutive, ±1.0 ns paired (DR-0009); see #249 | `sim/driver-jitter/` | `20261229-180628-39ca034` (supersedes `20261228-174900-662bffd`; DUT is the committed extraction on the klt 0.10.10 delivery) | **No pass/fail claimed** (the December 28 bench measured peak-to-peak jitter without DR-0009 checks. Issue #249 covers the graded run) — 45/45 points: `tprop` 4.52–6.75 ns, grid-pp jitter 6.6–17.2 ps, consecutive-pp 12.8–33.2 ps, `xings_extra_ps` = 0 everywhere. History: Earlier extraction, **no pass/fail claimed** (see below) — data recorded at 45/45 with TXOE=1 on the extracted netlist: `tprop` 4.51–6.74 ns, grid-pp jitter 3.3–16.7 ps, consecutive-pp 6.1–32.3 ps (on the previous routing's ~29 ns edges: `tprop` 12.38–14.51 ns, 350–456 ps, 700–912 ps — `20261117-010413-45b284d`). The last and expected final crossover coincided (`xings_extra_ps` = 0 everywhere) |
| Driver disabled-state leakage (TXOE=0) | No §6/§8.2 numeric limit: engineering data, no spec limit | `sim/driver-disabled-leakage/` | `20261229-180628-39ca034` (supersedes `20261228-174901-662bffd`; DUT is the committed extraction on the klt 0.10.10 delivery) | **No pass/fail claimed** — 45/45 points completed. Worst release transient 47.8 µA at `ff_125c_2.97v`; settled SE0-state leakage worst 33.7 nA (`ff_125c_3.63v`). History: Earlier extraction, **no pass/fail claimed** — engineering data, no spec limit; 45/45 points completed on the extracted netlist. Worst release transient 47.8 µA at `ff_125c_2.97v` (host driving 3.3 V into a 2.97 V-supplied cell, over-rail case, same corner as the schematic-era worst); settled SE0-state leakage worst 33.6 nA (`ff_125c_3.63v`) |
| Shared-pad-bus host/device ownership on shared DP/DM | No §6/§8.2 numeric limit: engineering data, no spec limit (integration evidence for the DR-0004 pin contract, `spec/decisions/0004-digital-analog-pin-contract.md`) | `sim/shared-pad-bus/` | `20261229-180628-39ca034` (supersedes `20261227-161030-05bb446`; DUT is the composite of the five committed post-layout extractions on the klt 0.10.10 delivery, `layout/analog/extracted/shared_pad_dut_extracted.spice`) | **No pass/fail claimed** — engineering data, no spec limit; 45/45 points completed post-layout. Reports pad voltages, receiver output levels and pad-crossing-to-output delays on the shared nets; the only checks are a functional-polarity smoke count (`polarity_errors` = 0 at every corner) and a harness-integrity check that the deliberate contention is visible to the current meter (17.9–29.0 mA per pad, floor 1 mA). No compliance claim: the pending DR-0004 rulings (§6 high-Z/leakage row; RXD not consumed by the digital side) are not settled here |
| D+ pull-up tolerance | §5 (1.5 kΩ ±5 %) | `sim/dplus-pullup-tolerance/` | `20261229-180628-39ca034` (supersedes `20261228-174901-662bffd`; DUT is the committed extraction on the klt 0.10.10 delivery) | **Unconfirmed** at the repository PDK pin. Across 45 worker corners, the best-code error was 0.02–2.84 % (worst `ss_125c_3.63v`), effective pull-up 1457.4–1529.5 Ω against 1425–1575 Ω, best trim code 25–31; `r_code0` spread 28.8 %. Each corner was trimmed independently. Fixed-per-die tolerance remains unconfirmed on this extraction. History: Earlier extraction **PASS** 45/45 post-layout — best-code error 0.08–2.29 % (worst `ss_125c_3.63v`), effective pull-up 1465.7–1527.8 Ω against 1425–1575 Ω, best trim code 25–31 across the grid; `r_code0` spread 28.5 % (harness integrity check now passes on the full grid). Schematic history: **PASS** 45/45 (`20260905-185112-6bfe679`, the flattened-netlist re-run of issue #56 / DR-0001) |
| Receiver thresholds — differential | §4 (\|D+ − D−\| > 200 mV over 0.8–2.5 V common mode) | `sim/diff-receiver-sensitivity/` | `20261229-180628-39ca034` (supersedes `20261227-161246-05bb446`; DUT is the committed post-layout extraction of `differential_receiver` on the klt 0.10.10 delivery) | **Unconfirmed** at the repository PDK pin. **Mismatch unconfirmed** on the delivered DUT (`7e3e3bc5…`). The [first mismatch campaign](diff-receiver-mc/results/20261228-extracted-n100/summary.json) and the [split-offset repeat](diff-receiver-mc/results/20261228-extracted-n100-controls/summary.json) both measured the earlier `d308795d…` extraction. The deterministic worker sweep met the limit at 45/45 corners at each of 0.8, 1.65 and 2.5 V common mode, with a worst input-referred threshold of −83 mV (`fs_125c_2.97v`, 2.5 V common mode; was −81 mV schematic). Schematic history: **PASS**, worst −81 mV (`20261008-193113-2e9f63e`, the issue #97 sizing fix; the earlier 30/45 failure at 2.5 V retained as history below) |
| Receiver thresholds — single-ended D+ | §4 (VIH > 2.0 V, VIL < 0.8 V) | `sim/se-receiver-dp-thresholds/` | `20261229-180628-39ca034` (supersedes `20261228-174901-662bffd`; DUT is the committed extraction on the klt 0.10.10 delivery) | **Unconfirmed** at the repository PDK pin. Across 45 worker corners, the trip point was 1.190–1.497 V and the output reached the rail at both VIL and VIH. History: Earlier extraction **PASS** 45/45 post-layout — trip point 1.162–1.476 V across the grid, hard rail at both VIL and VIH at every corner. Schematic history: **PASS** 45/45 (`20260817-203631-a408cb6`) |
| Receiver thresholds — single-ended D− | §4 (VIH > 2.0 V, VIL < 0.8 V) | `sim/se-receiver-dm-thresholds/` | `20261229-180628-39ca034` (supersedes `20261228-174901-662bffd`; DUT is the committed extraction on the klt 0.10.10 delivery) | **Unconfirmed** at the repository PDK pin. Across 45 worker corners, the trip point was 1.190–1.497 V and the output reached the rail at both VIL and VIH. History: Earlier extraction **PASS** 45/45 post-layout — trip point 1.162–1.476 V, hard rail at both VIL and VIH at every corner. Schematic history: **PASS** 45/45 (`20260817-203654-a408cb6`) |
| RX receiver-output delay and skew (single-ended pair and differential receiver) | No §6/§8.2 numeric limit: engineering data for DR-0003 gate 1 (`spec/decisions/0003-rx-bit-sampling-vs-clock-tolerance.md`, "DP/DM skew at the analog receiver outputs"), no spec limit | `sim/receiver-skew/` | `sim/receiver-skew/records/20261229-180628-39ca034.md` (supersedes `20261227-161029-05bb446`; 45-corner batch run on the klt 0.10.10 delivery; DUT is `layout/analog/extracted/receivers_dut_extracted.spice`; the record embeds its skew summary) | **No pass/fail claimed** — engineering data from open_pdks `f6eeac7d`; the record status is PASS on the functional checks only |
| DRC / LVS | §8.2 layout hygiene | `layout/digital/`; `layout/analog/` | Digital [DRC](../verification/records/digital-drc/records/20261226-153844-8fde82ed.md) and [LVS](../verification/records/digital-lvs/records/20261226-153121-8fde82ed.md). Analog [delivery](../verification/records/analog-layout/records/20261226-063502-39be4407.md), [DRC](../verification/records/analog-drc/records/20261226-063503-39be4407.md), [LVS](../verification/records/analog-lvs/records/20261226-063500-39be4407.md) and [ERC](../verification/records/analog-erc/records/20261226-063501-39be4407.md) | Digital DRC found zero violations and LVS matched. All five analog streams reproduced at klt 0.10.10 with all 67 nets routed, zero DRC violations and zero LVS errors. LVS pairs poly resistors by topology alone. Supply ERC found zero issues. T1 items `4.analog` and `11.analog` are met, the latter for structural power delivery. The analog DRC citations (#246), exact crossover-count jitter run (#249) and per-block PEX reports remain open. See [layout history](../layout/analog/HISTORY.md) for earlier failures. |

**Full-speed signal quality.** The bench compares the last differential
crossover with the first falling crossover and checks the D+ extrema against
the rails. A slope reversal within the rails on one side of the crossover
can pass all three checks. The §8.2 row needs a waveform check on both
transitions at all 45 corners, with an in-rail reversal as a control.

The §6 rise/fall and crossover limits failed in the first record,
`20260817-203552-a408cb6`. The measured §6 checks passed at 45/45 in
`20261015-104027-d109790` (issue #96). The fix was a re-size of the
output stage and predriver in `design/differential_driver.sch`. The old
record stays as the evidence of the 60/30 µm design.

**Driver §6 history through the 0.9.2 extraction.** On the extraction of the
first routed layout (2026-11-17, issue #51) the same four rows **failed** —
rise/fall 27.7–33.0 ns against the 4–20 ns limits at all 45 corners, rise
crossover above 2.0 V at 15 corners and fall crossover below 1.3 V at 14
(`20261117-005434-45b284d`); the root cause was layout, not sizing — the
routing's output-path series resistance, per that extraction record's
bisection. On the extraction of the re-routed layout (2026-12-07, issue #484)
the §6 numeric checks **pass at 45/45** (`20261207-010219-330eed6`): rise
10.11–14.69 ns, fall 9.92–14.52 ns, rise/fall ratio 0.984–1.052, crossover
1.414–1.852 V. The fix was a bounded layout iteration — the series resistors
moved beside the output banks and the two internal output nets routed on
3.0 µm metal-3 tracks — with the schematic untouched; the star arm feeding
each `rm1` series resistor went from 211 Ω / 337 Ω to 51 Ω / 48 Ω
(`verification/records/analog-extraction/records/20261207-005100-0c9c9ef5.md`).
No limit is relaxed in either record; both stand. What the re-routed
layout's margins are: the slowest edge (`ss_125c_2.97v`) is 5.3 ns inside
the 20 ns ceiling, the fastest (`ff_-40c_3.63v`) 5.9 ns above the 4 ns
floor, the lowest crossover 0.114 V above the floor and the highest 0.148 V
below the ceiling, the widest rise/fall ratio 0.048 inside its bound.

## Driver §6 rows — failure history and the fix (issue #96)

**Schematic result** (`20261015-104027-d109790`, supersedes
`20260817-203552-a408cb6`): 45/45 corners pass the measured §6 checks, taken through
`klt sim` on the Spot batch fleet (ngspice-46). Rise 4.09–8.78 ns, fall
4.13–8.76 ns, `t_rise/t_fall` 0.944–1.086, crossover 1.405–1.883 V, overshoot
and undershoot ≤ 1.4 mV in magnitude, last crossover coincident with the first falling crossover. Nominal
(`tt`/27 °C/3.30 V): rise 5.90 ns, fall 5.86 ns, ratio 1.006, crossover
1.633 V.

**Re-size**: output PMOS `W=60u` → `W=80u m=4`, output NMOS `W=30u` →
`W=30u m=4` (an effective 320u/120u, P:N ≈ 2.7:1 rather than 2:1), predriver
PMOS/NMOS `4u/2u` → `8u/2.5u`. The `rm1` ~36 Ω series termination and the poly
slew resistor are unchanged, so the §6 output resistance is untouched. The
larger output stage cuts the RC at the gate and lets the P:N ratio be tuned
for equal rise and fall.

**Residual risk, not a failure**: the fast corner (`ff`, −40 °C, 3.63 V) has
rise 4.094 ns and fall 4.132 ns, 2.3 % and 3.3 % above the 4 ns floor. That
is a pass, and it is also the thinnest margin in the table; layout parasitics
(none committed) will slow edges, which helps this end and costs margin at
the 20 ns end, where there is a factor of 2.3.

### What was wrong (history, from `20260817-203552-a408cb6`)

**Rise/fall matching, 36/45 corners.** `t_rise / t_fall` ranged from 0.979
(`sf_125c_3.63v`) to 1.402 (`fs_-40c_2.97v`) against a ratified window of
[0.90, 1.10]. The output stage was a 60 µm PMOS / 30 µm NMOS pair into a fixed
~36 Ω `rm1` series termination, so its pull-up was systematically weaker than
its pull-down once carrier mobility is accounted for, and the imbalance was
amplified by the skewed process corners (`fs` was worst, `sf` the only family
inside the window).

**Rise time > 20 ns, 3/45 corners:** `ss_125c_2.97v` (22.33 ns),
`fs_125c_2.97v` (20.92 ns) and `ss_125c_3.30v` (20.79 ns), the weakest-drive
corners of the matrix.

**Crossover < 1.3 V, 2/45 corners:** `fs_27c_2.97v` (1.2935 V) and
`fs_-40c_2.97v` (1.2968 V), the same asymmetry seen as a crossing below
mid-rail.

### Schematic differential receiver at 2.5 V common mode (issue #97)

**Schematic result** (`20261008-193113-2e9f63e`, supersedes
`20260817-203852-5a963e7`, issue #97): all three common-mode points pass at
45/45 corners, against the unchanged ±200 mV requirement. Input-referred
threshold: −31.5…−14.5 mV at 0.8 V, −34.9…−16.1 mV at 1.65 V, −81.0…−18.5 mV
at 2.5 V (worst: `fs_125c_2.97v`); output levels are valid logic levels at
±200 mV everywhere. This run was taken through `klt sim` on the Spot batch
fleet (ngspice-46); its threshold is the interpolated `.meas ... WHEN`
crossing, so it is not quantised to the 1 mV sweep step the earlier records'
vector form was.

**What was wrong** (history, from `20260817-203852-5a963e7`): at the 0.8 V and
1.65 V common-mode points the input-referred threshold stayed within
−89…−32 mV, but at 2.5 V it degraded to −60…−500 mV and at 30 of the 45
corners the receiver read a **K** state (D+ − D− = −200 mV) as a **J**. The
original diagnosis (OTA output common mode above the buffer trip point) was
right in effect but the precise mechanism, found in issue #97, is that the
NMOS input pair cannot pull `AMPOUT` below its own tail node
(V_cm − V_GS,n ≈ 1.6 V at 2.5 V common mode), which sits above the old
mid-rail trip point of the first buffer inverter, so a K state never read low.

**Fix**: the first buffer inverter was made deliberately P-heavy
(`MP_B1`/`MN_B1` 8u/4u → 32u/2u), moving its trip point to about 0.65·VDD (2.13 V at tt/27 °C/3.3 V),
which is the OTA's balanced output level (VDD − |V_SG,p| of the diode load)
and tracks it over supply. This was the cheap sizing lever the issue named
first; the complementary-input-pair topology change was not needed. The
single-ended receivers and the spec are untouched.

Records `20261008-191800-f6a4f18` and `20261008-191928-8b1f27c` are 0/45
infrastructure-error records (the fleet runner image's klt predated the
client's request features) kept as append-only evidence of the failed
submissions; they carry no design result.

### Jitter — exact crossover-count check on the earlier driver

The December 28 sweep on the delivered driver reports peak-to-peak values
over a pattern with intervals up to six bits. The December 29 runs for #249
measured signed interval errors over seven-bit intervals and fourteen-bit
pairs on the earlier driver (DUT SHA-256 `46b1247c…`, versus `9d547064…`
in the table). Both results apply to that earlier extraction.

§8.2 limits this row to ±2.0 ns consecutive and ±1.0 ns paired
([DR-0009](../spec/decisions/0009-driver-output-jitter-limit.md)). Record
`20261229-111010-57f1618` grades both over the 45-corner grid on the extracted
driver, at 12 Mbps into 50 pF per line with TXOE enabled. All 45 corners
reported zero separation between the twelfth and last crossover. The
envelope allowed ±1 ps, which also admits a subpicosecond recrossing.
The [repeat for #249](driver-jitter/records/20261229-134323-735cb87.md)
required zero separation and passed all 45 corners with the same maxima.
Its [PDK inputs](driver-jitter/corners/20261229-134323-735cb87/pdk-provenance.md)
were `design.ngspice` from `c6d73a35` and the worker's model library from
`f6eeac7d`. The `5.analog` citation awaits an envelope with this check on
the delivered driver at the repository PDK pin.

- **Consecutive** (deviation of each crossover interval from its bit count):
  2.57–16.38 ps, worst at `fs_27c_2.97v`, limit 2000 ps.
- **Paired** (difference in grid deviation between same-direction
  transitions): 0.17–2.16 ps, worst at `ss_125c_2.97v`, limit 1000 ps.
- **Stimulus.** Crossings 9–12 occur at bit indices 17, 24, 31 and 38 on
  the stimulus grid. The measurement cards count from the first crossing
  (bit index 1), so the corresponding offsets are 16, 23, 30 and 37 bit
  periods. These four transitions give three seven-bit intervals and
  fourteen-bit pairs of both polarities. The superseded records used an
  eight-transition pattern whose longest interval was six bits.

**Scope of the claim** (DR-0009 Decision 3): the stimulus is ideal, so the
numbers are the driver's delay and rise/fall mismatch contribution. Clock
jitter (§7), noise and the whole-source TDJ1/TDJ2 are not measured. The
corner-to-corner spread of the propagation delay is not a jitter quantity
under §8.2 as amended.

The harness unit test `test_driver_jitter.py` runs the bench's measurement cards on
synthetic crossings with known offsets, including ones that must fail each
bound.

## Digital (§2, §3) — where its evidence lives

§8.2's table is entirely analog; the digital UTMI-side logic's verification
floor is set by §11 ("verified by a cocotb testbench, bit-exact against
NRZI/bit-stuffing/SYNC/EOP/line-state behavior") rather than by a PVT row. That
evidence already exists and is not re-derived here:

| §11 digital clause | Record |
|---|---|
| NRZI encode/decode, bit stuffing/destuffing, codec loopback | `verification/records/bit-codec-functional/records/20260816-074908-4e92fcc.md` |
| SYNC detection, EOP detection, line-state decode, top-level UTMI wrapper | `verification/records/utmi-framing-functional/records/20260817-184228-72de176.md` |

**Open §7 failure.** The receiver corrupts 64-byte packets with an
independent host at ±2500 ppm relative to a nominal device clock. All 48
cases at those offsets and length failed across eight start phases and three
payload patterns. The §7 tolerance remains ±2500 ppm pending an end-to-end
demonstration of correct reception.
[Failure tracker #604](https://github.com/2AMLogic/gf180-usb2-phy/issues/604) ·
[Independent-host matrix](../verification/records/utmi-framing-functional/artifacts/20261008-210900-2875d57/usb-rx-clock-tolerance-matrix.json)

Gate-level PVT timing closure of that logic across the same §8.1 grid is
**not** covered: STA exists at three liberty corners only (see the
netlist-provenance note above). The SDF-annotated gate-level replay exists for
the slow and nominal corners only. The [slow SDF replay](../verification/records/post-layout-functional/records/20261226-084816-d4982817.md)
passed 116/116 with partial annotation as a functional check. §8.2 does
not require it, so it is noted here as a known gap rather than claimed.

## Reproducing the post-layout sweeps

Use a worker with the pinned gf180mcuD installation and record its executed
open_pdks revision and model provenance. The harness defaults to the
schematic DUT. Select the delivered extraction explicitly for each bench.

```bash
python3 sim/run_corners.py --check-env
export KLT_SIM_BACKEND=batch
extracted=layout/analog/extracted
for bench in driver-signal-quality driver-jitter driver-disabled-leakage; do
  python3 sim/run_corners.py "$bench" --dut "$extracted/differential_driver_parasitic_reordered.spice"
done
python3 sim/run_corners.py diff-receiver-sensitivity --dut "$extracted/differential_receiver_parasitic_reordered.spice"
python3 sim/run_corners.py se-receiver-dp-thresholds --dut "$extracted/se_receiver_dp_parasitic_reordered.spice"
python3 sim/run_corners.py se-receiver-dm-thresholds --dut "$extracted/se_receiver_dm_parasitic_reordered.spice"
python3 sim/run_corners.py dplus-pullup-tolerance --dut "$extracted/dplus_pullup_parasitic_reordered.spice"
python3 sim/run_corners.py shared-pad-bus --dut "$extracted/shared_pad_dut_extracted.spice"
python3 sim/run_corners.py receiver-skew --dut "$extracted/receivers_dut_extracted.spice"
```

Each sweep writes a new record. When superseding a result, pass
`--supersedes` with the record ID from that experiment. To assess the
fixed-per-die trim, restore the selected pull-up record's 45 corner logs
from its artifact manifest under their recorded names, then run
`python3 sim/dplus-pullup-tolerance/analyze_fixed_trim.py <record-id>`.
The full resistance tables are needed to hold one code per process corner
across temperature and supply. For receiver mismatch, use the separate
[Monte Carlo campaign](diff-receiver-mc/README.md#run-fleet-only) on the
delivered extraction.
