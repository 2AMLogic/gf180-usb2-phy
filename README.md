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

**The spec is ratified.** The routed digital layout and five analog blocks have
DRC and LVS records. Post-layout electrical verification at the pinned PDK and
independent-clock RX tolerance remain open. Nothing has been fabricated.

| Half | Where it is |
|---|---|
| Digital (UTMI-side logic, §2/§3) | The digital section has cocotb protocol tests and a routed, DRC-clean, LVS-matched layout. At ±2500 ppm relative to the nominal device clock, the receiver failed 64-byte packets at every tested phase. [Open §7 failure](https://github.com/2AMLogic/gf180-usb2-phy/issues/604) |
| Analog (driver, receivers, D+ pull-up) | All five routed streams replay at klayout-tools 0.10.10. DRC reports zero violations, transistor-level LVS matches, and supply ERC found zero issues. T1 items `4.analog` and `11.analog` grade `met`. Publication of the analog DRC citations awaits the receiver merge (#246). [Layout and records](layout/README.md) |

Nine 45-corner campaigns measured the delivered extracted DUTs on open_pdks
`f6eeac7d`. The §4 receivers, §5 pull-up and §6 driver remain **unconfirmed**
at the repository pin, `c6d73a35`. Differential receiver mismatch on this
extraction and pull-up tolerance with one trim code held per die also await
confirmation. [Electrical coverage and measurements](sim/spec-coverage.md)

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
