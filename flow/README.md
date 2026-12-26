# flow

Synthesis and place-and-route recipes (Yosys, OpenROAD), driven through
`klt`. Pattern ported from
[`sky130-modexp`](https://github.com/2AMLogic/sky130-modexp)'s `flow/`
(digital half of issue #2's harness bootstrap, per `CLAUDE.md`), re-targeted
from sky130 to **gf180mcu** — see "Why this differs from `sky130-modexp`"
below.

## Contents

- `request-usb-utmi-phy-synth.json` / `request-usb-utmi-phy-par.json` — the
  real PHY digital flow (issue #25): `klt synthesize` then
  `klt place-and-route`, synthesizing and routing `rtl/usb_utmi_phy.v` and
  every submodule it instantiates against gf180mcu. The P&R request also
  sets `post_route_spef`/`post_route_sdf` (issue #320 folded the former
  `request-usb-utmi-phy-par-sdf.json` into it at the #586 regeneration), so
  one run produces the DEF, the as-built netlist, the GDS, the route SPEF and
  the nominal SDF. Its `power.tapcell.distance_um: 14` overrides the table
  default (100 um, ORFS's own value) because the klt 0.9.2 DRC deck limits
  diffusion-to-tap distance to 15 um; the default left 610 violations. See "Digital
  synthesis + place-and-route" below.

## Running the synthesis smoke check

```bash
PDK=gf180mcuD klt synthesize flow/request-usb-utmi-phy-synth.json --format json
```

`PDK=gf180mcuD` (or `--pdk gf180mcuD` via `PDK_ROOT`/`klt pdk find`
resolution) selects which of the fetched gf180mcu variants
(`gf180mcuA`/`B`/`C`/`D`) to resolve the standard-cell liberty from — see
`docs/environment-setup.md` § "Digital toolchain" for how the PDK is
provisioned locally. `klt synthesize` runs Yosys (`read_verilog` →
`hierarchy` → `synth` → `dfflibmap` → `abc -liberty` → `clean` →
`stat`/`write_verilog`) and reports `instance_count`, `area_um2`, and a
per-cell-type breakdown; `timing` is always `null` (deferred to a future
OpenROAD/OpenSTA step per `klt`'s own documented contract).

Scratch output lands under `flow/.klt/synthesize/` (gitignored). Real
evidence — the raw JSON envelope, a mapped-netlist snapshot, and the Yosys
script snapshot — is captured as an append-only record under
`verification/records/synthesis-smoke/`, following the convention in
`verification/README.md`; that convention, not this directory, is where a
synthesis *claim* is substantiated.

## Why this differs from `sky130-modexp`

`sky130-modexp`'s `flow/` holds only a one-line README — its synthesis
recipe lives as an ad-hoc shell heredoc in `docs/baseline.md` rather than a
checked-in request file, because that repo's synthesis request was
generated fresh per run rather than committed. This repo commits the
request file directly (`request-usb-utmi-phy-synth.json`) so the
"synthesis recipe driven through `klt`" is a concrete, reviewable artifact
rather than prose describing how to construct one. The `pdk` block is the
one place a mechanical port from sky130 would have been silently wrong:
`cell_library` and `corner` name a gf180mcu standard-cell library
(`gf180mcu_fd_sc_mcu9t5v0`) and one of its liberty corners
(`tt_025C_1v80`), not `sky130_fd_sc_hd`/`tt_025C_1v80`.

## Digital synthesis + place-and-route (issue #25)

The real PHY digital logic — `rtl/usb_utmi_phy.v` (the top-level UTMI
wrapper) and every submodule it instantiates (`usb_nrzi_encoder`,
`usb_nrzi_decoder`, `usb_bit_stuffer`, `usb_bit_destuffer` — since issue
#84 the vendored canonical copies under `rtl/common/`, pinned by the root
`reuse.lock.json` — plus `usb_sync_detector`, `usb_eop_detector`,
`usb_line_state_decode` — issues #31/#32/#84) — synthesizes and
place-and-routes to a committed, routed GDS
under `layout/digital/`, via two chained request files:

```bash
# 1. Synthesize (Yosys)
PDK=gf180mcuD klt synthesize flow/request-usb-utmi-phy-synth.json --format json

# 2. OpenROAD needs to be on $PATH -- see docs/environment-setup.md's
#    "OpenROAD" section if it isn't (this repo provisions it via the
#    pinned openroad/orfs Docker image, scripts/openroad-docker.sh).

# 3. Place and route (OpenROAD), consuming step 1's netlist_path output
PDK=gf180mcuD klt place-and-route flow/request-usb-utmi-phy-par.json --format json
```

`request-usb-utmi-phy-par.json`'s `netlist` field
(`.klt/synthesize/usb_utmi_phy_synth.v`) is step 1's own scratch output
path, resolved relative to the request file's own directory (`flow/`) —
running step 1 first is required before step 3 can find it. Both steps'
scratch output lands under `flow/.klt/` (gitignored); the committed,
evidence-backed copies of the routed GDS/DEF/as-built netlist live under
`layout/digital/`, and the measurement is recorded under
`verification/records/place-and-route/` (synthesis + P&R) and
`verification/records/digital-drc/`. **The DRC leg is not clean at klt
0.9.2** (record `20261226-045002-830975cc`): the layout carries 2624 on-grid
and via-width markers against the deck klt 0.9.2 ships, and the earlier
`clean` verdicts were measured on the 0.5.0 deck, which had neither rule
class. The LVS and ERC legs are clean; see `layout/README.md`.

### Power delivery (`request.power`)

`request-usb-utmi-phy-par.json` carries a `power` block, and it is what makes
the resulting layout DRC-clean. It names the `VDD`/`VSS` rails and a
three-strap standard-cell PDN, which drives `tapcell` +
`add_global_connection`/`global_connect` + `pdngen` at the end of the
floorplan stage and `filler_placement` + `global_connect` at the end of the
route stage. Without it, `klt place-and-route` writes a DEF with no
`SPECIALNETS` section at all, every cell's `VDD`/`VSS` pin belonging to no
net and every inter-cell row gap left unbridged — which is exactly the 153
`Metal1` violations the superseded DRC record reports.

The strap geometry is **not invented here**. It is transcribed from
OpenROAD-flow-scripts' own gf180 platform PDN config,
`flow/platforms/gf180/openROAD/pdn/pdn_grid_strategy_9t_6M.cfg`, read out of
the pinned `openroad/orfs` image: `Metal1` 0.900 µm followpins at 5.040 µm
pitch; `Metal4` 4.480 µm wide / 0.56 µm spacing at 44.8 µm pitch, 22.4 µm
offset; `Metal5` 4.480 µm at 89.6 µm pitch, 44.8 µm offset; and the
`Metal1`→`Metal4` via stack tuned `-max_columns 5 -ongrid {Metal2 Metal3
Metal4} -split_cuts {Metal3 0.128}`. The `Metal4`→`Metal5` pair takes klt's
default bare `add_pdn_connect`, matching that config's own second line.
Tapcell / endcap / filler masters are not in the request at all — klt
resolves them per cell library from its own ORFS-sourced tables.

`request-usb-utmi-phy-par.json`'s `floorplan.site` is
`GF018hv5v_green_sc9` (`gf180mcu_fd_sc_mcu9t5v0`'s own LEF `SITE` name,
read directly from the resolved PDK's tech LEF — this is not the
sky130-style `unithd`-shaped name); `io.layer_h`/`io.layer_v` are
`Metal3`/`Metal2` (gf180mcu's routing range for this cell library starts
at `Metal2`, not `Metal1` — see `docs/cli/place-and-route.md` in
`klayout-tools` for why). `constraints.clock_period_ns` is `83.333`
(12 MHz — `spec/usb2-device-phy.md` §3's UTMI interface clock rate, the
full-speed-only target this repo is scoped to per `CLAUDE.md`).

### What this flow does *not* produce

Tapcells, the PDN and filler cells **are** produced, via the `power` block
above. What is still absent from the routed GDS/DEF: **no metal (density)
fill**, no `DONT_USE_CELLS` exclusion, and no IO ring — this is a core-only
block-level implementation, and pad assignment is a test-chip integration
question. The curated `gf180mcu` DRC deck this repo runs has no density
rules, so a clean DRC here is not a density-clean claim; that is stated in
the DRC record rather than implied.

Also not produced here: any **post-layout, extracted-parasitic**
simulation. The multi-corner timing this flow reports is liberty plus
OpenROAD's own estimated RC, not a SPICE re-run against an extracted
netlist.

### Downstream signoff legs

DRC and LVS are separate commands run against the committed artifacts, not
part of this flow:

```bash
PDK=gf180mcuD klt drc layout/digital/usb_utmi_phy.gds \
    --deck gf180mcu --top usb_utmi_phy --format json     # -> "violations" at klt 0.9.2 (see above)
PDK=gf180mcuD python3 scripts/digital_lvs.py              # -> "match", 0 mismatches
PDK=gf180mcuD python3 scripts/digital_lvs.py --negative-control
```

`layout/README.md` § "Digital" summarises both verdicts and their scope;
`verification/records/digital-drc/` and `verification/records/digital-lvs/`
hold the evidence.

### Post-layout (SPEF-annotated) STA — the digital half of #51/#53

`request-usb-utmi-phy-sta.json` drives `klt sta` — a standalone OpenSTA
session against the already-routed `layout/digital/usb_utmi_phy.def`,
independent of `klt place-and-route`'s own in-flow (liberty/estimated-RC)
timing. Two steps: extract a parasitic-annotated SPEF whose net names
correlate with the DEF, then feed it through `klt sta`, sweeping only
`pdk.corner` (the `def`/`spef` pair stays fixed across the sweep):

```bash
# 1. Extract parasitics with DEF-correlated net names (issue #951/#961's
#    fix, --def-net-names / --def-net-connections) -- without these two
#    flags the SPEF's net names are KLayout's own synthesized labels and
#    correlate with almost nothing in the linked design. --def-pins is
#    also required: without it every DEF net is written as a top-level
#    port with a bare-net-name hub node, OpenSTA drops every RC element
#    ("STA-1656 pin ... not found"), and the "post-layout" timing is
#    wire-parasitic-free (records before 20261008-195826-74ccfac).
PDK_ROOT=~/.volare PDK=gf180mcuD klt extract layout/digital/usb_utmi_phy.gds \
    --deck gf180mcu --top usb_utmi_phy --pdk gf180mcuD --parasitics \
    --def-net-names --def-net-connections layout/digital/usb_utmi_phy.def \
    --def-pins layout/digital/usb_utmi_phy.def \
    --spef flow/.klt/extract/usb_utmi_phy_route.spef \
    -o flow/.klt/extract/usb_utmi_phy_route.spice

# 2. OPENROAD_DOCKER_CMD may be needed the same way step 3 of "Digital
#    synthesis + place-and-route" above documents. Run klt sta from the
#    repo root (its subprocess's cwd is what openroad-docker.sh bind-mounts
#    -- the def/spef paths must resolve inside that mount).
PDK_ROOT=~/.volare PDK=gf180mcuD klt sta flow/request-usb-utmi-phy-sta.json --format json
```

**Multi-corner, one envelope (issue #92).**
`request-usb-utmi-phy-sta-corners.json` is the same request with
`pdk.corners` (a list; mutually exclusive with `pdk.corner`) naming
`tt_025C_1v80`, `ss_125C_1v62`, `ff_n40C_5v50`, so a single `klt sta`
run emits one envelope with a `corners` list — the shape
`manifests/gf180-usb2-phy.json`'s `5.digital` citation needs. Run it
after step 1 above, from the repo root:

```bash
PDK_ROOT=~/.volare PDK=gf180mcuD klt sta flow/request-usb-utmi-phy-sta-corners.json --format json
```

Caveat: record `20261008-200000-8139bb6`'s envelope (`delay_changed: false`, 307 partially unannotated drivers) is wire-parasitic-free timing: its SPEF was extracted without `--def-pins` and did not attach. The cited envelope is now the #131 regeneration's, record `20261015-011505-32db02a` (same method as `20261008-195826-74ccfac`, which measured the previous layout); see below.

Scope: these three corners are the whole claim; spec §8.1's 45-corner
matrix is not covered by the digital liberty library's corner set here.
The frozen copy under the record's `artifacts/` directory has its
`def`/`spef` paths rewritten relative to that directory so it replays.
`klt sta` emits `def_path`/`spef_path` as absolute host paths, so the
record keeps the response as emitted (`sta-corners.emitted.json`) and
cites a copy with the producing checkout's root prefix stripped
(`sta-corners.json`, `def_path: layout/digital/usb_utmi_phy.def`), which
`klt signoff` can re-hash from any checkout's repo root.

**Check that the parasitics actually attached.** The fact that
`spef_annotation.design_nets_annotated` equals `design_nets_total` only
shows that the net names matched. Check `delay_changed` (must be `true`)
and `partially_unannotated_driver_count`. Record
`20261008-200000-8139bb6` had 342/342 nets matched, `delay_changed:
false` and 307 partially unannotated drivers, so its timing had no wire
parasitics. Its successor `20261008-195826-74ccfac` (`--def-pins`) has
`delay_changed: true`, and so does the current `20261015-011505-32db02a`
(regenerated layout, 359/359 design nets matched). The remaining 7 + 3
drivers (the same ones in both) are identified and
measured there: CTS dummy-load outputs, and three nets whose DEF PIN name
differs from their NET name. On the previous layout they were shown not to move worst slack; that cross-check was not repeated for the regenerated one. The
extractor's wire resistance never sits between two pins: every pin has a
0 Ω leg to its net's hub, so each net is timed as a lumped capacitance.
`annotation-probe/run.sh` in that record re-derives all of this.

**The first attempt at this had incomplete annotation** —
`verification/records/post-layout-pvt/records/20260825-233200-1c84648.md`
measured only 186/366 design nets annotated, root-caused to every net
whose name contains a SPEF-escaped `[`/`]`/`/` character failing to
correlate in `klt sta`'s own check, despite being present and well-formed
in the SPEF file — filed as
[klayout-tools#1422](https://github.com/2AMLogic/klayout-tools/issues/1422).
**That defect is now fixed upstream** (klayout-tools#1423, merged into the
`klt` revision this repo pins today — see `docs/environment-setup.md`), and
re-running the identical commands above against the current pin closes
almost the entire gap: 364/366 design nets annotated (the remaining 2 are
unrouted single-pin nets with no wire to extract, not a correlation miss)
— see
`verification/records/post-layout-pvt/records/20260905-182000-80d4593.md`,
which supersedes the record above. ("Annotated" there means name-matched: the
caveat at the top of this section applies, and the current evidence is
`20261015-011505-32db02a`.) Every reported timing/power/skew number
is unchanged between the two runs. Read the newer record's "Result" section
before citing numbers from either.
