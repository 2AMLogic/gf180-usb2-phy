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
| Analog (driver, receivers, D+ pull-up) | All five blocks have schematics and netlists under `design/` and fully routed GDS under `layout/analog/` (#251, #252). All five passed DRC at delivery and matched their schematic netlists in transistor-level LVS. [Delivery DRC record](verification/records/analog-layout/records/20261222-161617-4651e07e.md) and [LVS record](verification/records/analog-lvs/records/20261210-234437-3322fe24.md). Standalone DRC also recorded zero violations on the five committed streams. The manifest citation for `3.analog` awaits the receiver merge (#246). [Standalone DRC record and coverage](verification/records/analog-drc/records/20261207-015600-bd717d07.md). The frozen report grades `4.analog` (LVS) and `11.analog` (supply partition) `met`. The ERC envelopes carry `check_status: not_checked`. [Layout records](layout/README.md). In schematic simulation the driver passed the §6 signal-quality checks (#96), and the differential receiver passed at all three common-mode points (#97), each across 45 corners. The eight post-layout PVT experiments use netlists extracted from the committed streams (#51, #53). The receivers and D+ pull-up pass their limits. On the rerouted driver, rise time, fall time, rise/fall matching and crossover meet the original limits at all 45 corners (#484). [Driver record](sim/driver-signal-quality/records/20261207-010219-330eed6.md). The pinned `klt` reproduces the extracted netlists byte for byte. The block testbenches use the reordered subcircuit pins, and the shared-pad test combines all five subcircuits. |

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
