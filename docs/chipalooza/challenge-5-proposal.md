# Chipalooza Challenge #5 proposal — GF180MCU USB 2.0 full-speed device PHY

**Program:** Open Circuit Design Chipalooza Challenge #5 (GF180MCU /
Wafer.Space).
**Repository:** [`2AMLogic/gf180-usb2-phy`](https://github.com/2AMLogic/gf180-usb2-phy)
— public, Apache-2.0.

**Rules basis.** Challenge #5's own rules page had not published when this
document was written. It is written against the **Challenge #3 structure**,
which the organizers state Challenge #5 shares (same PDK, same
Wafer.Space platform): a template wrapper cell in a fixed slot; a harness
supplying a bandgap-referenced bias voltage, up to 2 bandgap-referenced
current sources, ≤ 24 digital control inputs, ≤ 12 digital test outputs, ≤ 4
shared (multiplexed) analog lines and ≤ 4 dedicated pads; 3.3 V digital and
5.0 V analog rails, with analog blocks expected to operate across
3.3–5.0 V. Every budget number in §2 should be re-checked against rules-5
when it publishes; §2.8 lists what would change if any of them moved.

**Status of this repository, stated up front.** The digital half of this
block is at the sign-off bar: synthesized, placed and routed, **DRC-clean**
and **LVS-matched**, with timing closed at every liberty corner of its cell
library including the 5.0 V ones. The analog half is **simulation-complete,
laid out and LVS-matched, but not signed off** — all five analog blocks have
captured schematics, exported netlists and full 45-corner PVT sweeps, and the
driver's §6 rows (Rows A–D) and the differential receiver (Row E) **pass**
45/45 in schematic simulation (issues #96 and #97). **All five blocks**
(`differential_driver`, `differential_receiver`, `se_receiver_dm`,
`se_receiver_dp`, `dplus_pullup`) now have a committed, fully routed,
DRC-clean GDS under `layout/analog/` (issues #251 and #252), and
transistor-level LVS of all five is a **match** with `error_count: 0`
(record `verification/records/analog-lvs/records/20261207-005002-0c9c9ef5.md`,
issues #247 and #484). Supply-connectivity ERC reads clean on all five
streams (#248; record `verification/records/analog-erc/records/20261207-005028-0c9c9ef5.md`).
The frozen T1 grade for structural power delivery (`11.analog`, `met`)
cites one driver pair: the December 7 ERC part has `check_status:
not_checked` and the December 7 LVS part has `check_status: match` (§5).
The driver was re-routed in issue #484 (PR #542, merged). On the extraction
of that committed stream, the driver's §6 rows pass post-layout at 45/45
corners (December 7 record `20261207-010219-330eed6`: rise 10.11–14.69 ns,
fall 9.92–14.52 ns, rise/fall ratio 0.984–1.052, crossover 1.414–1.852 V).
The November 17 failures (27.7–33.0 ns edges, crossover outside 1.3–2.0 V at
29/45 corners) are kept in §4 as the history of the earlier routing. The
driver experiments (§6 rows, jitter, disabled leakage) and the shared-pad
composite were re-run in December; the receiver and pull-up results are the
November 17 records, tied to the committed streams by the December 6 and 7
extraction records (Row N, issue #53). DRC reports disclose coverage for all
five current streams. Issue #246 will publish the T1 DRC citations for the
four-block inventory after the receiver merge (#462). §5 gives the
per-block state.
Nothing has been fabricated and nothing has been measured on silicon. §4
states every row's verdict, met and unmet alike, and §6 says plainly what a
shuttle seat would and would not settle.

This document contains no personal or institutional identifiers; the
designer/CV and test-equipment attachments the program asks for separately
are supplied outside this repository.

---

## 1. Type of IP block

A **USB 2.0 full-speed (12 Mbps) device PHY**: the mixed-signal block that
sits between a USB connector's D+/D− pair and a chip's digital logic. It
contains a differential receiver, two single-ended receivers, a
series-terminated differential driver, a trimmed 1.5 kΩ D+ speed-signaling
pull-up, and the digital encode/decode logic (NRZI, bit stuffing, SYNC/EOP
framing, line-state decode) that turns wire-level signaling into a byte
stream at a **UTMI** interface.

Three scope boundaries are deliberate and load-bearing, not gaps:

- **Device only.** No host, no OTG, no role switching. This block is always
  the peripheral end of the cable.
- **Full-speed only, 12 Mbps.** High-speed (480 Mbps) is out of scope, not a
  stretch goal — it is a substantially harder analog problem (current-mode
  drivers, squelch, chirp handshake, elastic buffering) and nothing
  motivating this block needs it.
- **Up to the UTMI boundary, and no further** — see §3.1.

USB PHY is named explicitly in the sibling GF180 brief's own suggested block
list ("SERDES, LVPECL/LVDS drivers/receivers, PLLs, programmable filters,
USB PHY, etc." appears in the IHP brief; the GF180 brief's list is shorter
but not exclusive). It is also an unusually good shuttle candidate for the
reason §6 gives: its central claims — driver edge rate and crossover into a
real cable load, receiver behaviour at the top of the common-mode range —
are exactly the kind that a bench and a real host settle and a simulator
argues about.

---

## 2. I/O list

The block's native interface is the full UTMI port list of
[`rtl/usb_utmi_phy.v`](../../rtl/usb_utmi_phy.v) plus the analog front
end's own pins. That is 35 digital ports plus D+/D− plus the pull-up's
enable and 5 trim bits. It does not fit the slot budget unmodified, so this
section defines a **reduced test-chip pinout**: a thin wrapper around the
existing top level, not a change to it. Nothing below requires editing
`rtl/usb_utmi_phy.v` or any analog schematic; it requires one small piece of
new wrapper RTL, flagged in §2.7.

### 2.1 Budget summary

| Resource | Assumed budget | Requested | Headroom |
|---|---|---|---|
| Digital control inputs | ≤ 24 | **23** | 1 spare |
| Digital test outputs | ≤ 12 | **12** | 0 spare — at the ceiling |
| Shared (multiplexed) analog lines | ≤ 4 | **0** | 4 declined |
| Bandgap-referenced current sources | ≤ 2 | **0** | 2 declined |
| Bandgap-referenced bias voltage | offered | **declined** | not needed |
| Dedicated pads | ≤ 4 | **4** | 0 spare — at the ceiling |

### 2.2 Digital control inputs (23 of 24)

| Pin | Width | Maps to | Purpose |
|---|---|---|---|
| `clk` | 1 | `usb_utmi_phy.clk` | 12 MHz UTMI interface clock (spec §3). Sourced externally — this block has no oscillator and no PLL; the reference-clock row of the spec (§7) is a *requirement on the source*, not a circuit in this block. |
| `rst_n` | 1 | `rst_n` | Active-low power-on reset. |
| `TxValid` | 1 | `TxValid` | UTMI transmit handshake. |
| `DataOut[7:0]` | 8 | `DataOut[7:0]` | UTMI transmit byte. |
| `OpMode[1:0]` | 2 | `OpMode[1:0]` | UTMI operational mode. Present per spec §3; the RTL does not consume it (documented in the module header), so it is brought out for interface conformance and future use, not because it changes behaviour today. |
| `TermSelect` | 1 | `TermSelect` | Same — present, unconsumed. |
| `XcvrSelect` | 1 | `XcvrSelect` | Same — present, unconsumed. Fixed-function on an FS-only PHY. |
| `SuspendM` | 1 | `SuspendM` | Same — present, unconsumed. |
| `Reset` | 1 | `Reset` | Active-high UTMI reset command; **is** consumed by the RTL. |
| `pu_en` | 1 | `dplus_pullup.PU_EN` | D+ pull-up enable (soft-connect / soft-disconnect). Driving this low then high forces a host-visible detach/attach cycle — the single most useful bench control this block has, and the entry point for the §6 enumeration test. |
| `pu_trim[4:0]` | 5 | `dplus_pullup.TRIM0..TRIM4` | Pull-up trim code. The 1.5 kΩ ±5 % row of §4 is **only** met with this ladder set per part; §4 Row F reports both the untrimmed spread and the trimmed error. This is the block's one calibration input and it is exposed deliberately rather than strapped, because measuring the untrimmed spread on silicon is itself a result worth having. |

23 of 24 used; one spare deliberately left for whatever a schematic review adds.

### 2.3 Digital test outputs (12 of 12 — at the ceiling)

| Pin | Width | Maps to | Purpose |
|---|---|---|---|
| `TxReady` | 1 | `TxReady` | UTMI transmit handshake. |
| `RxValid` | 1 | `RxValid` | UTMI receive strobe. |
| `RxActive` | 1 | `RxActive` | Packet in progress (SYNC locked, no EOP yet). |
| `RxError` | 1 | `RxError` | Bit-stuff error on the receive path. |
| `DataIn[7:0]` | 8 | `DataIn[7:0]` | UTMI receive byte. |

**`LineState[1:0]` is deliberately dropped from the pinout, and costs
nothing.** It is a purely combinational decode of the two single-ended
receiver outputs, i.e. of the D+/D− pads themselves — and D+/D− are
dedicated pads (§2.5), directly observable on the bench with a scope. A
logic analyzer capturing the two pads recovers `LineState` exactly, so
spending 2 of 12 scarce test outputs on a function the bench can already see
would buy nothing. This is the one place where the pad decision in §2.5
pays for itself twice.

### 2.4 Shared (multiplexed) analog lines: 0 of 4 — declined, and why D+/D− cannot use them

**Full-speed USB signaling cannot ride a shared, multiplexed analog line.**
This is the load-bearing I/O statement in this proposal, so it is spelled
out rather than assumed:

1. **The line is switched, and USB attachment signaling is not.** A device's
   1.5 kΩ D+ pull-up must be *continuously* presented to the host from the
   moment of attach; that is how the host learns a full-speed device exists
   at all. A multiplexer that connects the pad only while this slot is
   selected makes the device invisible to enumeration whenever another
   design owns the mux.
2. **The switch destroys the source impedance.** The driver's ratified
   output resistance is 28–44 Ω of series termination, chosen to match a
   90 Ω differential cable. An analog mux switch adds tens of ohms of
   on-resistance in series and its own charge injection — the termination
   is no longer the termination.
3. **The switch destroys the edge rate.** Rise/fall must land in 4–20 ns
   into a 50 pF test load (§4 Rows A/B). A shared line carries the pad
   capacitance of every design on it plus the mux, which both slows the edge
   and moves the crossover voltage (§4 Row D) — the two rows that are
   already the tightest in this design.
4. **The pair is differential and must stay matched.** D+ and D− have to see
   the same parasitics for the crossover and matching rows to mean anything.
   Two independent mux paths do not guarantee that.
5. **The far end is a physical connector.** These two nets terminate in a USB
   receptacle on the test board, not in a measurement instrument.

The remaining shared analog lines are declined outright: this block has no
other internal node worth spending shared-analog budget on. Every internal
analog node worth probing is already observable through the digital test
outputs of §2.3 or the pads of §2.5.

### 2.5 Dedicated pads (4 of 4 — at the ceiling)

| Pad | Purpose |
|---|---|
| `DP` | USB D+. Carries the differential driver's D+ output, both single-ended and differential receiver inputs, and the 1.5 kΩ pull-up. Routes to a USB receptacle on the test board. |
| `DM` | USB D−. Same, less the pull-up. |
| `VDDA` | Analog supply for the whole PHY front end (driver, both single-ended receivers, differential receiver) **and** the pull-up rail `VPU_REG`. **Requested at 3.3 V, not 5.0 V — see the rail note below.** |
| `VSSA` | Analog ground. |

The digital section (`usb_utmi_phy`) is asked to sit on the harness's own
**3.3 V digital rail**, not on a dedicated pad — it is ordinary standard-cell
logic and needs no supply isolation. Its DRC-clean, LVS-matched layout
(§5) is timed at that rail and at 5.0 V (§4 Row I), so either works for the
digital half.

#### The rail note (the single largest gap in this proposal)

**Every analog device in this design is from gf180mcu's 3.3 V-rated family.**
`design/netlist/*.spice` instantiates `nfet_03v3` / `pfet_03v3` throughout,
plus `ppolyf_u` poly resistors and two `rm1` metal-1 series-termination
resistors. `sim/harness/corners.py` generates supply points at ±10 % of a
3.3 V nominal (2.97 / 3.30 / 3.63 V) and nothing wider; **no record under
`sim/*/records/` exercises any analog device above 3.63 V.** Running the
front end continuously at a 5.0 V analog rail would put every device above
both the range this repository has simulated and the range its device family
is rated for. That is an engineering risk, not a documentation gap, and this
proposal does not wave it away.

There is also a specification reason the pull-up rail cannot simply follow a
wide supply: spec §5 ratifies `VPU_REG` at **3.0–3.6 V**, because the D+ VOH
the host sees is a speed-signaling requirement, not a convenience. Tying
`VPU_REG` to `VDDA` satisfies that at 3.30 V and 3.63 V but **violates it at
the 2.97 V corner** (2.97 V < 3.00 V). That is recorded here as an unmet row
(§4 Row G), not rounded away.

**Request:** route `VDDA` from the 3.3 V digital rail rather than the 5.0 V
analog rail. If the program requires every seat to sit on the 5.0 V rail,
the options before schematic review are (a) migrate the front end to
gf180mcu's 5 V-rated device family (`nfet_06v0`/`pfet_06v0` — the same
family the digital standard cells already use) and re-run the whole
characterization suite from scratch, or (b) add a compact series regulation
element ahead of `VDDA` so the block's local supply stays in the 3.0–3.6 V
window while occupying only the 5.0 V pads. Neither option has any evidence
in `sim/` today.

### 2.6 Bandgap bias voltage / current sources: declined

This design needs neither. Its only bias-like element is the pull-up trim
ladder of §2.2, which is a digitally-selected resistor network referenced to
`VPU_REG`, not to an external bandgap; no net in `design/netlist/*.spice` is
a bias or bandgap input. We ask that the shared bandgap/current-source
budget be allocated to another entry.

### 2.7 Open items for schematic review

- **The wrapper RTL does not exist yet.** §2.2–§2.3's pinout is a reduction
  of `usb_utmi_phy`'s port list plus the pull-up's controls; it needs one
  small wrapper module (tie-offs for the dropped ports, `LineState`
  left unbrought-out, pull-up controls threaded through) written and checked
  against `verification/`'s existing suite before the pinout is real.
- **`VPU_REG`'s 3.0 V floor** (§2.5) is unresolved and is §4 Row G's unmet
  status.
- **The driver and differential receiver pass their schematic sweeps, and
  the driver passes post-layout.**
  Issue #96 fixed the schematic failures in Rows A, C and D
  (`sim/driver-signal-quality/records/20261015-104027-d109790.md`), and
  issue #97 fixed Row E (`sim/diff-receiver-sensitivity/records/20261008-193113-2e9f63e.md`).
  On the extraction of the driver as re-routed in issue #484 (PR #542),
  Rows A–D pass at all 45 corners
  (`sim/driver-signal-quality/records/20261207-010219-330eed6.md`). The
  earlier routing's post-layout failure is history (Rows A, B, D and N).

### 2.8 What changes if the published Challenge #5 rules differ

- **Fewer than 4 dedicated pads:** `DP`/`DM` are non-negotiable (§2.4). The
  first thing dropped would be `VSSA`, sharing the harness ground; then
  `VDDA`, which forces the rail decision in §2.5 to (a) or (b).
- **Fewer than 12 test outputs:** `DataIn[7:0]` collapses to a 1-bit
  serialized stream plus its strobe, costing 6 outputs, at the price of new
  wrapper RTL and a slower bench capture.
- **Fewer than 24 control inputs:** `OpMode`/`TermSelect`/`XcvrSelect`/
  `SuspendM` are unconsumed by the RTL (§2.2) and can be strapped on-die,
  freeing 5 immediately.

---

## 3. Functional description

### 3.1 Where the UTMI boundary falls

**NRZI encode/decode, bit stuffing/destuffing, and SYNC/EOP handling are
INSIDE this block. Everything above them is not.** Concretely, inside:
the differential and single-ended receiver front ends, the differential
driver and D+ pull-up, NRZI encode (TX) and decode (RX), bit stuffing after
every six consecutive 1s (TX) and destuffing (RX), SYNC generation and
SYNC detection/bit-lock, EOP (SE0) generation and detection, and
`LineState[1:0]` reporting.

Outside, and belonging to whatever digital design integrates this PHY: PID
interpretation, CRC-5 and CRC-16, endpoint/address matching, the
enumeration state machine, and every other USB protocol semantic above a
raw byte stream plus line state. A bench host still exercises all of that —
it just exercises it against the integrator's SIE, not against this block.

This is the conventional UTMI split and it is the reason the pinout in §2 is
byte-oriented rather than bit-oriented: a UTMI-compliant PHY hands its link
layer decoded bytes with `RxActive`/`RxValid`/`RxError` status, not raw
NRZI bits.

### 3.2 Transmit path

`DataOut[7:0]`/`TxValid` are serialized LSB-first, prefixed with the fixed
SYNC field (pre-stuff byte `8'h80`, sent LSB-first, i.e. the KJKJKJKK wire
pattern), bit-stuffed, NRZI-encoded, and driven onto `txdp`/`txdm` with the
convention 1 = J, 0 = K. The packet is terminated by the EOP tail: two bit
times of SE0 followed by one bit time of J. If the pre-stuff bit stream ends
on exactly six consecutive 1s, the mandatory trailing stuff bit is emitted
before the EOP — a case the testbench exercises explicitly.

The analog driver (`design/differential_driver.sch`) is an 80 µm × 4 PMOS /
30 µm × 4 NMOS output pair per leg (re-sized in issue #96 from 60 µm / 30 µm) into a fixed `rm1` series termination of
~36 Ω, nominally centred in the ratified 28–44 Ω window.

### 3.3 Receive path

`rxdp`/`rxdm` come from the analog front end: a differential receiver
(a 5T OTA followed by a CMOS buffer) recovering J/K, and two single-ended
receivers giving D+ and D− high/low independently. The digital side decodes
`LineState[1:0]` (J/K/SE0/SE1) combinationally, searches for the SYNC
pattern to acquire bit lock, then NRZI-decodes, destuffs (flagging seven
consecutive 1s as `RxError`), and deserializes into `DataIn[7:0]`/`RxValid`,
with `RxActive` asserted between SYNC lock and EOP. SE0 held for two bit
times is EOP; SE0 held for ≥ 2.5 µs is a bus reset.

### 3.4 D+ pull-up

A trimmed 1.5 kΩ pull-up from `VPU_REG` to D+, enabled by `pu_en`. The trim
is a 5-bit ladder (`pu_trim[4:0]`, ~3.2 % per step). Untrimmed, the resistor
spans 1722–2572 Ω across the 45-corner grid — nowhere near ±5 %. With **one
code chosen per die at 27 °C / 3.30 V and then held fixed** across that
die's whole temperature and supply range, every process corner lands within
1472–1530 Ω, inside the ratified 1425–1575 Ω window, worst-case error 2.01 %.
That is the mechanism spec §5 anticipated when it recorded that a bare
untrimmed resistor would not make the tolerance, and the fixed-code
requirement is checked by its own analysis script
(`sim/dplus-pullup-tolerance/analyze_fixed_trim.py`) rather than inferred
from the per-corner best codes — because a per-corner re-trim is not
something a shipped part can do.

---

## 4. Target specification

**Every row below is re-derived directly from this repository's own
`sim/` and `verification/` records, cited per row.** The analog rows come
from the 45-corner PVT matrix of spec §8.1 (5 process corners `tt`/`ff`/
`ss`/`fs`/`sf` × 3 temperatures −40/27/125 °C × 3 supplies 2.97/3.30/
3.63 V) — no row below is a subset of that matrix. **No spec limit was
relaxed to make any row pass**. Driver rows A, C and D failed in the first
schematic sweep and passed in the issue #96 schematic re-run. Row G remains
unmet.

`sim/spec-coverage.md` indexes the experiments for spec §8.2. The November 17
simulation records give the 45-corner post-layout results. For the receivers and the pull-up,
those results apply to the committed streams through the December 6 and 7
extraction records cited below Row N. The three driver experiments and the
shared-pad composite were re-run on December 7 against the extraction of the
re-routed driver (issue #484), and those records, not the November 17 ones,
give the driver's current post-layout results. The November driver failures
are kept as history of the earlier routing. `sim/spec-coverage.md` indexes the
current record for each row.

| # | Parameter | Min | Typ (`tt`/27 °C/3.30 V) | Max | Ratified limit | Binding corner | Citation | Verdict at 3.3 V | Verdict at 5.0 V analog rail |
|---|---|---|---|---|---|---|---|---|---|
| A | Driver rise time, 10–90 % into 50 pF | 4.09 ns | 5.90 ns | 8.78 ns | 4–20 ns (spec §6) | max: `ss`/125 °C/2.97 V; min: `ff`/−40 °C/3.63 V | `sim/driver-signal-quality/`, record `20261015-104027-d109790` (supersedes `20260817-203552-a408cb6`) | **Met** 45/45. Thinnest margin is the fast corner, 2.3 % above the 4 ns floor; the slow end has a factor of 2.3. The earlier record had 3 corners over 20 ns. **Post-layout, current routing (extracted DUT of the stream re-routed in issue #484, record `20261207-010219-330eed6`, supersedes `20261117-005434-45b284d`): Met** — rise 10.11–14.69 ns at all 45 corners (limits 4–20 ns). **History, earlier routing (record `20261117-005434-45b284d`): Unmet** — rise 27.7–32.1 ns at all 45 corners, from that stream's output-path Metal1 series resistance (~250 Ω into the 50 pF load), not the devices. | **Unmet/TBD — no analog record above 3.63 V** (§2.5) |
| B | Driver fall time, 10–90 % into 50 pF | 4.13 ns | 5.86 ns | 8.76 ns | 4–20 ns (spec §6) | same as Row A | same, record `20261015-104027-d109790` | **Met** 45/45. **Post-layout, current routing (record `20261207-010219-330eed6`): Met** — fall 9.92–14.52 ns at all 45 corners. **History, earlier routing (record `20261117-005434-45b284d`): Unmet** — fall 28.5–33.0 ns at all 45 corners, same root cause as Row A. | **Unmet/TBD — no record above 3.63 V** |
| C | Rise/fall matching, `t_rise`/`t_fall` | 0.944 | 1.006 | 1.086 | within 10 % of each other, i.e. 0.90–1.10 (spec §6) | min: `sf`/125 °C/2.97 V; max: `fs`/−40 °C/2.97 V | same | **Met** 45/45 (issue #96). The earlier 36/45 failure was the 60/30 µm output pair's weak pull-up; the output stage is now 320 µm / 120 µm effective (P:N ≈ 2.7:1) with a larger predriver. **Post-layout, current routing (record `20261207-010219-330eed6`): Met** — ratio 0.984–1.052 at 45/45 (limits 0.90–1.10). **Earlier routing (record `20261117-005434-45b284d`): Met** — ratio 0.963–0.983. | **Unmet/TBD — no record above 3.63 V** |
| D | Output crossover voltage | 1.405 V | 1.633 V | 1.883 V | 1.3–2.0 V (spec §6) | min: `fs`/−40 °C/2.97 V; max: `sf`/−40 °C/3.63 V | same | **Met** 45/45 (issue #96). The earlier two sub-1.3 V corners (`fs`, 2.97 V) now sit at 1.405 V and above. **Post-layout, current routing (record `20261207-010219-330eed6`): Met** — rise crossover 1.414–1.816 V and fall crossover 1.449–1.852 V at 45/45 (limits 1.3–2.0 V). **History, earlier routing (record `20261117-005434-45b284d`): Unmet at 29/45 corners** — rise crossing up to 2.090 V (15 corners above the 2.0 V ceiling), fall crossing down to 1.265 V (14 corners below the 1.3 V floor); same root cause as Row A. | **Unmet/TBD — no record above 3.63 V** |
| E | Differential receiver input-referred threshold, common mode 0.8 V / 1.65 V / 2.5 V | −31.5 / −34.9 / −81.0 mV | −22.3 / −24.8 / −30.2 mV | −14.5 / −16.1 / −18.5 mV | \|D+ − D−\| > 200 mV over 0.8–2.5 V common mode (spec §4) | worst: 2.5 V common-mode point, `fs_125c_2.97v` (−81 mV) | `sim/diff-receiver-sensitivity/`, record `20261008-193113-2e9f63e` (supersedes `20260817-203852-5a963e7`) | **Met.** **45/45** corners pass at each of the three common-mode points; worst threshold −81 mV against the ±200 mV limit. The earlier 30/45 failure at 2.5 V (K read as J) was the NMOS input pair's output floor (tail node, about V_cm − V_GS,n) sitting above the first buffer inverter's mid-rail trip point; the fix (issue #97) re-skews that inverter P-heavy so its trip point is about 0.65·VDD (2.13 V at tt/27 °C/3.3 V), at the OTA's balanced output level. A sizing change, not a topology change. **Post-layout (extracted DUT, issue #51, record `20261117-013614-7cd74e7`): Met** — 45/45 at all three common-mode points on the extracted netlist; worst −84.0 mV (`fs_125c_2.97v`, 2.5 V common mode). | **Met in simulation** at the stated rail; no change to the single-ended receivers |
| F | D+ pull-up resistance, trimmed | 1472.4 Ω | 1486.6 Ω | 1530.1 Ω | 1.5 kΩ ±5 % = 1425–1575 Ω (spec §5) | worst: `ss`, code 26 (2.01 %) | `sim/dplus-pullup-tolerance/`, record `20260817-203609-a408cb6` (superseded by `20260905-185112-6bfe679`, the flattened-netlist re-run: same verdict, same trim codes, ≤ 0.01 Ω difference), plus `sim/dplus-pullup-tolerance/analyze_fixed_trim.py` over the same recorded logs | **Met**, and met under the *realistic* calibration model: **one trim code chosen per die at 27 °C / 3.30 V, then held fixed** across that die's whole temperature and supply grid, stays inside ±5 % for every process corner — worst 2.01 % (`ss`, code 26), best 1.38 % (`ff`, code 7). That is a stronger claim than a per-corner re-trim, which no production part could do. **Untrimmed** the same resistor spans 1722–2572 Ω across the grid, i.e. misses badly — so the trim ladder is a requirement, not a refinement, and it is exposed as `pu_trim[4:0]` (§2.2) for exactly that reason. **Post-layout (extracted DUT, issue #51, record `20261117-005250-45b284d`): Met** — best-code error 0.08–2.29 % (worst `ss_125c_3.63v`), effective pull-up 1465.7–1527.8 Ω, 45/45. | **Unmet/TBD — no record above 3.63 V** |
| G | Pull-up rail `VPU_REG` | 2.97 V | 3.30 V | 3.63 V | 3.0–3.6 V regulated (spec §5) | min: any 2.97 V corner | spec §5; §2.5 of this document | **Unmet at the low supply corner** if `VPU_REG` is tied to a 3.3 V ±10 % `VDDA`, as §2.5 proposes: 2.97 V is below the ratified 3.00 V floor, and 3.63 V is above the 3.60 V ceiling. A regulation element, or a tighter supply spec from the harness, is required. Stated rather than rounded. | **Unmet** — a 5.0 V rail is further outside the window, not closer to it |
| H | Single-ended receiver threshold (D+ and D−, identical circuits) | 1.203 V | 1.355 V | 1.506 V | VIH > 2.0 V, VIL < 0.8 V (spec §4) — i.e. the trip point must lie between them | min: `ff`/125 °C/2.97 V; max: `ss`/−40 °C/3.63 V | `sim/se-receiver-dp-thresholds/` record `20260817-203631-a408cb6`; `sim/se-receiver-dm-thresholds/` record `20260817-203654-a408cb6` | **Met 45/45** on both receivers. Output is a hard rail at both VIL and VIH at every corner. **Post-layout (extracted DUTs, issue #51, records `20261117-004923-45b284d` / `20261117-005048-45b284d`): Met** — trip point 1.162–1.476 V across the grid on both receivers, hard rail at both VIL and VIH at every corner. | **Unmet/TBD — no record above 3.63 V** |
| I | Digital section maximum clock frequency (`fmax`) | — | 44.4256 MHz @ `tt_025C_1v80` | — | must exceed the 12 MHz UTMI interface clock (spec §3) | worst setup slack 27.4122 ns @ `ss_125C_1v62`; worst hold 0.41107 ns @ `ff_n40C_5v50` | `verification/records/place-and-route/records/20261015-011501-32db02a.md` | **Met** — 3.7× the required rate, 0 setup / 0 hold / 0 antenna / 0 router-DRC violations. | **Met.** Uniquely among these rows: the standard-cell library `gf180mcu_fd_sc_mcu9t5v0` is a 5 V-capable library and the P&R run's own multi-corner STA covers `4v50`/`5v00`/`5v50` as well as `3v00`/`3v30`/`3v60`. Every one of the 15 corners is positive on setup and hold. At `tt_025C_3v30`: 74.6683 ns setup / 0.96618 ns hold. At `tt_025C_5v00`: 77.4675 ns setup / 0.66084 ns hold. |
| J | Driver propagation delay and data-dependent jitter | 3.02 ns | 3.94 ns | 5.50 ns | Jitter: within ±2.0 ns consecutive, ±1.0 ns paired (spec §8.2, amended by DR-0009; USB 2.0 §7.1.13.1.1). Propagation delay: none | min: `ff`/−40 °C/3.63 V; max: `ss`/125 °C/2.97 V | `sim/driver-jitter/`, record `20261015-104027-d109790` (supersedes `20260817-203915-5a963e7`) | **No pass/fail claimed: the graded jitter run is pending** (DR-0009 Decision 5, issue #249); the records below were minted without the limits and do not cover the seven-bit intervals that run requires. Corner-to-corner propagation-delay spread is 2.48 ns. Data-dependent jitter within one corner, over an 18-bit 12 Mbps pattern with run lengths 1,1,2,1,3,1,6,1,2, is ≤ 0.26 ps peak-to-peak consecutive-transition and ≤ 0.16 ps against the ideal bit grid — ~3 × 10⁻⁶ UI at an 83.33 ns bit time, i.e. at the transient solver's own resolution floor. Read as "below the noise of this measurement". **Post-layout, current routing (record `20261207-010219-330eed6`, supersedes `20261117-010413-45b284d`): no pass/fail claimed, same basis (not graded)** — propagation delay 4.51–6.74 ns, data-dependent jitter 3.3–16.7 ps peak-to-peak against the bit grid, 6.1–32.3 ps consecutive-transition. The earlier routing's 12.38–14.51 ns delay and 350–456 ps jitter (record `20261117-010413-45b284d`) were measured on its slowed edges; the schematic-era sub-ps figures sat at the solver's resolution floor and are not comparable to either. | **Unmet/TBD — no record above 3.63 V** |
| K | Digital UTMI logic functional correctness | — | — | — | spec §11: bit-exact against NRZI / bit-stuffing / SYNC / EOP / line-state behaviour, by cocotb testbench | n/a | `verification/records/bit-codec-functional/` (record `20260817-212707-6c7f7ff`), `verification/records/utmi-framing-functional/` (record `20260818-025302-ea10f21`) | **Met.** Bit-exact against an independently-written Python golden model, plus TX→wire→RX loopback including the trailing-stuff-bit case, back-to-back packets at minimum gap, and a malformed-SYNC case that must never assert `RxActive`/`RxValid`. | Rail-independent (a functional claim, not an electrical one) |
| L | DRC | — | 0 violations | — | spec §11: clean before signoff | n/a | `verification/records/digital-drc/records/20261015-011502-32db02a.md` | **Met for the digital half** — `klt drc --deck gf180mcu` reports `status: "clean"`, `violation_count: 0` against `layout/digital/usb_utmi_phy.gds`. **Unmet for the analog half.** All five committed blocks are fully routed and DRC-clean at klt 0.9.2 on the streams committed after the driver re-route (delivery record `verification/records/analog-layout/records/20261207-005200-0c9c9ef5.md`; its replay record `20261221-063533-df55018b` records that no stream changed afterwards). The standalone DRC record `verification/records/analog-drc/records/20261207-015600-bd717d07.md` reports zero violations per stream and discloses the rules checked and skipped: 57 checked and 69 skipped on the driver and pull-up, 58 checked and 68 skipped on each receiver (it classes the skipped rules as inapplicable). The frozen T1 report grades `3.analog` **unmet** (`no_evidence`). After the receiver merge (#462), issue #246 will cite a report for each of the four resulting blocks in the manifest and publish its coverage. See §5. | Rail-independent |
| M | LVS | — | match, 0 errors | — | spec §11: clean before signoff | n/a | `verification/records/digital-lvs/records/20261202-012431-5eebfbaa.md` | **Met for the digital half.** The routed GDS matches its as-built netlist. The deliberately broken control produces a topology error. **Met for the analog half too, as measured** — transistor-level `klt lvs` of all five committed streams against their `design/netlist/*.spice` references reads `status: "match"` with `error_count: 0` on every block, with every device, net and pin paired: `differential_driver` 40/40 devices, 22/22 nets, 7/7 pins; `differential_receiver` 11/11, 10/10, 5/5; `dplus_pullup` 78/78, 21/21, 9/9; `se_receiver_dm` and `se_receiver_dp` 13/13, 10/10, 4/4. `scripts/analog_lvs.py` exits 0, and no compare-relaxing option is set (`ignore_mos_bulk: false`, no `parameter_tolerance`, no `compare_parameters`, no flattening). The December 7 record, `verification/records/analog-lvs/records/20261207-005002-0c9c9ef5.md`, repeats the comparison on the re-routed driver stream (issue #484) and the four unchanged streams, with the same counts. The five reports it cites are the ones T1 item `4.analog` in `manifests/t1-signoff-report.json` now cites. The December 2 record (`20261202-011329-21a492a7`) and the November 23 reports (`20261123-033612-661ffac1`) are the earlier measurements of the previous driver stream and agree on the other four. **Two limits the record states and this row does not paper over:** the poly resistors paired on *topology alone* — `R` is excluded as a `placeholder_value` and `L`/`W`/`A`/`P` as `secondary`, so no resistor dimension was compared and the DR-0010 trim-length deviation would not have surfaced here either way — and `power_connectivity.status` is `unchecked` on all five, because that check applies only to a `gate-level-verilog` reference. The separate supply ERC (#248; December 7 record `verification/records/analog-erc/records/20261207-005028-0c9c9ef5.md`) found zero issues on each block. T1 item `11.analog` grades structural power delivery using the driver’s December 7 ERC/LVS pair (§5). The earlier mismatches are kept as history rather than superseded by deletion: five on the pre-#346 streams (`verification/records/analog-lvs/records/20261113-151132-45afbeea4868.md`) and one on an older `differential_receiver` stream, 11 devices unmatched and 31 layout nets vs 10 reference (`verification/records/analog-layout/records/20261009-203500-7a8e831.md`). | Rail-independent |
| N | Post-layout (extracted-parasitic) PVT simulation | — | — | — | spec §11 (implied by "verified by simulation" once a layout exists) | n/a | `verification/records/post-layout-pvt/records/20261015-011505-32db02a.md` (digital half only; three liberty corners, parasitics attached, regenerated layout of #131; supersedes the name-annotation-only `20260905-182000-80d4593.md`) | **Met** for post-layout verification of the committed digital and analog layouts. The digital STA record covers three liberty corners. The receiver rows (E, H) and the pull-up row (F) pass post-layout at the unchanged limits (November 17 records, tied to the committed streams by the December extraction records below). The driver rows A–D **pass post-layout on the re-routed driver** (issue #484, PR #542; December 7 record `20261207-010219-330eed6`, 45/45). They failed on the earlier routing (27.7–33.0 ns edges vs 4–20 ns; crossover outside 1.3–2.0 V at 29/45 corners; record `20261117-005434-45b284d`, kept as history), root-caused to that stream's output-path Metal1 series resistance (~250 Ω into the 50 pF load). | Same |

**Analog PVT (Row N).** Eight experiments ran at 45 corners on November 17
using extractions of the klt 0.9.0 streams (`20261115-180500-5279711` for
the differential receiver, `20261117-011552-45b284d` for the other four).
Issue #484 then re-routed the driver. On December 7 the three driver
experiments (§6 rows, jitter, disabled leakage) and the shared-pad composite
were re-run at 45 corners on the extraction of the re-routed driver stream
(DUT `layout/analog/extracted/differential_driver_parasitic_reordered.spice`);
the shared-pad composite uses the five committed extractions. The receiver and
pull-up results are still the November 17 records. On December 6 and 7,
`klt extract --parasitics` at 0.9.2 reproduced each as-written netlist byte for
byte from the committed GDS, and each block's simulated netlist differs from
its extraction only in the `.SUBCKT` header pin order. The extraction records
also confirm equal geometry on every layer for the unchanged streams
([driver, pull-up and single-ended receivers](../../verification/records/analog-extraction/records/20261206-082500-f234c33.md),
[differential receiver](../../verification/records/analog-extraction/records/20261206-082501-f234c33.md), issue #53;
December 7 rechecks [`20261207-005100-0c9c9ef5`](../../verification/records/analog-extraction/records/20261207-005100-0c9c9ef5.md) and
[`20261207-005101-0c9c9ef5`](../../verification/records/analog-extraction/records/20261207-005101-0c9c9ef5.md); the driver's physical output-path
description was corrected in
[`20261207-063000-4ddf787e`](../../verification/records/analog-extraction/records/20261207-063000-4ddf787e.md), with the simulated results unchanged).
This ties the November receiver and pull-up results to the committed streams
without a second grid run. T1 item `7.analog` grades `unmet/no_evidence`
pending a citable `klt pex` report for each block.

The current analog post-layout records are `20261117-013614-7cd74e7` (differential receiver),
`20261117-004923-45b284d` / `20261117-005048-45b284d` (single-ended receivers),
`20261117-005250-45b284d` (pull-up), `20261207-010219-330eed6` (driver §6,
jitter and disabled leakage, one record per experiment under that id) and
`20261207-014325-684912b` (shared-pad bus, composite extracted DUT). The
November 17 driver records (`20261117-005434-45b284d`, `20261117-010413-45b284d`,
`20261117-005846-45b284d`) and shared-pad record (`20261117-010802-45b284d`)
describe the earlier routing and are history.

**Digital timing (Rows I and N).** The committed GDS, DEF and routed Verilog
match the input hashes in the three-corner SPEF-annotated STA record
`verification/records/post-layout-pvt/records/20261015-011505-32db02a.md`.
It measures the regenerated layout of #131 with the method established in
`20261008-195826-74ccfac.md`. The run used lumped capacitance and an ideal
clock, with seven unannotated and three partially unannotated drivers.
Row I cites `20261015-011501-32db02a.md` for the P&R timing with estimated RC.

On the previous digital layout, name annotation (186, then 364 of 366 nets)
gave an apparent gain of 0.22–2.96 ns in worst setup slack. That run reported
`delay_changed: false`. Attaching the capacitance cost 2.76 ns at tt,
6.89 ns at ss and 0.37 ns at ff relative to the wire-free results.

### Summary of verdicts

**Met:** Rows A, B, C, D in schematic simulation (issue #96) and post-layout
on the re-routed driver (issue #484), E (as of issue #97), F
(conditional on per-part trim), H, I (at both 3.3 V and 5.0 V), K, L
(digital half), and M — digital half, and the analog half too **as
measured**: transistor-level LVS reads `status: "match"` with `error_count:
0` on all five blocks, subject to the two limits Row M states (the poly
resistors paired on topology alone, so no resistor dimension was compared;
`power_connectivity` `unchecked` on all five). Section 5 gives the measured
supply ERC result for each block and the driver evidence for T1 item `11.analog`.
**Unmet:** Row G and the analog half of L. The five current DRC reports
disclose coverage. Issue #246 owns publication for the four blocks after #462.
**Deliberately unjudged:** Row J.

**Post-layout (Row N).** The committed digital layout passes setup and hold
at all three measured STA corners. The analog sweeps cover 45 corners: the
driver on December 7 (re-routed stream), the receivers and pull-up on
November 17 with the December extractions tying them to the committed
streams. Rows A, B, C, D, E, F and H **pass** at 45/45. On the committed
driver, edges span 9.92–14.69 ns against the 4–20 ns limit and crossover
1.414–1.852 V against 1.3–2.0 V. The earlier routing failed Rows A, B and D
on its output-path Metal1 series resistance (27.7–33.0 ns edges, crossover
outside the window at 29/45 corners); those November records stay as history.
Row N grades the completion of post-layout verification as **Met**.

Rows A, C and D needed a design change rather than a document change: a
driver output-stage and predriver re-size (issue #96), re-measured at 45/45
against the unchanged §6 limits; the post-layout failure then needed a
routing change (issue #484), re-measured at 45/45 against the same limits. Row E was the other such row; issue #97 fixed
it (a first-buffer-inverter sizing change) and re-measured it at 45/45.

---

## 5. Physical status

**Digital — at the sign-off bar.** `layout/digital/usb_utmi_phy.gds` is the
real PHY digital logic (`rtl/usb_utmi_phy.v` and all seven submodules),
synthesized with Yosys and placed-and-routed with OpenROAD against
`gf180mcu_fd_sc_mcu9t5v0`, both driven through committed request files
(`flow/`) rather than ad-hoc commands. 342 mapped cells become 1206 placed
instances after tapcell, PDN and filler insertion, in a 37 937 µm²
(~195 µm × 195 µm) core-only die at 44 % utilization. It is DRC-clean (Row
L) and LVS-matched (Row M).

**Analog — all five blocks routed, DRC-clean and LVS-matched; not signed
off.** Every one of the five blocks has a committed layout plan
(`layout/analog/plans/*.json`) and a committed, fully routed GDS under
`layout/analog/`:

| Block | GDS | Nets routed | DRC (`klt drc --deck gf180mcu`) | LVS (`klt lvs`) | ERC (supply) | Post-layout PVT (committed streams) |
|---|---|---|---|---|---|---|
| `differential_driver` | committed | 20 / 20 | **clean** (0) | **match** (0) | **clean** (0) | run on the re-routed stream (Dec 7) — §6 Rows A–D **pass** 45/45 |
| `differential_receiver` | committed | 8 / 8 | **clean** (0) | **match** (0) | **clean** (0) | run — **passes** (Row E) |
| `se_receiver_dm` | committed | 9 / 9 | **clean** (0) | **match** (0) | **clean** (0) | run — **passes** (Row H) |
| `se_receiver_dp` | committed | 9 / 9 | **clean** (0) | **match** (0) | **clean** (0) | run — **passes** (Row H) |
| `dplus_pullup` | committed | 21 / 21 | **clean** (0) | **match** (0) | **clean** (0) | run — **passes** (Row F) |

The DRC column is the per-block result in `layout/analog/provenance.json`; the
LVS column is `error_count: 0` with every device, net and pin paired, per Row M.
The ERC column counts supply-connectivity findings. The December 7 record
reports zero for each block on the committed streams, exercises both metal and
substrate short checks, and detects the faults in every negative control
(`verification/records/analog-erc/records/20261207-005028-0c9c9ef5.md`,
superseding `20261202-012000-7c9721eb` for the re-routed driver).
The frozen T1 report grades structural power delivery (`11.analog`) as `met`.
The grader accepts one ERC/LVS pair for the analog partition. Both parts cite
`differential_driver`. The citation records `check_status: not_checked` for
the December 7 supply ERC (`20261207-005028-0c9c9ef5`) and `check_status: match`
for the December 7 LVS (`20261207-005002-0c9c9ef5`). The ERC record reads
`erc_status: clean` with zero findings; the grade's `check_status` field and
that record's verdict answer different questions.
[Frozen T1 report](../../manifests/t1-signoff-report.json) · [Manifest rationale](../../manifests/README.md)

The last column gives the post-layout simulation results: December 7 for the
driver, November 17 for the other four blocks. The December 6 and 7
extractions establish that the November results apply to the committed
streams (Row N).

`layout/analog/provenance.json` carries, per block, the GDS / netlist / plan
SHA-256, the `klt` version (0.9.2), the regeneration command, the per-method
routed-net split, the body-tie net map, the labelled pin set and the DRC
result;
`scripts/gen_analog_layout.py --check` regenerates every block and reproduces
each hash, and `scripts/check_analog_provenance.py` re-hashes the committed
streams offline in CI. A net counts as routed only when a flat conductivity
extraction over metal1/via1/metal2/via2/metal3 puts all of its pins in one
component that no other net's pin shares, cross-checked against KLayout's own
`LayoutToNetlist`; an open and a short were both injected as negative controls
and both were reported. Run records, layout and LVS separately. Layout is
`verification/records/analog-layout/records/20261207-005200-0c9c9ef5.md`
(the driver's delivery, issue #484) with the four other blocks' delivery
records `20261207-005201-0c9c9ef5` through `20261207-005204-0c9c9ef5`. The
latest [counted delivery](../../verification/records/analog-layout/records/20261222-161617-4651e07e.md)
and its four sibling records supersede the December 21 replay. They
record that `--check` reproduces all five committed hashes and that no stream
changed after the delivery. They re-measure **5/5 executed, 5/5 fully routed,
5/5 DRC-clean (0 violations)**, superseding
`20261120-191504-372cca1d` (the klt 0.9.2 delivery of issue #483, on the
previous driver stream) and, through the intervening harness re-mints,
`20261116-000742-8dff986` (the re-run after issue #406's generator change, on
the klt 0.9.0-era streams, every stream byte-identical to its own
predecessor), which superseded `20261115-175500-5279711` (the #361
re-measurement on the regenerated streams), which superseded
`20261113-162700-35e9b6e5ab87.md` (the first 5/5 measurement, on the streams
re-delivered for issue #346) as dated history, and through it
`20261113-134500-7233150d73ec`, `20261113-090000-4f79d854e7b4` and
`verification/records/analog-layout/records/20261106-120000-ef841f90e933.md`,
which carry the earlier four-block measurement detail. The LVS verdict on the
committed streams is its own record,
`verification/records/analog-lvs/records/20261207-005002-0c9c9ef5.md`.
It supersedes `20261202-011329-21a492a7` and the November 23 record
(Row M); the frozen T1 report cites its five reports.
The first five-block match was `20261113-163000-35e9b6e5ab87.md`.

**Two things about that routing are stated rather than glossed.** First, the
layout-plan compiler routes only part of each block, and on three of them none
of it: 4 of `differential_driver`'s 20 nets and 6 of `dplus_pullup`'s 21 come
from the compiler, while the three receivers are **fully scripted** — 0 of 8,
0 of 9 and 0 of 9, because issue #346 gave their `VDD` net a body-tie pad,
which moves it into the scripted pass. Every remaining net is completed by
scripted routes in `scripts/gen_analog_layout.py` (per-pin via1 and metal-2
stub, one unshared metal-3 track per net, one metal-2 corridor per mixed net,
no device moved or re-sized); `routing_method` in
`layout/analog/provenance.json` is the per-block split. The multi-net
layer/track-assignment gap that blocks the compiler from finishing them was
filed upstream as `2AMLogic/klayout-tools#1962`, now closed as completed
(2026-12-05); the committed streams still carry the scripted routes. Second,
`dplus_pullup` reached a committed layout through two operator-ratified
decisions, each with a record rather than a silent edit, and neither
relaxing the ratified spec:

- **DR-0001** (`spec/decisions/0001-dplus-pullup-switch-device-flattening.md`,
  decided on gf180-usb2-phy#56) re-drew its six wide switch devices from one
  `nf=10` instance each to one device per drawn gate **in the design source**
  — an electrically equivalent representation change that the ingestion path
  requires; without it no layout for the block was reachable at all.
- **DR-0010** (`spec/decisions/0010-dplus-pullup-trim-resistor-grid-snap.md`)
  is a genuine **layout-versus-netlist deviation**: the five trim resistors
  are drawn at on-grid lengths that differ from
  `design/netlist/dplus_pullup.spice`, after the operator set this repo's
  no-re-sizing rule aside for those five devices only. The generator reports
  each as a deviation, and the pull-up was re-simulated on the snapped
  lengths over the full 45-corner matrix and passes (worst per-corner error
  2.44 %, fixed-trim 2.55 %, limit 5 %).

**`differential_driver` is delivered too, and re-routed.** Its plan **executes** — the
"cannot be ingested by the layout-plan compiler" wording in this document's
earlier revisions is history, cleared by the plan/netlist regeneration that
followed the issue #96 output-stage re-size (issues #166 and #167, both
closed) — and on the current run record
(`verification/records/analog-layout/records/20261207-005200-0c9c9ef5.md`,
the klt 0.9.2 delivery of issue #484 — the output-bank re-route — `--check`
reproducing every committed hash; it supersedes `20261120-191504-372cca1d.md`
and, through the intervening harness re-mints, `20261116-000742-8dff986.md`,
`20261115-175500-5279711.md` and `20261113-162700-35e9b6e5ab87.md` as dated
history)
the plan places all 40 device groups for the 40 netlist devices, **all 20 of
its nets are routed** (4 by the compiler, 16 scripted), and the committed
stream is DRC-clean, 0 violations at the `gf180mcu` deck. `klt lvs` against
`design/netlist/differential_driver.spice` is a **match**: 40/40 devices,
22/22 nets, 7/7 pins, `error_count: 0`. Routing and committing those 20 nets
was issue #252, **closed completed on 2026-11-13**; the statement in this
document's earlier revisions that it was "the one analog block for which no
layout is delivered" no longer holds.

**LVS is matched; the rest of analog signoff is not.** All five blocks
LVS-match (issue #247, closed) and have zero supply ERC findings (#248).
The driver’s December 7 ERC/LVS pair supplies the frozen `met` grade for structural
power delivery (`11.analog`). All five current DRC reports disclose rule coverage (Row L).
The frozen T1 report grades `3.analog` as `unmet` with reason `no_evidence`
pending publication for the four-block inventory (#246, after #462).
The driver's December 7 extracted-netlist simulations pass its §6 rows, and
the November 17 receiver and pull-up simulations apply to the committed streams
(Row N). The LVS record compared no resistor dimension and left
`power_connectivity` `unchecked`.

One statement in this document's earlier revisions is now **half** true. A
device body is still in no *plan* net: `klt`'s layout-plan executor derives
`connectivity[]` from source/drain/gate terminals only — its
`_TERMINAL_SUFFIXES` table has no bulk entry — which is filed upstream under
the friction protocol as `2AMLogic/klayout-tools#5546`, now closed as completed
(2026-11-16); the committed streams still use the post-plan pass below. But the
guard-ring / body-tie pads the generators draw are **no longer left
unconnected**. Issue #346 added a post-plan pass that ties every device body,
through one of the generator's own contacted tap pads, to the net the
schematic puts that body on; re-routes the nets that gained a pad; and
re-labels the top cell with exactly the reference `.subckt` port set.
`body_verification.status` reads `verified` with `finding_count: 0` on all
five blocks, and `layout/analog/provenance.json` carries the per-block
`body_tie_nets` map. What that tie is *not* is an IR-drop or
latch-up-margin argument: one pad per device group is sufficient for
extraction and for the deck's tap-distance rule, both measured, and nothing
beyond that is claimed.

`layout/README.md` § "Analog" describes the per-block routing, and
`layout/analog/HISTORY.md` the dated klt-only attempt — which produced no
committed layout — that preceded it.

**What that means for this proposal.** A Chipalooza submission is expected
to reach DRC/LVS-clean GDS with post-layout PVT simulation. This block is
there for its digital half. The five analog blocks are routed, DRC-clean
under the checked rules, and LVS-matched. Supply ERC establishes structural
power delivery, and #246 tracks publication of the four-block DRC evidence.
The re-routed driver (issue #484, PR #542) meets the §6 rise time, fall
time, matching and crossover limits in post-layout simulation at 45/45
corners (Rows A–D). What remains for the analog half is the DRC publication
and `klt pex` evidence of §7.

---

## 6. Test-plan outline

### 6.1 Bench setup

The packaged part is measured on a daughterboard mated to the
Chipalooza/Wafer.Space test board, with a **USB receptacle wired to the
`DP`/`DM` dedicated pads** through a controlled-impedance differential pair
as short as the board allows — that connector is what makes the interesting
half of this plan possible. Use a programmable supply for `VDDA`
(independently of the digital rail, per §2.5), a 12 MHz source for `clk`,
and a logic analyzer or FPGA capture fabric wide enough for the 12 digital
test outputs and the 23 control inputs. For Rows A–D and J, connect a
≥ 500 MHz differential-capable oscilloscope to `DP`/`DM` with the PHY
spec §6 test load (50 pF per line). Row J also needs a simultaneous
`clk` channel. The setup includes a real USB host and a thermal chamber
or hot/cold plate for measurements beyond bench ambient, since every
simulated row spans −40…+125 °C.

### 6.2 Per-row bring-up and closure plan

1. **Power-on / reset smoke test.** Assert then release `rst_n` with
   `pu_en` low and confirm every test output takes its documented reset
   value and `DP`/`DM` sit at SE0. First go/no-go gate.
2. **Pull-up trim sweep (Rows F, G).** With `pu_en` high and no host
   attached, sweep `pu_trim[4:0]` across all 32 codes and measure the D+
   pull-up resistance at each, across `VDDA` and temperature. This
   measures the *untrimmed* spread (1722–2572 Ω in simulation) separately
   from the *fixed-code-per-die* result (1472–1530 Ω), which is exactly the
   distinction Row F depends on: pick the code once at 27 °C / 3.30 V, then
   hold it while temperature and supply move, and check it never leaves
   ±5 %. It also directly checks the `VPU_REG` window of Row G on a real
   rail.
3. **Driver signal quality (Rows A, B, C, D).** Drive a known pattern
   through `DataOut`/`TxValid`, capture `DP`/`DM` into the 50 pF fixture,
   and measure rise time, fall time, their ratio, and crossover voltage
   against the per-corner tables in the `sim/driver-signal-quality/`
   record. The schematic passes all four rows.
   For the committed (re-routed) driver, post-layout simulation predicts
   10.11–14.69 ns rise, 9.92–14.52 ns fall and 1.414–1.852 V crossover at
   all 45 corners. Compare the bench measurements with the extracted
   predictions for the layout actually fabricated.
4. **Differential receiver common-mode sweep (Row E).** Drive `DP`/`DM`
   externally with a controlled differential amplitude on a swept common
   mode from 0.8 V to 2.5 V and find the amplitude at which `DataIn`/
   `RxValid` stop tracking. Row E now predicts clean behaviour over the whole
   0.8–2.5 V range in simulation (worst threshold −81 mV against ±200 mV);
   measuring where the real part gives up is still the most useful number
   this block can bring back from silicon.
5. **Real enumeration against a real host (Rows K, and the system-level
   claim no simulation makes).** Attach the receptacle to a USB host with a
   minimal SIE driving the UTMI pins (an FPGA on the daughterboard), toggle
   `pu_en` to force detach/attach, and confirm the host detects a
   full-speed device and completes a `GET_DESCRIPTOR` exchange. The SIE is
   deliberately outside this block (§3.1); the point of this step is that
   the *PHY* survives contact with a real host's timing, cable and
   terminations.
6. **Bus-reset and line-state behaviour (Row K, second half).** Have the
   host issue a bus reset (SE0 ≥ 2.5 µs) and confirm the block's reset
   detection fires; observe `LineState` on the scope at `DP`/`DM` per §2.3.
7. **Jitter and propagation delay (Row J).** Transmit a known packet into
   the §6.1 fixture. Include varied run lengths and three successive
   seven-bit intervals so both crossing directions span a fourteen-bit pair.
   Capture `DP − DM` and `clk` on the same timebase. Timestamp each
   differential zero crossing during J/K data and label it with its bit
   index in the transmitted pattern, including stuffed bits.

   Measure the actual transmit bit period `T` from the mean period of
   `clk` across the packet (one bit per clock). For crossings `N` bit
   periods apart, the signed jitter is `(t_later − t_earlier) − N × T`
   (USB 2.0 §7.1.13). This error must be within ±2.0 ns for every two
   consecutive crossings and within ±1.0 ns from each crossing to the next
   in the same direction (JK to JK or KJ to KJ, two crossings apart). As a
   check on the calculation, ideal crossings fourteen bits apart at
   12.030 MHz are 1163.757 ns apart to three decimals and yield zero
   paired jitter. A nominal 12 MHz reference would give −2.909 ns.

   Record the delay from the launching `clk` edge to its corresponding
   crossover as engineering data. This includes the digital launch path.
   The extracted 4.51–6.74 ns in Row J measures delay from the analog
   driver's input.

### 6.3 What silicon cannot close

Rows L, M and N are pre-tapeout obligations, not bench measurements: a part
cannot be fabricated to *discover* whether its analog layout is DRC-clean.
They are named in §7.

---

## 7. Work remaining before this block meets the brief

Listed honestly, in the order it gates:

1. **The remaining analog signoff checks** — the layout itself is done, and
   so is LVS. All five blocks (`differential_driver`,
   `differential_receiver`, `se_receiver_dm`, `se_receiver_dp`,
   `dplus_pullup`) have a committed, fully routed, DRC-clean GDS (§5, issues
   #251 and #252), and all five **LVS-match** with `error_count: 0` (issues
   #247 and #484, record `20261207-005002-0c9c9ef5`). Supply ERC (#248) found zero
   issues on each block. The frozen `11.analog` grade is `met` for structural
   power delivery on the evidence of the driver’s December 7 ERC/LVS pair (§5). What
   remains for `3.analog` is to publish DRC evidence for the four blocks
   after the receiver merge (#246, after #462). LVS pairs the poly resistors
   by topology. Issue #370 checked their drawn dimensions separately
   (`verification/records/analog-resistor-dims/records/20261207-005030-0c9c9ef5.md`).
   Two upstream tickets describe the tool gaps the
   committed streams work around: multi-net routing the layout-plan
   compiler could not finish (`2AMLogic/klayout-tools#1962`) and binding a
   device body to a plan net (`2AMLogic/klayout-tools#5546`). Both are
   closed as completed upstream; the committed streams still close both
   gaps with scripted routes and a post-plan body-tie pass, and this document
   does not claim a re-generation through the fixed tool.
2. **Post-layout (extracted-parasitic) PVT re-verification** of every Row
   A–H measurement — **done**. The digital section's timing (Row
   N) has been re-verified against extracted parasitics —
   `verification/records/post-layout-pvt/records/20261015-011505-32db02a.md`
   — three liberty corners with extracted capacitance attached (earlier
   name-annotation counts such as 364 of 366 nets did not prove attachment
   and are superseded; disclosed limits: lumped capacitance, ideal clock,
   3 corners not the 45-corner matrix). The analog half was run on
   2026-11-17 (issue #51): all five blocks extracted with `klt extract
   --parasitics` and every `sim/` experiment run over the full 45-corner
   matrix against the extracted netlists (Row N). The receiver rows (E, H)
   and the pull-up row (F) pass at the unchanged limits. The driver §6
   timing rows (A, B, D) **failed** on the earlier routing (27.7–33.0 ns
   edges against 4–20 ns; crossover outside 1.3–2.0 V at 29 of 45
   corners). [Issue #484](https://github.com/2AMLogic/gf180-usb2-phy/issues/484)
   (PR #542) re-routed the driver, and on 2026-12-07 the driver experiments and
   the shared-pad composite were re-run on its extraction: Rows A–D **pass**
   at 45/45 against the unchanged limits (`20261207-010219-330eed6`). The
   receiver and pull-up runs measured extractions of the klt 0.9.0-era
   streams; the pinned klt 0.9.2 reproduces the as-written extracted
   netlists byte for byte from the committed streams (the simulated DUTs are
   those netlists with each `.SUBCKT` header reordered into testbench pin
   order, the shared-pad test using the composite of all five), and the two
   sets of streams are shape-equivalent for the unchanged blocks
   (`verification/records/analog-extraction/records/20261206-082500-f234c33.md`
   and `20261206-082501-f234c33.md`, chain heads `20261207-005100-0c9c9ef5`
   and `20261207-005101-0c9c9ef5`). This completes post-layout
   re-verification for the committed layout. [Issue #53](https://github.com/2AMLogic/gf180-usb2-phy/issues/53)
   documents the extraction evidence.
   T1 item `7.analog` stays `unmet` until a citable `klt pex` report exists for every block
   (`manifests/README.md`, item 7).
3. **Row C — driver rise/fall matching.** Closed by issue #96: an
   output-stage and predriver re-size takes it from 36/45 failing corners to
   45/45 passing (ratio 0.944–1.086).
4. **Row E — differential receiver at high common mode.** Closed by
   issue #97: a first-buffer-inverter sizing change (not the topology
   change originally expected) takes the 2.5 V common-mode point from 30/45
   failing corners to 45/45 passing.
5. **Rows A and D** were the same asymmetry as Row C seen at the slow/hot and
   the `fs` corners respectively; the issue #96 re-size moved both and was
   re-measured (`20261015-104027-d109790`).
6. **Row G — `VPU_REG` regulation**, or a narrower supply guarantee.
7. **The test-chip wrapper RTL** of §2.7.
8. **A 5.0 V answer for the analog front end** (§2.5), if the program
   requires that rail.

---

## Program compliance notes

- **License.** This repository is [Apache-2.0](../../LICENSE), one of the
  program's named acceptable licenses, with every modifiable source —
  schematics, netlists, RTL, testbenches, evidence records, layout — public
  in this same repository.
- **Open-source EDA flow, end to end.** Schematics: xschem. Analog
  simulation: ngspice (≥ 46) against the gf180mcu open PDK, installable via
  [volare](https://github.com/efabless/volare) or
  [ciel](https://github.com/fossi-foundation/ciel), driven by
  `sim/run_corners.py`. Digital functional verification: cocotb + Icarus via
  `klt functional-verification`. Synthesis: Yosys via `klt synthesize`.
  Place and route: OpenROAD via `klt place-and-route` (the pinned
  `openroad/orfs` image). DRC / extraction / LVS: KLayout via `klt drc` /
  `klt extract` / `klt lvs`. Everything above runs from this repository's own
  committed scripts and request files, with no proprietary tool anywhere in
  the loop.
- **Reproducibility.** Every number in §4 traces to an append-only evidence
  record under `sim/*/records/` or `verification/records/`, each carrying the
  tool versions, the resolved PDK version, and content hashes of every input
  the claim depends on. `verification/check_records.py` fails the build if a
  record's inputs have changed since it was minted.
- **Disclosure.** This repository is public. Nothing in this document
  discloses anything beyond what is already committed to it, and no wording
  about the organization that maintains this repository appears here or
  belongs here.
