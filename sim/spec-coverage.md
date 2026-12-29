# §8.2 coverage — which spec row is substantiated by which record

`spec/usb2-device-phy.md` §8.2 names the quantities every electrical claim
against this block must carry, and §8.1 fixes the 45-corner PVT matrix each of
them must be run over. This file is the **index** from those rows to the
append-only evidence that answers them. It is not the characterization report
(that is issue #27's artifact, and it will aggregate rather than replace this);
it exists so that "does every §8.2 row have a recorded pass/fail?" is a
question with a one-page answer instead of a directory crawl.

Every row below was run over the **full 45-corner matrix** of §8.1 — 5 process
corners (`tt`, `ff`, `ss`, `fs`, `sf`) × 3 temperatures (−40, 27, 125 °C) × 3
supplies (2.97, 3.30, 3.63 V). No subset justification is claimed by any of
these records, because none of them is a subset.

- **PDK**: `gf180mcuD` @ open_pdks `c6d73a35f524070e85faff4a6a9eef49553ebc2b`
- **Simulator**: ngspice-47
- **Netlist provenance** (current state: `layout/README.md` § "Analog"):
  **extracted** — the DUT of every analog row's current record below is a
  committed parasitic-annotated extraction under `layout/analog/extracted/`,
  not the schematic export, each as-written plus a one-line port-reordered
  twin — klt's `.SUBCKT` port order differs from `design/netlist/`'s and
  every testbench instantiates positionally, so the as-written netlist
  either errors the harness leg or returns confidently wrong numbers (the
  trap holds on all four blocks, re-measured in
  `verification/records/analog-extraction/records/20261117-011552-45b284d.md`).
  Two groups. **The three driver rows (issue #484, 2026-12-07)** were re-run
  on the extraction of the **re-routed** `differential_driver` stream at klt
  0.9.2 — the stream committed today (delivery record
  `verification/records/analog-layout/records/20261207-005200-0c9c9ef5.md`;
  extraction record
  `verification/records/analog-extraction/records/20261207-005100-0c9c9ef5.md`,
  which reproduces every committed netlist of its chain byte for byte from
  the committed streams). On it the driver's §6 rows **pass post-layout at
  45/45 corners**: trise 10.11–14.69 ns and tfall 9.92–14.52 ns against the
  4–20 ns limits, rise and fall crossover 1.414–1.852 V against 1.3–2.0 V,
  rise/fall ratio 0.984–1.052 against 0.90–1.10. No limit was relaxed to
  record it (per #53's "Do not"). **The shared-pad-bus row** was re-run too, on the
  composite of the five committed extractions regenerated with the new
  driver (`20261207-014325-684912b`). **The other five rows** still cite
  their 2026-11-17 (issue #51) records, whose DUTs are extractions of the
  klt 0.9.0-era streams; the pinned klt reproduces those committed netlists byte
  for byte from the committed streams, and `klt diff` plus an independent
  `klayout.db` comparison show the committed streams are shape-equivalent to
  the ones those records measured
  (`verification/records/analog-extraction/records/20261206-082500-f234c33.md`
  and `20261206-082501-f234c33.md`, whose chains' heads are
  `20261207-005100-0c9c9ef5` and `20261207-005101-0c9c9ef5`), so they describe
  the committed receivers and pull-up without having been re-driven. T1
  item `7.analog` still reads `unmet`/`no_evidence`: it takes a `klt pex`
  report per block and none is citable. The digital STA evidence is
  unchanged:
  `verification/records/post-layout-pvt/records/20261015-011505-32db02a.md`
  (regenerated layout of #131; three liberty corners, parasitics attached with `--def-pins`, 7 unannotated
  and 3 partially unannotated drivers, lumped capacitance with no wire RC
  delay, ideal clock, no lateral coupling; not RC signoff and not the §8.1
  45-corner matrix — see `manifests/README.md` item 5.digital).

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

Record IDs are current **as of this file's last edit**; records are
append-only, so a later re-run mints a new record ID in the same experiment
directory and names the one below in its **Supersedes** field. Trust the
experiment directory, and read its newest record. The four `20261207-*`
records below are post-layout records on the committed `differential_driver`
stream (issue #484; the shared-pad one through the regenerated composite
DUT); every `20261117-*` record below is a post-layout record
whose DUT is an extraction of the klt 0.9.0-era streams, which the 0.9.2
regeneration of 2026-11-20 replaced; see "Netlist provenance" above for what
that does and does not make them a claim about.

| §8.2 row | Verified against | Experiment | Record | Verdict |
|---|---|---|---|---|
| Rise/fall time | §6 (4–20 ns into 50 pF) | `sim/driver-signal-quality/` | `20261207-010219-330eed6` (supersedes `20261117-005434-45b284d`, the post-layout record on the previous routing; the DUT is the extraction of the re-routed driver stream, issue #484, `klt sim` 0.9.2 client / 0.9.0 runner on ngspice-47) | **PASS** 45/45 post-layout — rise 10.11–14.69 ns (fastest `ff_-40c_3.63v`, slowest `ss_125c_2.97v`), fall 9.92–14.52 ns (same corners) against the 4–20 ns limits. History: **FAIL** 45/45 on the previous routing (`20261117-005434-45b284d`: rise 27.7–32.1 ns, fall 28.5–33.0 ns; the star arm feeding the `rm1` series resistor 211 Ω on `DP_OUTINT`, 337 Ω on `DM_OUTINT` — 51 Ω and 48 Ω on the re-routed stream). Schematic verdict kept as history: **PASS** 45/45 — rise 4.04–8.65 ns, fall 4.12–8.77 ns (`20261104-204550-2d31f87`). No limit relaxed. |
| Crossover voltage | §6 (1.3–2.0 V) | `sim/driver-signal-quality/` | `20261207-010219-330eed6` | **PASS** 45/45 post-layout — rise crossing 1.414–1.817 V (min `fs_-40c_2.97v`, max `sf_125c_3.63v`), fall crossing 1.449–1.852 V (same corners) against the 1.3–2.0 V window. History: **FAIL** 29/45 corners on the previous routing (`20261117-005434-45b284d`: rise crossing up to 2.090 V, fall crossing down to 1.265 V). Schematic history: **PASS** 45/45 — 1.419–1.941 V (`20261104-204550-2d31f87`) |
| Rise/fall matching | §6 (within 10 % of each other) | `sim/driver-signal-quality/` | `20261207-010219-330eed6` | **PASS** 45/45 post-layout — ratio 0.984–1.052 (min `sf_125c_2.97v`, max `fs_-40c_2.97v`); on the re-routed stream the series-resistor head arms of `DP_OUTINT` and `DM_OUTINT` match to 3 Ω, so the layout adds almost no rise/fall asymmetry of its own. History: **PASS** 45/45 on the previous routing (0.963–0.983). Schematic history: **PASS** 45/45 — 0.930–1.068 (`20261104-204550-2d31f87`, the issue #277 fix; [TXOE trf fix comparison note](notes/20261104-txoe-trf-fix-comparison.md)) |
| Full-speed signal quality | §6 rows as a set + monotonic single-zero-crossing transition | `sim/driver-signal-quality/` | `20261207-010219-330eed6` | **PASS** 45/45 post-layout — the set passes with every §6 row; monotonicity passes (`xing_extra_ps` = 0 everywhere) and overshoot/undershoot stay in limit (`dp_over_mv` 0.19 to 0.70, `dp_under_mv` −0.30 to −0.14). History: **FAIL** on the previous routing (`20261117-005434-45b284d`: the set failed because its rise/fall and crossover rows did). Schematic history: **PASS** 45/45 (`20261104-204550-2d31f87`) |
| Driver-output timing jitter | §8.2: within ±2.0 ns consecutive, ±1.0 ns paired (DR-0009) | `sim/driver-jitter/` | `20261229-134323-735cb87` (supersedes `20261229-111010-57f1618`, which allowed a ±1 ps crossover difference; same extracted driver and stimulus with seven-bit intervals; `klt sim` 0.10.16 client / 0.10.0 runner on ngspice-47) | **PASS** 45/45 post-layout — Consecutive 2.57–16.38 ps (worst `fs_27c_2.97v`), paired 0.17–2.16 ps (worst `ss_125c_2.97v`), `tprop` 4.51–6.74 ns, no extra crossing. Driver delay and rise/fall mismatch contribution only (DR-0009 Decision 3); see below. History: `20261207-010219-330eed6` and earlier records graded no jitter quantity |
| Driver disabled-state leakage (TXOE=0) | No §6/§8.2 numeric limit: engineering data, no spec limit | `sim/driver-disabled-leakage/` | `20261207-010219-330eed6` (supersedes `20261117-005846-45b284d`; DUT is the extraction of the re-routed driver stream, issue #484) | **No pass/fail claimed** — engineering data, no spec limit; 45/45 points completed on the extracted netlist. Worst release transient 47.8 µA at `ff_125c_2.97v` (host driving 3.3 V into a 2.97 V-supplied cell, over-rail case, same corner as the schematic-era worst); settled SE0-state leakage worst 33.6 nA (`ff_125c_3.63v`) |
| Shared-pad-bus host/device ownership on shared DP/DM | No §6/§8.2 numeric limit: engineering data, no spec limit (integration evidence for the DR-0004 pin contract, `spec/decisions/0004-digital-analog-pin-contract.md`) | `sim/shared-pad-bus/` | `20261207-014325-684912b` (supersedes `20261117-010802-45b284d`; DUT is the composite of the five committed post-layout extractions, `layout/analog/extracted/shared_pad_dut_extracted.spice`, regenerated with the re-routed driver of issue #484) | **No pass/fail claimed** — engineering data, no spec limit; 45/45 points completed post-layout. Reports pad voltages, receiver output levels and pad-crossing-to-output delays on the shared nets; the only checks are a functional-polarity smoke count (`polarity_errors` = 0 at every corner) and a harness-integrity check that the deliberate contention is visible to the current meter (17.9–29.0 mA per pad, floor 1 mA). On the re-routed driver the device-driven pad levels sit closer to the rails (device K on D+ 0.083–0.150 V, against 0.213–0.353 V on the previous routing's record). No compliance claim: the pending DR-0004 rulings (§6 high-Z/leakage row; RXD not consumed by the digital side) are not settled here |
| D+ pull-up tolerance | §5 (1.5 kΩ ±5 %) | `sim/dplus-pullup-tolerance/` | `20261117-005250-45b284d` (supersedes `20260905-185112-6bfe679`; DUT is the committed post-layout extraction, issue #51) | **PASS** 45/45 post-layout — best-code error 0.08–2.29 % (worst `ss_125c_3.63v`), effective pull-up 1465.7–1527.8 Ω against 1425–1575 Ω, best trim code 25–31 across the grid; `r_code0` spread 28.5 % (harness integrity check now passes on the full grid). Schematic history: **PASS** 45/45 (`20260905-185112-6bfe679`, the flattened-netlist re-run of issue #56 / DR-0001) |
| Receiver thresholds — differential | §4 (\|D+ − D−\| > 200 mV over 0.8–2.5 V common mode) | `sim/diff-receiver-sensitivity/` | `20261117-013614-7cd74e7` (supersedes `20261008-193113-2e9f63e`; DUT is the committed post-layout extraction of `differential_receiver`, issue #51) | **PASS** — 45/45 corners at each of the 0.8 V, 1.65 V and 2.5 V common-mode points on the extracted netlist; worst input-referred threshold −84.0 mV (`fs_125c_2.97v`, 2.5 V common mode; was −81 mV schematic). Schematic history: **PASS**, worst −81 mV (`20261008-193113-2e9f63e`, the issue #97 sizing fix; the earlier 30/45 failure at 2.5 V retained as history below) |
| Receiver thresholds — single-ended D+ | §4 (VIH > 2.0 V, VIL < 0.8 V) | `sim/se-receiver-dp-thresholds/` | `20261117-004923-45b284d` (supersedes `20260817-203631-a408cb6`; DUT is the committed post-layout extraction, issue #51) | **PASS** 45/45 post-layout — trip point 1.162–1.476 V across the grid, hard rail at both VIL and VIH at every corner. Schematic history: **PASS** 45/45 (`20260817-203631-a408cb6`) |
| Receiver thresholds — single-ended D− | §4 (VIH > 2.0 V, VIL < 0.8 V) | `sim/se-receiver-dm-thresholds/` | `20261117-005048-45b284d` (supersedes `20260817-203654-a408cb6`; DUT is the committed post-layout extraction, issue #51) | **PASS** 45/45 post-layout — trip point 1.162–1.476 V, hard rail at both VIL and VIH at every corner. Schematic history: **PASS** 45/45 (`20260817-203654-a408cb6`) |
| RX receiver-output delay and skew (single-ended pair and differential receiver) | No §6/§8.2 numeric limit: engineering data for DR-0003 gate 1 (`spec/decisions/0003-rx-bit-sampling-vs-clock-tolerance.md`, "DP/DM skew at the analog receiver outputs"), no spec limit | `sim/receiver-skew/` | `sim/receiver-skew/records/20261224-132401-f4194dc.md` (45-corner batch run on the Spot fleet, job `klt-sim-04d14991b290`, klt 0.10.0, 677 s wall; DUT is the committed extraction `layout/analog/extracted/receivers_dut_extracted.spice`, sha256 `bec48cfb…`; the record embeds the output of `python3 sim/receiver-skew/summarize_skew.py <record> --embed`, and `--check` replays it). Eight earlier submits were refused `batch_no_capacity` on 2026-12-24, six between 10:42 and 12:06 UTC and two at 12:56 and 13:13 UTC, with 224 to 416 vCPU in flight or reserved against the fleet's 224 vCPU shared budget | **No pass/fail is claimed: there is no spec limit to pass against, and none is adopted (DR-0003 has not set one).** The record is **PASS** 45/45 against the bench's functional and harness-integrity checks only: every output switches in all ten transitions at every corner, `RXD` reads J at 2.4 / 2.1 V and K at 2.1 / 2.4 V while both single-ended outputs read 1, the 1.0 ns negative-control delay is recovered within 0.1 ps, and the pads stay within 1.9 ps of their edge times and 0.7 mV of their crossover voltages. Worst skew over the 45 corners and the ten dynamic cases, sign positive when the first output switches later: `RXDP`-`RXDM` -21.091 ns (`ss_-40c_2.97v`, `e20_x20_kj`) to +21.058 ns (`ss_-40c_2.97v`, `e20_x20_jk`); `RXD`-`RXDP` -10.024 ns (`sf_-40c_2.97v`, `e20_x20_jk`) to +6.720 ns (`sf_125c_2.97v`, `e20_x20_kj`); `RXD`-`RXDM` -14.808 ns (`ss_-40c_2.97v`, `e20_x20_kj`) to +11.641 ns (`ss_-40c_2.97v`, `e20_x20_jk`). |
| DRC / LVS | §8.2 marks this "N/A — layout hygiene, not an electrical spec row" | `layout/digital/`; `layout/analog/` | `verification/records/digital-drc/records/20260825-224815-6a83263.md`; `verification/records/digital-lvs/records/20260825-224930-6a83263.md`; `verification/records/analog-layout/records/20261207-005200-0c9c9ef5.md`; `verification/records/analog-lvs/records/20261207-005002-0c9c9ef5.md` | **PASS for the digital half. Analog layout delivered and LVS-matched; analog signoff still open.** `klt drc` on `layout/digital/usb_utmi_phy.gds` is `clean` / 0 violations; gate-level `klt lvs` against the as-built netlist is `match` / 0 mismatches, with a passing negative control (the digital rows are cited at their original records; later re-runs are in `verification/records/digital-drc/` and `digital-lvs/`). For analog, the current state is in `layout/README.md` § "Analog" and in the two head records cited at left (both minted at klt 0.9.2 on the committed streams after the driver re-route of issue #484 — the driver's delivery with the replay gate at 0 on all five, then five matches with zero errors; dated history: the klt 0.9.2 delivery `20261120-191504-372cca1d` and LVS records `20261123-033612-661ffac1` and `20261202-011329-21a492a7`, and the klt 0.9.0-era `20261116-000742-8dff986` and `20261115-175000-5279711` before them): **all five** blocks (`differential_driver`, `differential_receiver`, `se_receiver_dm`, `se_receiver_dp`, `dplus_pullup`) have a committed, **fully routed** GDS under `layout/analog/` — 20/20, 8/8, 9/9, 9/9 and 21/21 nets — that `klt drc --deck gf180mcu` reports `clean` / 0 violations on, and transistor-level `klt lvs` against `design/netlist/*.spice` reads `status: "match"` with `error_count: 0` on every one of them, cited as T1 item `4.analog` (issue #247). What is still missing is the analog DRC **coverage attestation** (#246) only: the **extracted-netlist re-simulation** (#53's analog half) landed on 2026-11-17 under issue #51 — every analog electrical row above carries a post-layout record cited at left, from extractions under `layout/analog/extracted/` (extraction record `verification/records/analog-extraction/records/20261117-011552-45b284d.md`) — **the driver's on the committed re-routed stream (issue #484) and the other six on the klt 0.9.0-era streams**, which the pinned klt is shown to extract byte-identically from the committed streams (`20261206-082500-f234c33`, `20261206-082501-f234c33`; chain heads `20261207-005100-0c9c9ef5` and `20261207-005101-0c9c9ef5`). T1 item `7.analog` still reads `unmet`/`no_evidence`: it takes a `klt pex` report per block and none is citable. The analog **ERC** result (#248) has since landed as a structural claim — graded `met` as T1 item `11.analog`, its envelopes carrying `check_status: not_checked`, so not a clean ERC verdict. The LVS run also compared no poly-resistor dimension (`R` excluded as a `placeholder_value`, `L`/`W`/`A`/`P` as `secondary`), so the DR-0010 trim-length deviation is not covered by it. The earlier states this row described are kept as history, not deleted: the DRC-violating receivers (klayout-tools#1424, cleared by the legal-width plan fix, issue #65), the `differential_driver` `rm1` ingestion error and the `dplus_pullup` blocker (issues #56/#70/#72), the incomplete routing and the `differential_receiver` LVS mismatch of `20261009-203500-7a8e831` all live on in `layout/analog/HISTORY.md` and in the superseded records `20260905-200628-80cb14c`, `20260905-190024-525c67c`, `20260921-130120-223bae5` and `20261113-151132-45afbeea4868`. **The driver rows passed the schematic matrix (issue #96), failed on the extraction of the first routed layout (issue #51) and pass on the extraction of the re-routed layout (issue #484) — each recorded, none relaxed. The driver layout is committed and LVS-matched (issue #252).** §11 requires both halves before signoff. |

**No spec limit was relaxed to produce this table.** The four driver index
rows (§6: rise/fall time, crossover, rise/fall matching, and the full-speed
signal-quality row that aggregates them) failed in the first record,
`20260817-203552-a408cb6`, and pass at 45/45 in `20261015-104027-d109790`
(issue #96). The ratified §6 limits are unchanged; the fix is a re-size of the
output stage and predriver in `design/differential_driver.sch`. The old
record stays as the evidence of the 60/30 µm design.

**Post-layout status of the driver §6 rows.** On the extraction of the
first routed layout (2026-11-17, issue #51) the same four rows **failed** —
rise/fall 27.7–33.0 ns against the 4–20 ns limits at all 45 corners, rise
crossover above 2.0 V at 15 corners and fall crossover below 1.3 V at 14
(`20261117-005434-45b284d`); the root cause was layout, not sizing — the
routing's output-path series resistance, per that extraction record's
bisection. On the extraction of the re-routed layout (2026-12-07, issue #484)
the same four rows **pass at 45/45** (`20261207-010219-330eed6`): rise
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

**Current result** (`20261015-104027-d109790`, supersedes
`20260817-203552-a408cb6`): 45/45 corners pass every §6 row, taken through
`klt sim` on the Spot batch fleet (ngspice-46). Rise 4.09–8.78 ns, fall
4.13–8.76 ns, `t_rise/t_fall` 0.944–1.086, crossover 1.405–1.883 V, overshoot
and undershoot ≤ 1.4 mV in magnitude, no extra zero crossings. Nominal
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

### Differential receiver at 2.5 V common mode (was 30/45 corners; now 45/45)

**Current result** (`20261008-193113-2e9f63e`, supersedes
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

### Jitter — graded

§8.2 limits this row to ±2.0 ns consecutive and ±1.0 ns paired
([DR-0009](../spec/decisions/0009-driver-output-jitter-limit.md)). Record
`20261229-134323-735cb87` grades both over the 45-corner grid on the extracted
driver, at 12 Mbps into 50 pF per line with TXOE enabled. It also requires
the last crossover to coincide with the twelfth (`xings_extra_ps` 0/0), which
all 45 corners meet. The limits are in the cited `klt sim` envelope
(`sim/driver-jitter/corners/20261229-134323-735cb87/klt-sim-report.json`).
The run's two PDK revisions are listed in
`sim/driver-jitter/corners/20261229-134323-735cb87/pdk-provenance.md`.
Record `20261229-111010-57f1618` reported the same jitter maxima but allowed a
±1 ps crossover difference.

- **Consecutive** (deviation of each crossover interval from its bit count):
  2.57–16.38 ps, worst at `fs_27c_2.97v`, limit 2000 ps.
- **Paired** (difference in grid deviation between same-direction
  transitions): 0.17–2.16 ps, worst at `ss_125c_2.97v`, limit 1000 ps.
- **Stimulus.** Crossings 9–12 occur at bit indices 17, 24, 31 and 38 on
  the stimulus grid. The measurement cards count from the first crossing
  (bit index 1), so the corresponding offsets are 16, 23, 30 and 37 bit
  periods. These four transitions give three seven-bit intervals and
  fourteen-bit pairs of both polarities. The immediately preceding record,
  `20261229-111010-57f1618`, already used this twelve-transition stimulus;
  the records before it used an eight-transition pattern whose longest
  interval was six bits.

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

Gate-level PVT timing closure of that logic across the same §8.1 grid is
**not** covered: STA exists at three liberty corners only (see the
netlist-provenance note above). The SDF-annotated gate-level replay exists for
the slow and nominal corners only (`verification/records/post-layout-functional/`
record `20261118-220000-9c307a3`; SDF as exported, 111/111, partial annotation,
a functional rather than a timing check). §8.2 does
not require it, so it is noted here as a known gap rather than claimed.

## Reproducing any row

```bash
python3 sim/run_corners.py --check-env          # ngspice + gf180mcu PDK present?
export KLT_SIM_BACKEND=batch                    # full grids require batch or remote
python3 sim/run_corners.py driver-signal-quality        # mints a new record
python3 sim/run_corners.py dplus-pullup-tolerance
python3 sim/run_corners.py diff-receiver-sensitivity
python3 sim/run_corners.py se-receiver-dp-thresholds
python3 sim/run_corners.py se-receiver-dm-thresholds
python3 sim/run_corners.py driver-jitter
python3 sim/dplus-pullup-tolerance/analyze_fixed_trim.py   # reads recorded logs
```

Each invocation writes a **new** record; nothing above is ever edited in place
(see `sim/README.md`, "Append-only rule").
