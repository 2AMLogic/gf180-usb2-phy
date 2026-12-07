# gf180-usb2-phy

A USB 2.0 device PHY on the [gf180mcu](https://github.com/google/gf180mcu-pdk) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — cocotb + Icarus and Yosys/OpenROAD on the digital side, xschem + ngspice
on the analog side.

It is the piece that sits between a USB connector and a chip's digital logic:
a differential transceiver for the D+/D− pair, the single-ended receivers and
pull-up control that USB uses to signal attachment and speed, and the encoding
and clock recovery needed to turn that wire into a byte stream at a UTMI
interface.

## Status

**Spec ratified; digital half at the DRC/LVS sign-off bar, analog half
simulation-complete with no signoff-ready layout.** Nothing has been taped out and nothing
has been measured on silicon.

| Half | Where it is |
|---|---|
| Digital (UTMI-side logic, §2/§3) | Verified bit-exact by cocotb, synthesized and placed-and-routed against `gf180mcu_fd_sc_mcu9t5v0`, **DRC-clean** and **LVS-matched** — `layout/digital/`, `verification/records/digital-drc/`, `verification/records/digital-lvs/` |
| Analog (driver, receivers, D+ pull-up) | Schematics captured and netlisted for all five blocks with full 45-corner PVT sweeps recorded — but **no signoff-ready layout**. All five blocks now have a committed, fully routed GDS under `layout/analog/` (issues #251 and #252; `layout/analog/provenance.json`), DRC-clean in their generation runs, and **all five now match transistor-level LVS** against `design/netlist/*.spice` (issue #346; record `verification/records/analog-lvs/records/20261115-175000-5279711.md`, re-run with nothing relaxed on the #361-regenerated streams — it supersedes the first all-match record `20261113-163000-35e9b6e5ab87.md` of #346, which superseded the five-mismatch first measurement of #345, so the chain is three deep) — a structural match that compares MOS `L`/`W` but no resistor dimension, and says nothing about ERC or post-layout behaviour. That match is now cited as T1 item `4.analog` and the frozen signoff report grades the row `met` (issue #247); ERC signoff landed with issue #248: every committed stream now carries a `klt erc` supply spec paired against its LVS supply nets (record `verification/records/analog-erc/records/20261116-000746-8dff986.md`, re-run after issue #406's generator change on byte-identical re-delivered streams with the clean verdict unchanged at the same asserted partition — it supersedes `20261115-174000-5279711.md`, the finer-asserted-partition re-run on the #361-regenerated streams, which superseded `20261114-003000-db05b5e.md` as dated history), cited as T1 item `11.analog`, which the frozen report grades `met` — a *structural* power-delivery claim (the envelopes carry `check_status: not_checked`), so it asserts the supply partition rather than a clean ERC verdict. Standalone DRC signoff of the committed streams is still open as issue #246 (current head `verification/records/analog-layout/records/20261116-000742-8dff986.md` — re-run after issue #406's generator change with every stream byte-identical; it supersedes `20261115-175500-5279711.md`, the #361 re-measurement on the regenerated streams, which superseded the first 5/5 DRC-clean record `20261113-162700-35e9b6e5ab87.md` as dated history; `layout/README.md` § "Current state in one paragraph"). In simulation the **differential driver's** §6 rows now **pass** 45/45 (rise/fall time, crossover, rise/fall matching and the full-speed signal-quality row; issue #96, `sim/driver-signal-quality/records/20261015-104027-d109790.md`, which supersedes `20260817-203552-a408cb6.md` where they failed 3/45, 2/45 and 36/45). The differential receiver **passes** 45/45 at all three common-mode points (issue #97, `sim/diff-receiver-sensitivity/records/20261008-193113-2e9f63e.md`). **Post-layout** (every analog `sim/` experiment re-run over the full 45-corner matrix on extracted netlists, issue #51): the receiver rows, the D+ pull-up row and rise/fall matching pass at the unchanged limits, but the driver's rise time, fall time and crossover **fail** — 27.7–33.0 ns edges against 4–20 ns at all 45 corners, crossover outside 1.3–2.0 V at 29 of 45 — on the committed routing's output-path series resistance (issue #484); no limit was relaxed. The pinned `klt` reproduces, byte for byte from the committed streams, the as-written extracted netlists (`layout/analog/extracted/*_parasitic.spice`); reordering each `.SUBCKT` header into testbench pin order gives the block DUTs those records ran, and the shared-pad test runs the composite of all five reordered subcircuits (issue #53; `verification/records/analog-extraction/records/20261206-082500-f234c33.md`, `20261206-082501-f234c33.md`). `sim/spec-coverage.md` says exactly which, and why |

Read `sim/spec-coverage.md` for the per-spec-row pass/fail index; it is the
authority, and it records failures rather than hiding them.

This block's gap to the T1 (design-evidence) tier is **graded, not
hand-read**: the `klt signoff` block manifest at
[`manifests/gf180-usb2-phy.json`](manifests/gf180-usb2-phy.json) and its
frozen rendered report ([`manifests/t1-signoff-report.json`](manifests/t1-signoff-report.json))
are the verdict of record, re-graded on every CI run — see
[`manifests/README.md`](manifests/README.md).

**Deliberately narrow, in three directions.** This block is scoped smaller than
"a USB 2.0 PHY" and the scope is the point, not a limitation to be fixed later:

- **Device only.** No host, no OTG, no role switching. This block is always the
  peripheral end of the cable.
- **Full-speed only, 12 Mbps.** High-speed (480 Mbps) is *out of scope*, not a
  stretch goal — it is a substantially harder analog problem and nothing that
  motivates this block needs it.
- **Up to the UTMI boundary, and no further.** The serial interface engine
  above it — endpoints, CRC, enumeration, packet handling — is ordinary digital
  logic belonging to whatever chip integrates this PHY. It is not part of this
  block.

A sibling, [`sky130-usb2-phy`](https://github.com/2AMLogic/sky130-usb2-phy),
targets a different PDK at a broader scope — read it, but see `CLAUDE.md` on
not inheriting its scope.

USB-IF compliance certification is out of scope. Meeting the electrical
requirements in simulation is in scope; a certificate is a different kind of
artifact and this repo does not claim one.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using gf180mcu, not just this repo.

## Target specification

**Ratified 2026-08-10** — see [`spec/usb2-device-phy.md`](spec/usb2-device-phy.md)
for the full specification: the UTMI boundary (what is inside this block vs.
the integrator's serial interface engine), the digital interface, D+ pull-up,
driver characteristics, reference clock, receiver set, the fixed PVT corner
list, and the decision log behind each row that changed from the earlier
draft.

## Chipalooza

[`docs/chipalooza/challenge-5-proposal.md`](docs/chipalooza/challenge-5-proposal.md)
— this block written up against the Open Circuit Design **Chipalooza
Challenge #5** brief (GF180MCU / Wafer.Space): block type, an I/O list mapped
to the slot budget (including why D+/D− must be dedicated pads and cannot ride
a shared multiplexed analog line), the UTMI boundary statement, a spec table
whose every row is re-derived from `sim/` and `verification/` with a met/unmet
verdict at both the 3.3 V and 5.0 V rails, and a bench test plan. No spec row
is relaxed to make it pass. On the schematic netlist the driver's §6 rows and
the differential receiver row are met (issues #96, #97). Re-run against
extracted netlists of the committed layout, the receiver rows and the D+
pull-up row stay met. The driver's rise time, fall time and crossover
**failed** on its first routed layout — 27.7–33.0 ns edges against 4–20 ns,
crossover outside 1.3–2.0 V at 29 of 45 corners — and **are met** on the
re-routed driver stream (issue #484: 10.1–14.7 ns edges, crossover
1.41–1.85 V at 45/45 corners; `sim/driver-signal-quality/records/20261207-010219-330eed6.md`).
The `VPU_REG` rail row is unmet.

## Repo layout

```
design/        schematics (xschem)
flow/          synthesis + place-and-route (Yosys, OpenROAD)
layout/        GDS + DRC/LVS reports (klayout-tools driven)
measurements/  silicon characterization (empty until tape-out)
rtl/           Verilog sources
sim/           analog testbenches + PVT corner results
spec/          ratified spec + decision records
verification/  cocotb testbenches
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
