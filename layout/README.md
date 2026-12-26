# layout

GDS/OASIS and DRC/LVS evidence for this PHY. Two halves, tracked separately
because they landed at very different maturity (issue #25, T1 checklist item
2).

## Digital

The #586 regeneration uses the #582 RTL and a single P&R run of
`flow/request-usb-utmi-phy-par.json` to produce the committed GDS, DEF and
routed Verilog. The request uses the via-rule spacing for the PDN cuts and
a 14 µm tap pitch. It routes 345 logic instances and 224 taps. The in-flow
15-corner sweep has positive setup and hold slack at the 12 MHz spec clock.
[Flow instructions](../flow/README.md) ·
[P&R record](../verification/records/place-and-route/records/20261226-054917-a284deb5.md)

- The pinned klt 0.9.2 `gf180mcu` deck reports zero violations. A paired
  reroute with the original Metal3 split reproduces 2,624 on-grid and via
  width markers. The T1 claim discloses the deck's layer and rule coverage.
  [DRC record](../verification/records/digital-drc/records/20261226-054917-a284deb5.md) ·
  [T1 coverage](../manifests/README.md#citations--what-is-cited-and-why)
- Gate-level LVS matches for signals and per-instance power connectivity.
  The extracted SPICE is committed so the grader can rehash it. Rewiring
  one gate input causes a mismatch. Supply ERC reports zero findings,
  including the substrate-isolation check.
  [LVS record](../verification/records/digital-lvs/records/20261226-054917-a284deb5.md) ·
  [ERC record](../verification/records/digital-erc/records/20261226-054917-a284deb5.md)
- Extracted SPEF delays attach at three liberty corners. The zero-delay,
  nominal SDF and slow SDF gate replays each pass 116/116. The #582
  gap-zero regression passes 5/5 and fails the two gap-zero cases on the
  pre-fix netlist.
  [Extracted STA](../verification/records/post-layout-pvt/records/20261226-054917-a284deb5.md) ·
  [Gate replays](../verification/README.md) ·
  [Gap-zero comparison](../verification/records/post-layout-functional/records/20261226-055101-af24b54f.md)

The DRC verdict covers the curated deck. The layout is a core-only block
with no IO ring, pad frame or metal density fill. LVS treats standard cells
as black boxes. STA uses an ideal clock and lumped wire capacitance with
the remaining driver-annotation gaps listed in the STA record.

**History.** Until 2026-08-25 this layout was **not** DRC-clean: 153 `Metal1`
space/width violations at standard-cell row gaps, root-caused to
`klt place-and-route`'s v1 scope having no filler-cell / power-rail-stitching
stage, and cross-checked against
[klayout-tools#1028](https://github.com/2AMLogic/klayout-tools/issues/1028).
That record
(`verification/records/digital-drc/records/20260817-202448-0956748.md`) is
superseded, not deleted — it remains the correct account of what a PDN-less
place-and-route produces. The fix was upstream: `klt` 0.3.0 added the optional
`request.power` block (tapcell + `pdngen` + `filler_placement`), which
`flow/request-usb-utmi-phy-par.json` now uses.

## Analog — all five blocks routed (scripted completion), signoff pending

All five analog blocks (`differential_driver`, `differential_receiver`,
`dplus_pullup`, `se_receiver_dm`, `se_receiver_dp` — `design/*.sch` /
`design/netlist/*.spice`) now have a committed, fully routed GDS under
`layout/analog/`: the four receiver/pull-up blocks from issue #251 (child A of
#245) and `differential_driver` from issue #252 (child B), delivered once the
driver re-size (#166/#167) landed. See "Outcome per block" immediately below.
Four of the streams committed today are the klt 0.9.2 regeneration of
2026-11-20 (issue #483); `differential_driver` is the re-routed stream of
issue #484 (see "Differential driver output paths" below). Delivery record
`verification/records/analog-layout/records/20261207-005200-0c9c9ef5.md`
— 5/5 executed, 5/5 fully routed, 5/5 DRC-clean and `--check`
reproducing every committed hash, with the driver's `gds_sha256` moved from
its issue #483 value and the other four unchanged; it supersedes, as dated
history, the klt 0.9.2 delivery `20261120-191504-372cca1d` (issue #483)
and, through the intervening klt 0.9.0-era re-mints (byte-identical
re-deliveries, then source-only provenance-hash refreshes),
`20261116-000742-8dff986` (the #406 re-run on those streams).
The [counted delivery](../verification/records/analog-layout/records/20261222-161617-4651e07e.md)
for #488 supersedes the replay from PR #559. Its per-method counts match
the table below, and its unfiltered `--check` reproduced all five GDS hashes.
The set is cited by T1 item `2.analog` through
`signoff/evidence/inventory-analog-layout.json`, and transistor-level LVS of
all five is cited by T1 item `4.analog` (issue #247) from record
`verification/records/analog-lvs/records/20261207-005002-0c9c9ef5.md` —
the head: re-measured at klt 0.9.2 on the committed streams after the
driver re-route of issue #484 (5/5 `match`, `error_count: 0`, nothing
relaxed; the four untouched blocks' artifacts byte-identical to the previous
head's modulo the scratch-path and timing leaves); it supersedes, as dated
history, `20261202-011329-21a492a7` (issue #518) and
`20261123-033612-661ffac1` (issues #493/#495), then the klt 0.9.2
re-measurement `20261120-191501-372cca1d`, and the klt 0.9.0-era chain
through `20261115-175000-5279711` (the #361 re-run on the regenerated
streams) to the first all-match record `20261113-163000-35e9b6e5ab87`
(#346, which measured the pre-#361 streams).
Supply-connectivity ERC of all five is *recorded* in
`verification/records/analog-erc/records/20261207-005028-0c9c9ef5.md`
(issue #248's check, re-measured at klt 0.9.2 on the re-routed driver and
the four unchanged streams: all five `erc_status: clean`, `findings: 0`,
every negative control still firing, each block paired with an LVS report
on its own bytes). The [ERC replay for the counted delivery](../verification/records/analog-erc/records/20261222-161622-4651e07e.md)
reproduced the archived reports and supersedes the PR #559 replay.
Earlier records include `20261202-012000-7c9721eb`, the #518 re-mint, and
`20261120-191502-372cca1d`, the klt 0.9.2 re-measurement of
issue #483, then `20261116-000746-8dff986`, the #406 re-run on
byte-identical re-delivered streams with the clean verdict unchanged at the
same finer asserted partition, which superseded `20261115-174000-5279711`,
the #361 re-run on the regenerated streams, which superseded
`20261114-003000-db05b5e`, which measured the pre-#361 streams. T1 item
`11.analog` cites one `(erc, lvs)` pair — `differential_driver` — with the
ERC half pinned from `20261207-005028-0c9c9ef5`'s artifacts and the LVS
half from `20261207-005002-0c9c9ef5`'s, because item 11 takes a single
pair, not a list (klayout-tools#5597). See
`manifests/README.md`, "Why this row cites one stream when the partition has
five". DRC of these streams is still unsigned —
issue #246. The dated history of the klt-only
attempt that led here is kept verbatim in
[`analog/HISTORY.md`](analog/HISTORY.md); where it says "not delivered" or
lists 6/21 and 1/8/9/9 routed nets, it describes that run, not the committed
GDS.

### Outcome per block (issues #251, #252)

> **The generator now routes every net itself (issue #539).** klt generates
> and places the devices and is asked to route nothing. The committed streams
> below are still the klt 0.9.2 delivery of the earlier generator, in which
> klt routed some nets, so `gen_analog_layout.py --check` **exits 3 on all
> five blocks** until they are re-delivered with the klt pin move (PR #540).
> To reproduce the committed streams, run `--check` from revision `dfd6947f`.
> At klt 0.9.2 and 0.10.10 the new generator routes all nets of all five
> blocks, DRC-clean and LVS `match`, into scratch directories; see
> [`verification/records/analog-layout/`](../verification/records/analog-layout/records/).
> The table and the track-width notes below describe the committed streams.

| Block | GDS | Nets routed | By klt-plan / scripted | DRC (`klt drc --deck gf180mcu`) |
|---|---|---|---|---|
| `differential_driver` | `layout/analog/differential_driver.gds` | 20/20 | 4 / 16 (2 / 18 before issue #484) | **clean** (0) |
| `differential_receiver` | `layout/analog/differential_receiver.gds` | 8/8 | 0 / 8 | **clean** (0) |
| `se_receiver_dm` | `layout/analog/se_receiver_dm.gds` | 9/9 | 0 / 9 | **clean** (0) |
| `se_receiver_dp` | `layout/analog/se_receiver_dp.gds` | 9/9 | 0 / 9 | **clean** (0) |
| `dplus_pullup` | `layout/analog/dplus_pullup.gds` | 21/21 | 6 / 15 | **clean** (0), lengths snapped by klt 0.9.0 `res_array` and equal to DR-0010 (was 75 violations) |

The three receivers read 0 by the klt plan path because issue #346 gave their
`VDD` net a body tie, which moves it into the scripted pass. The driver's
split moved from 2 / 18 to 4 / 16 with issue #484's re-ordered row (klt's
own router completes the `TXDP` and `TXDM` gate nets beside their logic);
no other count in this table moved.

`layout/analog/provenance.json` carries, per block, `gds_sha256`,
`netlist_sha256`, `plan_sha256`, `klt_version`, `regeneration_command`,
`routing_method`, `body_tie_nets`, `pin_labels` and the DRC result.
New deliveries write both measured counts in `routing_method`, including
zeros (for example, `{"klt-plan": 0, "scripted": 8}`). The inventory checks
their sum against `net_count`. It also reads historical single-method strings
such as `"scripted"`, assigning the recorded total to that method. A partial
delivery preserves the entries for blocks it did not regenerate.
`scripts/gen_analog_layout.py --check` regenerates every block into a
scratch directory and compares each `gds_sha256` (and the netlist and plan
hashes) against that sidecar; GDS output is written without timestamps so the
hashes reproduce.

> **`--check` reproduces all five committed streams (measured 2026-11-13,
> issue #335).** It did not until then: `dplus_pullup` regenerated stably to
> `3729bd19…` against the committed `c4080adb…` while every pinned input
> (plan, netlist, klt 0.9.0, PDK `c6d73a35`) hashed as recorded, and klayout
> version (0.30.12 vs 0.30.13) and Python version (3.12.3 vs 3.12.15) were
> each eliminated. The cause was **process-shared state, not any pinned
> input**: the generator executed all five plans in one Python process, and
> klt's layout-plan executor emits a plan's device-cell records in an order
> that depends on which plans ran *earlier in that process*. `dplus_pullup`
> reproduced under exactly one block selection — the one that wrote it — and
> stopped reproducing at `6b6483e`, when `differential_driver` began
> executing ahead of it. Measured against klt's executor directly, with none
> of this repo's generator involved, so the leaked state is klt's and not
> this script's: filed as `2AMLogic/klayout-tools#5499`.
>
> The generator now runs **one process per plan**, so a block's stream is a
> function of its own inputs and not of which blocks were selected or in what
> order. `dplus_pullup` was re-delivered from an isolated run as
> `3729bd19…`, which is **geometrically identical** to the `c4080adb…` it
> supersedes — `klt diff` exits 0 with `equivalent: true`,
> `stream_identical: false` and one shared `canonical_hash`; independently,
> 49 cells in both, equal cell bounding boxes, zero XOR area on all 15
> layers, the same 2713 element blocks, with 18 cells differing only in
> emission order — and DRC-clean (0 violations). **No geometry changed**, and
> no other committed stream was touched. CI was unaffected throughout:
> `scripts/check_analog_provenance.py` re-hashes committed files and does not
> regenerate. Records:
> `verification/records/analog-layout/records/20261113-134500-7233150d73ec.md`,
> superseding `20261113-133000-f26c7be72693.md` (which reported the finding
> with its cause still unknown) for the `dplus_pullup` hash. The earlier tool
> gap filed from this diagnosis — no `klt` verb compares two streams for
> *geometric* equivalence — was closed as already provided by `klt diff`
> (`2AMLogic/klayout-tools#5489`).

### Extracted netlists (2026-11-17, issue #51; driver re-extracted 2026-12-07, issue #484)

**The netlists under `layout/analog/extracted/` are the pinned klt's
extraction of the streams committed today, byte for byte** (see
`verification/records/analog-extraction/records/20261207-005100-0c9c9ef5.md`
for `differential_driver`, `dplus_pullup`, `se_receiver_dm` and
`se_receiver_dp`, and the [counted-delivery extraction recheck](../verification/records/analog-extraction/records/20261222-161628-4651e07e.md)
for `differential_receiver`). The `differential_driver` pair is
new with issue #484 — an extraction of the re-routed stream — and the three
driver `sim/` records were re-run on it, as was the shared-pad-bus record on
the regenerated composite (`layout/analog/extracted/shared_pad_dut_extracted.spice`,
`20261207-014325-684912b`); the other four blocks' netlists and
records are those of the 2026-11-17 run (issue #51), whose klt 0.9.0-era
streams the pinned klt is shown to extract identically and `klt diff` shows
are shape-equivalent to the committed streams. T1 item `7.analog` still
reads `unmet`/`no_evidence` in `manifests/t1-signoff-report.json`: it takes
a `klt pex` report per block, and none is citable.

`layout/analog/extracted/` holds a parasitic-annotated extraction of every
analog block (`klt extract --parasitics`, klt 0.9.0 for the four blocks of
issue #51 and klt 0.9.2 for the driver, deck `gf180mcu`),
each as written plus a **port-reordered twin**: klt's `.SUBCKT` port order
differs from `design/netlist/`'s, and every `sim/` testbench instantiates
the DUT positionally, so the as-written file either errors the harness leg
or returns confidently wrong numbers (e.g. `dplus_pullup` "measures" a
5.8e59 Ω pull-up). The twin differs from the as-written file in that one
`.SUBCKT` line only. Extraction integrity is clean on all five blocks (0
findings, 0 open nets); the four-block extraction is recorded in
`verification/records/analog-extraction/records/20261117-011552-45b284d.md`
(`differential_receiver`'s earlier probe:
`20261115-180500-5279711.md`), and
`layout/analog/extracted/shared_pad_dut_extracted.spice` is the composite
post-layout DUT for the shared-pad-bus testbench, mirroring the schematic
composite. `receivers_dut_extracted.spice` is the same kind of
composite for the receiver-skew bench: the three receiver cells only
(issue #573; a unit test pins it to the committed extractions). Every analog
`sim/` row was re-run at the full 45-corner matrix
on these netlists (issue #51): the receiver and pull-up rows pass at the
unchanged limits, and the driver §6 rows **failed post-layout on that
routing** — 27.7–33.0 ns edges against the 4–20 ns limits, crossover outside
1.3–2.0 V at 29/45 corners — root-caused by netlist bisection (same record)
to the measured
routing's output-path Metal1 series resistance: the star-hub arm feeding
the `rm1` series resistor on `DP_OUTINT` alone is 211 Ω (~0.5 mm of
minimum-width Metal1 between the output stage and the resistor), ~250 Ω
added in series into the 50 pF test load. An LVS-level extraction of the
same stream reproduces the schematic timing, so the devices are not the
cause. That was the routing issue #484 replaced; see "Differential driver
output paths" below.

CI (`scripts/check_analog_provenance.py`, via `npm run lint`) re-hashes the committed GDS, netlist and plan against the sidecar offline, with no PDK; `--check` stays the full regeneration test. A net counts as routed only when a flat conductivity
extraction over metal1/via1/metal2/via2/metal3 puts all of its pins in one
component that no other net's pin shares, and as a cross-check KLayout's own
`LayoutToNetlist` finds exactly one wired net per plan net (20/8/9/9/21). Negative controls
(one track's vias deleted; an extra metal-2 bridge) were seen to be reported as an open and a
short respectively.

**klt limit hit, with the run.** With the klt of the first delivery (`7ee09483`,
0.7.1.dev1743 — the pin these counts were measured under, 2026-10-27)
the plan path routes `dplus_pullup` 6/21 and the three receivers 1/8, 1/9, 1/9 —
the same counts as the 2026-09-21 run — and rejects every other leg with
"backbone ... crosses N um of block 'X''s interior on the side *away* from its own
pin" (issue #1895 protection), even with `routing.cross_block_layer_role`
set to `metal2` (tried on `differential_receiver`: IBIASN and LOADDIODE then route, the
other five still do not). This is the multi-net layer/track-assignment gap
recorded as `2AMLogic/klayout-tools#1962` (open). The pin has moved twice since
that run: to klt 0.8.0 on 2026-10-27 (`f10baec`), under which all four GDS were
recorded as reproducing (`fdff78c`), and to klt 0.9.0 on 2026-11-06 (issue #263,
`102faa6`), which regenerated all four streams under new hashes — and to klt
0.9.2 on 2026-11-20 (issue #483), which again moved every stream's bytes with
the engine held at 0.30.12 (same class of klt-version byte-instability as the
0.9.0 move; DRC/LVS/ERC/resistor-dims re-measured green on the new bytes) — so
the streams committed today are the 0.9.2 ones, and `layout/analog/provenance.json`
records the klt each was written by. The remaining nets are
completed by scripted routes in `scripts/gen_analog_layout.py`:

- every plan places one row of tall vertical devices, so gate pins (a metal-1 pad
  on top) escape **up** and everything else (full-height source/drain strips,
  resistor heads) escapes **down**; each pin gets a via1 on its own metal-1 and a
  0.28 um metal-2 stub, and each net a metal-3 track (0.70 um pitch, never shared)
  above or below the row;
- a net with both kinds is joined by one metal-2 corridor in a gap between two
  devices (gate and source/drain stubs of one device are 0.43 um apart, closer
  than metal-2 spacing, so they never share a side);
- no device is moved or re-sized. klt 0.9.0 places top-level instance origins on
  the 0.005 um manufacturing grid (`2AMLogic/klayout-tools#4202`, PR #4244); the
  generator asserts this and fails the run, naming the instance, if an origin is
  off-grid. (History: at the 2026-10-27 run, on a pre-fix klt, 7 `dplus_pullup`
  instances had to be snapped; every run at the 0.9.0 pin reports 0.)

**How `dplus_pullup` became DRC-clean (DR-0010).** At klt `7ee09483`
(0.7.1.dev1743), the pin at the 2026-10-27 run, a bare `dplus_pullup` plan run
had **2583** violations, almost all `*.ongrid.1` on every
device placed to the right of the first fractional-width resistor. The (since removed) origin snap
removes all of those; 75 remained *inside* the five `res_array` cells for
`r_seg0`–`r_seg4`, whose netlist lengths (0.343, 0.686, 1.371, 2.743, 5.486 um)
are not on the grid. Both gaps are filed as `2AMLogic/klayout-tools#4202` (group
origins not snapped) and `#4203` (`res_array` sub-grid lengths). The operator
ruled on 2026-10-30 (issue #251) to set the no-re-sizing rule aside for these five
resistors only: `spec/decisions/0010-dplus-pullup-trim-resistor-grid-snap.md`
gives each an on-grid drawn length (0.420, 0.685, 1.370, 2.745, 5.485 um; XR0 is
lengthened because 0.345 um fails `pplus.width.1`/`sab.width.1`), set as
`params.length_um` in `layout/analog/plans/dplus_pullup.json`. **Update, issue
#263 (2026-11-06):** klt 0.9.0 ships klayout-tools#4666, so the plan no longer
carries any `length_um`: the generator snaps the netlist lengths itself
(`r_seg0` also sets `short_length: "lengthen"`) and its realised lengths equal the
DR-0010 table. The layout still differs from `design/netlist/dplus_pullup.spice` on
those five lengths (the generator reports each as a deviation); the
pull-up was re-simulated on the snapped lengths over the 45-corner matrix (PASS,
worst per-corner error 2.44 %, fixed-trim 2.55 %, limit 5 %). The `res_array`
snapping gap was `2AMLogic/klayout-tools#4666`. No violation was ever in the routing or in the placement of
any other device. Run record: `verification/records/analog-layout/records/20261106-120000-ef841f90e933.md`
(previous: `20261030-213500-7134cc091abf.md`).

**Bodies are tied, and the pins are the schematic's (issue #346).** The two
paragraphs above describe the plan path, and the plan path alone still wires
device terminals only: `klt`'s layout-plan executor derives connectivity from
source/drain/gate terminals and deliberately drops the bulk terminal, so the
guard-ring / body-tie metal-1 pads each generator draws are in no plan net.
That is a tool gap (`2AMLogic/klayout-tools#5546`), and until it closes
`scripts/gen_analog_layout.py` completes the tie itself, in the same post-plan
pass as the scripted routes: it reads the plan's own netlist digest, and for
each device group ties the group's body net through **every** contacted
`TAP_PAD` port `mos_array` reports for it — substrate pads on the nfet
groups and n-well pads on the pfet groups alike — then straps the group's
pads together in metal-1 so each drawn pad reaches the net the schematic
puts that body on (the strap draws each leg only where it clears klt's own
routes and every other group's device metal by the metal-1 spacing rule; a
pad the strap cannot carry keeps its own escape stub, and same-net stubs
within one via width of a kept stub's column ride that stub's via-2). The
same pass re-labels
the top cell so its named nets are **exactly** the reference `.subckt` ports;
what klt leaves behind is one label per net its router drew a leg for, which is
neither the port set nor a subset of it.

### Differential driver output paths (issue #484)

The driver's §6 rise/fall and crossover rows failed post-layout on the first
routed stream because the output path's series resistance was the
routing's: the two 800 µm `rm1` series resistors sat at the far right end of
a 1831 µm single row, their wired heads about 867 µm (`DP`) and 1642 µm
(`DM`) past the output banks, and `DP_OUTINT` / `DM_OUTINT`, which klt's
router left unrouted, were completed by the scripted pass as minimum-width
0.28 µm tracks about 0.98 mm and 1.76 mm long. The committed driver stream is the re-route
that closed it (delivery `20261207-005200-0c9c9ef5`; extraction
`20261207-005100-0c9c9ef5`; 45-corner records
`sim/driver-{signal-quality,jitter,disabled-leakage}/records/20261207-010219-330eed6.md`).
Three changes in `layout/analog/plans/differential_driver.json` and one in
the scripted router:

- **Placement.** Each series resistor leaves the device row for a row of its
  own beneath it (`rows[0]`, `rows[1]`), abutted 0.8 µm from the boundary
  between its output's NMOS and PMOS banks, with its 800.92 µm bar running
  left — so the wired head sits between the banks it feeds. The device row
  is re-ordered mirror-symmetrically: DM logic | DP output cluster (NMOS
  bank, PMOS bank) | DM output cluster (PMOS bank, NMOS bank) | DP logic |
  the four slew resistors. No device is re-sized.
- **Track width.** `routing.nets` declares `width_um: 3.0` for `DP_OUTINT`
  and `DM_OUTINT` — the per-net routing hint klt 0.9.2 ships
  (klayout-tools#5094). klt's own router leaves both nets unrouted, so the
  scripted pass honours it: a declared-width net is drawn first, on a
  metal-3 track of that width one channel margin under the row most of its
  pins leave from, and the two output tracks — x-disjoint, each in its own
  cluster — share that row. Stubs stay at the 0.28 µm minimum. A plan that
  declares no width routes exactly as before, which is why the other four
  streams reproduce byte for byte; `layout/analog/provenance.json` records
  the widths a stream drew (`scripted_track_widths_um`).

**Resistance budget.** `klt extract --parasitics` writes one lumped star per
net (klayout-tools#592): a net's wire resistance, summed as if in series
over every conductor fragment, is split across its terminals by each
terminal's *device-centre* distance from the net's terminal centroid. Two
consequences bound what a re-route can show in that model. The eight
0.42 µm drain strips of the output devices are counted as if in series, so
each `*_OUTINT` net carries 94.677 Ω of metal-1 before any wire is added —
the floor. And the `rm1` bar's centre is 400 µm from its wired head, so the
head's arm is a placement-weighted share of the net total, not a
measurement of the wired path. The arms are nevertheless the resistance the
post-layout simulations see, so they are the budget's unit. In ohm, from the
extracted netlists' own `R` cards (previous stream -> committed stream):

| quantity | previous | committed | budget |
|---|---|---|---|
| `DP_OUTINT` arm feeding the `rm1` head | 211.129 | 51.064 | <= 60 |
| `DM_OUTINT` arm feeding the `rm1` head | 337.523 | 48.104 | <= 60 |
| `DP` / `DM` pad-side arms | 0.412 / 0.412 | 0.412 / 0.412 | <= 1 each |
| output NMOS drain arms (4), parallel, `DP` / `DM` | 12.005 / 14.100 | 1.178 / 1.886 | — |
| output PMOS drain arms (4), parallel, `DP` / `DM` | 2.142 / 7.054 | 2.062 / 1.209 | — |
| output NMOS `VSS` source arms (4), parallel, `DP` / `DM` | 1.689 / 0.642 | 2.387 / 0.656 | — |
| output PMOS `VDD` source arms (4), parallel, `DP` / `DM` | 3.356 / 6.813 | 3.025 / 2.586 | — |
| rise-minus-fall path balance, `DP` / `DM` | -8.197 / -0.876 | +1.522 / +1.253 | abs <= 3 |
| `DP`-to-`DM` head-arm mismatch | 126.4 | 3.0 | <= 5 |

The rise-minus-fall path balance is the PMOS drain arms in parallel plus
the `VDD` source arms in parallel, less the NMOS drain arms in parallel
plus the `VSS` source arms in parallel. The budget follows the ratified
limits at the corners that bind. For the head arms: between this issue's
first placement (80.0 Ω / 74.7 Ω, 18.27 ns rising at `ss_125c_2.97v`) and
the committed one the rise at that corner moved by about 0.12 ns per ohm of
head arm, so 60 Ω keeps more than 4 ns under the 20 ns ceiling. For the
balance: a pull-up-minus-pull-down path imbalance biases the rise/fall
ratio at the skewed process corners and the crossover at the supply
extremes — this issue's first placement sat at +6.5 Ω / +10.8 Ω and brought
the ratio within 0.021 of its 1.10 bound at `fs_-40c_2.97v`, where the
committed stream has 0.048 to spare. For the mismatch: it splits the two
crossover readings apart, so it is held to 5 Ω.

**What the stream measures** (records above, 45/45 corners each): rise
10.11–14.69 ns and fall 9.92–14.52 ns against 4–20 ns; rise crossover
1.414–1.817 V and fall crossover 1.449–1.852 V against 1.3–2.0 V; rise/fall
ratio 0.984–1.052 against 0.90–1.10; no extra zero crossing. The thinnest
margins are at the skewed corners and the supply extremes: the ratio comes
within 0.048 of its bound at `fs_-40c_2.97v`, the crossover within 0.114 V
of its floor there and within 0.148 V of its ceiling at `sf_125c_3.63v`.

**The wired path itself** is geometry, read off the committed stream: from
each output drain, one via-1, a 2.28 µm by 0.28 µm metal-2 stub, one via-2,
then at most 20.1 µm of 3.0 µm metal-3 to the resistor head — about 1.3 Ω
of metal per device at the deck's 0.09 Ω/square before the vias; that is the
**drain-side branch** only, and eight such branches feed the head in parallel.
The **shared descent** from the metal-3 track to the resistor head is in
series with all of them: a 0.28 µm metal-2 leg between via-2 (y = 7.53 µm)
and via-1 (DP: y = 0.30 µm at x = 65.07, 7.23 µm long; DM: y = 4.30 µm at
x = 110.99, 3.23 µm long), plus one via-2 and one via-1 at each head. The
farthest drain via-2 is 20.55 µm horizontally from the head via-2 on both
tracks. Record `20261207-063000-4ddf787e` supersedes the extraction record's
physical-path paragraph. The star's 51 Ω / 48 Ω is the model's
number, quoted as such; neither figure is a wire resistance. The physical
verification of this stream is in the sibling records of the same change:
DRC `20261207-015600-bd717d07` (clean, the coverage blocks quoted, the
same checked and inapplicable rule sets as before), LVS
`20261207-005002-0c9c9ef5`, ERC
`20261207-005028-0c9c9ef5`, resistor dimensions `20261207-005030-0c9c9ef5`.

**LVS has now been run on all five committed streams and all five match** —
record `verification/records/analog-lvs/records/20261207-005002-0c9c9ef5.md`
(the head: re-measured at klt 0.9.2 on the committed streams after the
driver re-route of issue #484, nothing relaxed), which supersedes, as dated
history, `20261202-011329-21a492a7` (issue #518) and
`20261123-033612-661ffac1` (issues #493/#495), then
`20261120-191501-372cca1d` (the klt 0.9.2 re-measurement of issue #483) and
the klt 0.9.0-era chain through `20261115-175000-5279711` (issue #361's
re-run on the regenerated streams) to the first all-match record
`20261113-163000-35e9b6e5ab87.md` (issue #346), which in turn superseded the
five-mismatch measurement of `20261113-151132-45afbeea4868.md` (issue #345).
`body_verification.status`
reads `verified` on every block, `vsubs` appears in none of the five extracted
netlists, and the layout pin set equals the reference port set on every block.
The [counted delivery for #488](../verification/records/analog-layout/records/20261222-161617-4651e07e.md)
measured all five blocks fully routed and DRC-clean and reproduced their GDS
hashes. The driver re-route of issue #484 (`20261207-005200-0c9c9ef5`)
superseded the klt 0.9.2 delivery of issue #483 (`20261120-191504-372cca1d`).
The klt 0.9.0-era chain starts here with
`20261116-000742-8dff986.md` (the #406 re-run, every stream byte-identical
to its predecessor), which superseded
`20261115-175500-5279711.md` (the #361 re-measurement on the regenerated
streams, every device cell unchanged), which superseded the first 5/5
measurement `20261113-162700-35e9b6e5ab87.md` (the pre-#361 streams).
The earlier `differential_receiver` LVS mismatch (`20261009-203500-7a8e831`)
is history: that stream no longer exists in the tree.

**What the match does not say.** The compare paired the poly resistors on
topology alone — their `R` is a `subckt-call` placeholder and `L`/`W`/`A`/`P`
are KLayout-secondary, so none was compared — so it verifies no resistor
dimension, including the DR-0010 deviation above. Drawn resistor dimensions
are now checked separately, outside LVS:
`scripts/check_analog_resistor_dims.py` reads every resistor's drawn `L`/`W`
off the GDS marker layer, compares it exactly against the netlist
`r_length`/`r_width`, and allows only the five DR-0010 trim segments — its
per-resistor record is
`verification/records/analog-resistor-dims/` (issue #370). MOS `L`/`W` *were*
compared
and agreed. Extracted re-simulation has since landed on the committed
streams (2026-11-17, issue #51, for the four receivers and the pull-up; the
driver's three `sim/` records were re-run on the re-routed stream's
extraction on 2026-12-07, issue #484 — its §6 rows pass post-layout; see
"Extracted netlists" and "Differential driver output paths" below), but
nothing here is an IR-drop or latch-up-margin claim about the tie geometry.
Supply-connectivity ERC has since been run and cited separately (#248, item
`11.analog`) — since issue #361 the record measures a strictly stronger
verdict, re-measured unchanged at klt 0.9.2 on the committed streams (issue
#483) after the #406 re-run on byte-identical re-delivered streams: **every**
drawn body-tie pad (84 / 28 / 24 / 28 / 28 substrate pads per stream, and
the n-well pads beside them)
reaches ground through metal — the generator straps each group's pads — and
the asserted substrate partition moved to pad granularity (`CLUSTER_GAP_UM`
0.7 µm, 51 / 18 / 18 / 18 / 18 polygons, zero `erc.missing_tie`). See
`verification/records/analog-erc/records/20261207-005028-0c9c9ef5.md` for
what that verdict does and does not establish.
Metal-3 is used for the first time in this repo; nothing yet checks it beyond the
deck's `metal3.*` and `via2.*` rules.

### Current state in one paragraph

Plans, routing, and signed-off layout are three different things here. All
five blocks have a committed **plan** (`layout/analog/plans/*.json`), and four
of them — `differential_receiver`, `se_receiver_dm`, `se_receiver_dp` and
`dplus_pullup` — now also have a **committed GDS** under `layout/analog/`
(issue #251): each is fully routed (8/8, 9/9, 9/9 and 21/21 nets) and
DRC-clean (0 violations) at the `gf180mcu` deck under the pinned klt 0.9.2.
Those nets are completed by two paths, as the table under "Outcome for the
four child-A blocks" above and `layout/analog/provenance.json` record per
block: the klt plan path routes 0, 0, 0 and 6 of them, and scripted routes in
`scripts/gen_analog_layout.py` complete the remaining 8, 9, 9 and 15.
`differential_driver` now has a **committed stream** too (issue #252,
re-routed by issue #484): its plan executes 40 device groups for the 40
netlist devices and all **20 of its 20** nets are routed — the plan path
routes 4 and scripted routes in `scripts/gen_analog_layout.py` complete the
remaining 16 — DRC-clean at the `gf180mcu` deck, committed-stream top-cell
extent 967.5 x 100.9 um (klayout `dbbox()`); run record
`verification/records/analog-layout/records/20261207-005200-0c9c9ef5.md`,
the delivery of the driver re-route of issue
#484: 5/5 executed, fully routed and DRC-clean and `--check` reproducing
every committed hash, the driver's moved from its issue #483 value; it
supersedes the klt 0.9.2 delivery of issue #483
(`20261120-191504-372cca1d.md`), which superseded, through the intervening
klt 0.9.0-era re-mints (byte-identical re-deliveries, then source-only
provenance-hash refreshes),
`20261116-000742-8dff986.md` (the #406 re-run, every stream byte-identical
to its predecessor), which superseded
`20261115-175500-5279711.md` (the #361 re-measurement on the regenerated
streams), which superseded `20261113-162700-35e9b6e5ab87.md` (the first
5/5 measurement, on the pre-#361 streams) — and the lineage runs back
through
`20261113-134500-7233150d73ec.md` and `20261113-133000-f26c7be72693.md` to the
2-of-20 measurement of `20261113-090000-4f79d854e7b4.md`; each date's three
sibling records are source-only provenance-hash refreshes, not measurements).
The driver does ingest now — the "cannot be ingested" wording in the early
columns of the per-run table in `analog/HISTORY.md` is history. There is still
**no signoff-ready analog layout**, but the LVS gap is now closed rather than
merely measured: `scripts/analog_lvs.py` runs transistor-level LVS on **all
five** committed streams against `design/netlist/<block>.spice`, and **all
five match** — record
`verification/records/analog-lvs/records/20261207-005002-0c9c9ef5.md`
(the head, klt 0.9.2: re-measured on the committed streams after the driver
re-route of issue #484, nothing relaxed), which supersedes, as dated
history, `20261202-011329-21a492a7` and `20261123-033612-661ffac1` (issues
#493/#495), `20261120-191501-372cca1d` (issue #483), and the klt 0.9.0-era
chain through `20261115-175000-5279711` (issue #361's
re-run on the regenerated streams) to the first all-match record
`20261113-163000-35e9b6e5ab87.md` (issue #346), which superseded the
five-mismatch measurement of `20261113-151132-45afbeea4868.md` (issue #345).
Every device, net and pin
pairs on every block (40/40, 11/11, 78/78, 13/13, 13/13 devices), `error_count`
is 0, and nothing was relaxed to get there — no `ignore_mos_bulk`, no
parameter tolerance, no flattening. The three causes the first all-match record named are
each gone: PMOS bodies sit on the supply the schematic names, the substrate is
tied to a drawn `VSS` (`vsubs` appears in no extracted netlist), and the
labelled port set is the schematic's. The earlier
`verification/records/analog-layout/records/20261009-203500-7a8e831.md`
(issue #103) is superseded: its verdict still holds for the stream it pinned,
but its 1-of-8 routing and 31-vs-10 net counts describe that 2026-10-09
plan-path-only `differential_receiver` geometry, not the committed stream.
What is still missing is electrical: LVS compared no resistor dimension (see
"What the match does not say" above;
drawn resistor dimensions are since checked by
`scripts/check_analog_resistor_dims.py`, recorded in
`verification/records/analog-resistor-dims/`, but that is a drawn-geometry
check, not an electrical one). The extracted-netlist gap has since been
closed on the committed streams: the pinned klt reproduces every committed
extraction byte for byte, and every analog `sim/` row has a post-layout
record on the committed bytes — the receiver and pull-up rows from
2026-11-17 (issue #51), the driver's three rows from 2026-12-07 (issue #484,
on the re-routed stream, §6 rows passing) — while T1 item `7.analog` still
reads `unmet`/`no_evidence` because it takes a `klt pex` report — see
"Extracted netlists" below.
Supply-connectivity ERC of all five streams landed with issue #248 and is
recorded in `20261207-005028-0c9c9ef5` — re-measured at klt 0.9.2 on the
re-routed driver and the four unchanged streams with the clean verdict
unchanged at the finer asserted partition; its dated history runs through
`20261202-012000-7c9721eb` (issue #518), `20261120-191502-372cca1d` (issue
#483) and the klt 0.9.0-era chain through
`20261116-000746-8dff986` (the #406 re-run on byte-identical re-delivered
streams) and `20261115-174000-5279711` (the #361 re-run on the regenerated
streams) back to `20261114-003000-db05b5e`, which measured the pre-#361
streams — with T1 item `11.analog` citing one `(erc, lvs)` pair
(`differential_driver`, ERC half pinned from `20261207-005028-0c9c9ef5`'s
artifacts, LVS half from `20261207-005002-0c9c9ef5`'s) rather than
all five; DRC signoff
of the committed streams is still issue #246. The match is cited as T1 item `4.analog` (issue #247): all five
envelopes of record `20261207-005002-0c9c9ef5` — the head, re-measured at
klt 0.9.2 after the driver re-route; the earlier klt 0.9.2 records
`20261202-011329-21a492a7`, `20261123-033612-661ffac1` and
`20261120-191501-372cca1d` and the klt 0.9.0-era chain through
`20261115-175000-5279711` to the first all-match record
`20261113-163000-35e9b6e5ab87` stand as dated history — are pinned in
`manifests/gf180-usb2-phy.json`, the frozen report grades the row `met`, and
`manifests/README.md` carries the per-block counts and what the match does not
cover. The
per-run table in `analog/HISTORY.md` is dated history.

### Dated history

The narrative of the klt-only routing attempt that led here — "What was
attempted", "What actually happened", "Why nothing routed — root causes, not
guesses", "Friction filed", and "What would have to be true to deliver analog
layout" — is kept verbatim in [`analog/HISTORY.md`](analog/HISTORY.md). Read it
for how this block got here, not for what the tree contains.

## Regenerating

Both halves need `scripts/setup-env.sh`'s environment (venv + pinned `klt` +
gf180mcu PDK) — see `docs/environment-setup.md`.

```bash
./scripts/setup-env.sh
source .venv/bin/activate

# --- digital: synthesis -> place-and-route -> routed GDS (layout/digital/)
ln -sf "$(pwd)/scripts/openroad-docker.sh" .venv/bin/openroad   # if no native openroad
PDK=gf180mcuD klt synthesize flow/request-usb-utmi-phy-synth.json --format json
cp flow/.klt/synthesize/run-*/usb_utmi_phy_synth.v flow/.klt/synthesize/usb_utmi_phy_synth.v   # the P&R request names this path
PDK=gf180mcuD klt place-and-route flow/request-usb-utmi-phy-par.json --format json
cp flow/.klt/place-and-route/usb_utmi_phy.gds layout/digital/usb_utmi_phy.gds
cp flow/.klt/place-and-route/usb_utmi_phy.def layout/digital/usb_utmi_phy.def
cp flow/.klt/place-and-route/usb_utmi_phy.v   layout/digital/usb_utmi_phy_routed.v

# --- digital signoff: DRC, then gate-level LVS (+ its negative control)
PDK=gf180mcuD klt drc layout/digital/usb_utmi_phy.gds \
    --deck gf180mcu --top usb_utmi_phy --format json
PDK=gf180mcuD python3 scripts/digital_lvs.py
PDK=gf180mcuD python3 scripts/digital_lvs.py --negative-control
klt erc layout/digital/usb_utmi_phy.gds layout/digital/erc-supply-spec.json \
    --top usb_utmi_phy --format json   # T1 item 11; exit 4 = antenna half not_checked, expected

# --- analog: execute the committed layout plans, complete the routing, DRC each result
PDK_ROOT=$HOME/.volare .venv/bin/python scripts/gen_analog_layout.py            # text report
PDK_ROOT=$HOME/.volare .venv/bin/python scripts/gen_analog_layout.py --format json
PDK_ROOT=$HOME/.volare .venv/bin/python scripts/gen_analog_layout.py --deliver   # rewrite layout/analog/*.gds + provenance.json
PDK_ROOT=$HOME/.volare .venv/bin/python scripts/gen_analog_layout.py --check     # reproduce every gds_sha256 in a scratch dir

# --- analog signoff: transistor-level LVS of every committed stream (all five
#     match today -- the harness exits 0; a non-zero exit is a real mismatch
#     or a harness failure; see verification/records/analog-lvs/)
PDK=gf180mcuD python3 scripts/analog_lvs.py
PDK=gf180mcuD python3 scripts/analog_lvs.py --blocks differential_receiver   # one block

# --- analog signoff: supply-connectivity ERC of every committed stream, plus
#     the per-stream negative control and the LVS supply-pairing re-read
#     (T1 item 11.analog; each klt erc process exits 4 -- antenna half
#     not_checked -- while the harness itself exits 0)
PDK=gf180mcuD python3 scripts/analog_erc.py
PDK=gf180mcuD python3 scripts/analog_erc.py --regen-specs   # rewrite the well_boxes
PDK=gf180mcuD python3 scripts/analog_erc.py --gap-scan 1.0,1.1,1.2   # granularity sensitivity
```

`scripts/analog_lvs.py` discovers its blocks from `layout/analog/*.gds` (never
a hard-coded list), compares each against `design/netlist/<block>.spice` with
`klt lvs` (inline extraction, `form: "subckt-call"`, `keep_extracted` so the
compare's own layout-side netlist is written out), and writes its artifacts to
a scratch directory outside the repository (a fresh
`<tempdir>/gf180-usb2-phy/analog-lvs-*` dir per run by default, so concurrent
runs on one host never share a work dir; `--out-dir` to pin it — issues #493
and #495). It **exits 0 only when every
block reads `status: "match"`**; a block whose reference netlist is missing fails
loudly rather than being skipped. Frozen evidence lives under
`verification/records/analog-lvs/`. `scripts/test_analog_lvs.py` is its
self-test and needs neither klt nor the PDK.

`scripts/analog_erc.py` discovers its blocks the same way and runs `klt erc`
against each stream's own committed
`layout/analog/erc-supply-spec-<block>.json` (one spec per stream: the supply
names differ — `dplus_pullup` runs off `VPU_REG` — and the substrate
assertion is per-stream geometry). It does four things beyond the run itself:
it **re-derives each spec's `well_boxes` from the GDS and refuses to proceed
if a committed spec has drifted** (`--regen-specs` to rewrite on purpose); it
runs a **deliberately-wrong twin spec** per stream, which must report
`erc.missing_tie` on every asserted polygon and `erc.unconnected_net` on a
supply the layout never labels; it **re-reads the committed `analog-lvs`
reports** and gates on both supplies being paired, since that is item 11's
other half; and it **counts the body-tie pads `klt erc` cannot see** — how
many drawn pads are contacted, and how many of those reach ground through
metal rather than through the substrate. Artifacts go to `layout/analog/erc/`
(gitignored scratch); frozen evidence lives under
`verification/records/analog-erc/`; the field-by-field spec rationale and the
rejected alternatives are in `layout/analog/erc-supply-spec.notes.md`. It
**exits 0 only when every stream passes every gate**, including the controls.
`scripts/test_analog_erc.py` is its self-test, needs neither klt nor the PDK,
and runs in `npm run lint`.

`scripts/gen_analog_layout.py` writes each block's klt result
(`<block>.klt.gds`), the routed GDS, its raw Phase C response JSON, and a
combined `analog-layout-report.json` under `layout/analog/out/` (gitignored
scratch), and prints one verdict line per block; A plan may declare `routing.nets[<net>].width_um` for a net klt's own
router leaves unrouted; the scripted pass then draws that net first, on a
metal-3 track of that width under the device row (issue #484 — the driver's
`DP_OUTINT` and `DM_OUTINT`, 3.0 µm). For each selected plan under
`layout/analog/plans/`, `--deliver` copies the final GDS to `layout/analog/`
if it has at least one net, all nets are connected, and there are no shorts.
It records the DRC result in `provenance.json` even when there are violations.
With `--blocks <name>`, it preserves the other blocks' provenance entries.

A run with more than one plan executes **each plan in its own child
interpreter** and merges the per-block results (issue #335), so no block's stream can depend on a
sibling; a lone plan already owns its interpreter and runs in-process. Its exit
code is about *the run*, never about the quality of the
layout: `0` means every plan executed (with `--check`: and every hash
reproduced), `1` means the run itself failed (no klt, no PDK, an isolated
per-block run that reported nothing, an unexpected exception), `3` means
`--check` found a mismatch. Read the report for the
verdict — a full run now ends `analog layout DELIVERED`, every plan having
executed, routed fully and come back DRC-clean.

As of issue #72 every one of the five analog blocks executes from a
committed plan (`differential_driver.json` was the last to be authored, once
klayout-tools#1731 gave `res_array` drawn-geometry support for gf180mcu
metal resistors), so the driver no longer carries a plan-less-block path
(removed in issue #177; it is in git history if a future block needs one).

`scripts/digital_lvs.py` writes its extracted/reference netlists and reports
to `layout/digital/lvs/` (gitignored scratch — the frozen copies live under
`verification/records/digital-lvs/`). It exits 0 only on a full pass —
`status: "match"` **and** `power_connectivity.status: "match"` with every
declared expected net exercised; with `--negative-control` it exits 0 only
when the compare correctly *fails* on a deliberately broken reference.

See `flow/README.md` for the digital flow's full detail and
`verification/README.md` for the evidence-record convention that
`verification/records/place-and-route/`, `verification/records/digital-drc/`,
`verification/records/digital-lvs/`, and
`verification/records/analog-layout/` all follow.
