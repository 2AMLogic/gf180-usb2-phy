# USB 2.0 device PHY — target specification

**Status: Ratified 2026-08-10** (issue #1); amended by
[DR-0009](decisions/0009-driver-output-jitter-limit.md) (issue #249), which
carries the driver-output timing-jitter limits into §8.2, §11 and §13 and
changes no other value. This document is the
authoritative spec for this repo. `README.md` points here instead of
duplicating values; the DRAFT table that previously lived in `README.md`
under "Target specification (DRAFT — engineering to ratify, see issue #1)"
is superseded by this document.

Source of truth for every hard number below is the USB Implementers Forum's
*Universal Serial Bus Specification, Revision 2.0* (frozen since April 2000),
Chapter 7 ("Electrical"). Section citations follow the numbering the issue
itself specified for driver characteristics (**§7.3.2**) and, elsewhere, the
numbering this repo's own reading of the standard Chapter 7 structure
produces. **This ratification was performed from well-established,
widely-documented USB 2.0 full-speed electrical/timing knowledge, not from a
live read of the physical specification PDF** — every section/table citation
below should be spot-checked against the physical specification text before
a verification record is allowed to quote pass/fail against it as a legal
citation rather than an engineering target. Numeric values that carry real
uncertainty are flagged inline rather than stated as if confirmed; see
§9 (References) for the honesty note this implies for the whole document.

## 1. Scope

This spec covers the **entire PHY block** built in this repo: the
differential and single-ended receivers, the differential driver and D+
pull-up, and the digital encode/decode logic that turns wire-level
signaling into a byte stream at a UTMI interface. Unlike `sky130-usb2-phy`
(a sibling that splits UTMI-side digital logic and analog sub-blocks across
separate canary repos), this repo is **one self-contained block** — see
§2 for exactly where its boundary is drawn and CLAUDE.md for why that
boundary is not inherited from the sibling.

**Explicitly out of scope for this ratification** (per issue #1's own "Out
of scope for ratification" section — a scope change to include any of these
requires its own decision record, not a spec row here):

- **High-speed (480 Mbps) operation.** Full-speed (12 Mbps) is the only
  signaling rate this block targets. HS is not a stretch goal — it is a
  substantially harder analog problem (current-mode drivers, HS squelch,
  chirp handshake, elastic buffering) that nothing motivating this block
  needs.
- **Host or OTG capability.** This block is a device (peripheral) PHY only.
  No role switching, no session-request/host-negotiation protocol (SRP/HNP),
  no VBUS session valid comparators used only by a host/OTG A-device.
- **The serial interface engine (SIE) above UTMI.** Endpoints, CRC-5/CRC-16,
  enumeration, and packet handling belong to whatever digital design
  integrates this PHY, not to this repo.

## 2. Where the UTMI boundary falls

**Decision: NRZI encode/decode, bit stuffing/destuffing, and SYNC/EOP
handling are INSIDE this block.**

UTMI (as defined by the UTMI/UTMI+ specification from the USB-IF, not the
Chapter-7 USB 2.0 spec itself) places the PHY/link boundary *above* NRZI
encoding and bit stuffing — a UTMI-compliant PHY hands the link layer
already-decoded `DataIn[7:0]` bytes with `RxActive`/`RxValid`/`RxError`
status, not raw NRZI bits. This is the conventional and, for a device
targeting an off-the-shelf digital link/SIE integration, the only sensible
place to draw the line: NRZI/bit-stuffing/SYNC-EOP handling has zero
protocol-layer meaning (no endpoints, no CRC, no enumeration state) and is
identical for every USB full-speed device regardless of what SIE sits above
it. Putting it in this block, rather than pushing it into the integrator's
SIE, is exactly what "digital interface: UTMI" in the README's draft table
already implied — this section makes that implication explicit and binding,
per issue #1's own instruction to "say so explicitly, so the integrator
knows what they are getting."

Concretely, **inside this block**:

- Differential and single-ended receiver front ends (§4)
- Differential driver and D+ pull-up (§3, §5)
- NRZI encode (TX) / decode (RX)
- Bit stuffing (TX, after every six consecutive 1s) / bit destuffing (RX)
- SYNC field generation (TX) / SYNC detection and bit-lock (RX)
- EOP (Single-Ended Zero, SE0) generation (TX) and detection (RX)
- Line-state reporting (`LineState[1:0]`: J/K/SE0/SE1) for reset, suspend,
  resume, and disconnect detection at the UTMI boundary

**Outside this block** (the SIE, per CLAUDE.md's scope-discipline rule and
issue #1's "Out of scope" section):

- PID (packet ID) interpretation
- CRC5 (token) / CRC16 (data) generation and checking
- Endpoint/address matching, enumeration state machine
- Any USB protocol semantics above raw byte-stream + line-state signaling

## 3. Digital interface: UTMI

| Parameter | Ratified value |
|---|---|
| Interface | **UTMI** |
| Data bus width | 8 bits, parallel |
| Interface clock | 12 MHz (native FS bit rate; see engineering note below) |
| Core TX signals | `TxValid`, `TxReady`, `DataOut[7:0]` |
| Core RX signals | `RxValid`, `RxActive`, `RxError`, `DataIn[7:0]` |
| Status/control signals | `LineState[1:0]`, `OpMode[1:0]`, `TermSelect`, `XcvrSelect`, `SuspendM`, `Reset` |

**Decision: UTMI, not UTMI+ — the README draft's "UTMI+ subset" Stretch
entry is dropped, not carried forward.** UTMI+'s incremental signaling over
UTMI exists to support two things this block explicitly excludes: HS chirp
handshake / link power-state management, and OTG session-request signaling.
Neither applies to a device-only, full-speed-only PHY. Carrying a "UTMI+
subset" stretch goal forward would misstate the block's own scope discipline
(§1) as still-open, so it is removed rather than merely left unimplemented.

**Engineering note on interface clock, flagged as needing a follow-on
decision, not silently assumed:** a canonical full-speed-only UTMI PHY can
run its parallel interface at the raw 12 MHz bit rate (byte-wide, one byte
per ~8 bit periods) rather than the 30 MHz a dual FS/HS-capable UTMI
interface conventionally uses (which exists to serve HS's higher internal
sample rate, not FS). Because this block is FS-only, 30 MHz is not required
by anything in this spec; 12 MHz is stated here as the ratified target
because it is what an FS-only implementation needs and nothing forces a
higher rate. If the integrating SIE's own clocking constraints later require
a different rate, that is a follow-on decision for the integration, not a
re-opening of this ratification.

## 4. Receiver set

**Decision: confirmed as drafted — a differential receiver plus two
single-ended receivers, needed for SE0/idle and reset detection.** This is
the standard USB 2.0 device-side receiver complement; nothing about this
block's scope changes it.

| Receiver | Function | Threshold | Basis |
|---|---|---|---|
| Differential receiver | Recovers D+/D− differential data (J/K states) | Differential input sensitivity \|(D+) − (D−)\| > 200 mV, over a common-mode input range of 0.8–2.5 V | USB 2.0 Table 7-2 / §7.1 receiver electrical characteristics (**flagged: verify exact section number against physical text**) |
| Single-ended receiver on D+ | Detects D+ high/low independent of D− | VIH > 2.0 V, VIL < 0.8 V | Standard TTL-compatible single-ended threshold used for SE0/idle/reset detection |
| Single-ended receiver on D− | Detects D− high/low independent of D+ | VIH > 2.0 V, VIL < 0.8 V | Same as above |

The two single-ended receivers, combined, give the line-state decode
(`LineState[1:0]` in §3) that the digital logic uses to detect: **idle** (D+
high / D− low for an FS device, i.e. J state, given the 1.5 kΩ D+ pull-up of
§5), **SE0** (both low — reset if held ≥ 2.5 µs per USB 2.0 §7.1.7.5, EOP if
held for 2 bit times), and **disconnect** (this repo does not build the
host-side envelope/squelch disconnect detector — disconnect detection is a
host/OTG A-device responsibility per §1's scope exclusion, not a device-side
one).

Squelch/envelope detection (the HS-style differential-envelope comparator)
is **not** part of this receiver set: it exists in USB 2.0 primarily to
serve high-speed signal-loss and host-side disconnect detection, both
excluded by §1.

## 5. D+ pull-up

**Decision: 1.5 kΩ, integrated, enable-controlled — confirmed, with an
explicit PVT-tolerance caveat flagged for the analog design phase.**

| Parameter | Ratified value | Basis |
|---|---|---|
| Nominal resistance | 1.5 kΩ | USB 2.0 speed-signaling pull-up, standard FS device value |
| Tolerance | ±5% (1.425–1.575 kΩ) across the full PVT envelope of §7 | USB 2.0 pull-up tolerance requirement (**flagged: verify exact tolerance figure against physical Table 7-2 text — this repo's draft carried ±5% from memory and it is not independently re-derived here**) |
| Pull-up rail | Internally regulated, 3.0–3.6 V | USB 2.0 speed-signaling requirement — the pull-up must present a valid VOH at the connector, not simply tie to the raw 3.3 V supply rail without regard to its tolerance |
| Integration | **Integrated** (not external) | See rationale below |
| Enable control | **Enable-controlled**, digital input from the UTMI-side logic (soft-connect) | Lets an integrator force a re-enumeration by toggling the pull-up, and is required for standard soft-disconnect/reset sequencing |

**Rationale for integrated vs. external:** an external 1.5 kΩ resistor
avoids any PVT-tolerance risk entirely, at the cost of a mandatory external
component and a dedicated pad the integrator cannot omit. Integrated is the
better block for this repo's purpose (a canary block should minimize what
the integrator must additionally provide) — the tolerance question is real,
but it is a solvable analog design problem, not a reason to punt the pull-up
external. gf180mcu poly and diffusion resistors are not inherently ±5%
across process on their own (unassisted process spread on unsalicided poly
in comparable open PDKs commonly runs well outside ±5%, before trim) — so
**meeting the ±5% (or whatever the physical spec text confirms) tolerance
requires either a trimmed/calibrated resistor (e.g., a binary-weighted
trim ladder set at test) or an active regulation scheme (a resistor value
combined with a servo/reference that holds the effective pull-up impedance
in range across corners), not a bare untrimmed resistor.** This spec does
not choose between those two circuit-level approaches — that is
implementation work for whichever design pass builds the pull-up — but it
records the requirement explicitly so that design pass does not discover
the PVT problem late: **the ±5% pull-up tolerance is a verified claim this
block must earn with PVT-corner simulation evidence (§7), not an assumption
carried from the README draft unexamined.**

**Enable control, decision:** enable-controlled, confirmed. This lets an
integrator drive a soft-disconnect (pull-up disabled, forcing the host to
see a device removal) followed by a soft-connect (pull-up re-enabled),
which is the standard mechanism for forcing re-enumeration without a
physical cable cycle — useful for firmware update flows and is effectively
free to add (one digital enable input) relative to the value it provides.

## 6. Driver characteristics

**Decision: confirmed as drafted, citing USB 2.0 §7.3.2 as directed by
issue #1** ("§7.3.2 for driver characteristics is the section that matters
most here" — this repo defers to that citation as given rather than
re-deriving a different section number from memory).

| Parameter | Ratified value | Basis |
|---|---|---|
| Rise time (10%–90%) | 4–20 ns | USB 2.0 §7.3.2, into the specified test load below |
| Fall time (10%–90%) | 4–20 ns | USB 2.0 §7.3.2, into the specified test load below |
| Rise/fall time matching | Within 10% of each other | USB 2.0 §7.3.2 driver characteristics — timing symmetry requirement (**flagged: confirm the exact matching percentage against physical text**) |
| Test load | 50 pF, into which rise/fall times above are measured | USB 2.0 Table 7-2 driver test-load capacitance (**flagged: confirm exact load value/tolerance against physical text — carried unchanged from the README draft**) |
| Output signal crossover voltage | 1.3–2.0 V | USB 2.0 §7.3.2 |
| Driver output resistance | 28–44 Ω (series termination, sets differential line impedance with cable) | Standard FS driver output impedance range consistent with USB 2.0 Chapter 7 driver electrical characteristics (**flagged: not itself in the README draft table — stated here as context for §7's verification method, not as a new ratified row**) |

No change from the README draft's numbers. This section exists to attach
the §7.3.2 citation explicitly (per issue #1) and to state the test load
condition as part of the ratified value rather than an implicit assumption.

## 7. Reference clock

**Decision: 12 MHz external crystal/resonator at ±0.25% tolerance,
confirmed. Crystal-less operation (SOF-trimmed) is explicitly OUT of
scope — not a stretch goal, dropped entirely.**

| Parameter | Ratified value | Basis |
|---|---|---|
| Reference input | 12 MHz external crystal/resonator | Standard FS device reference clock |
| Frequency tolerance | ±0.25% (2500 ppm), unsynchronized to host SOF | USB 2.0 full-speed data-rate tolerance (**flagged: standard, widely-cited figure — confirm exact section number, commonly cited as §7.1.11, against physical text; not independently verified from the primary source in this pass**) |

**Rationale for dropping crystal-less/SOF-trimmed operation, rather than
carrying it as a stretch:** issue #1 was explicit that this needs an
in-or-out call now, "because designing for it later is much harder than
designing for it now." Crystal-less operation trims an internal oscillator
against the host's periodic SOF packets — which means it requires SOF
*packet* recognition (PID decode, not just SYNC/line-state), a trim/DCO
control loop, and typically a wider internal timebase tolerance budget that
propagates into every other timing-derived spec in this document (bit
sampling window, jitter budget, EOP timing). Every one of those either
crosses the §1 SIE boundary (PID decode is explicitly out of scope for this
block) or would force every other section of this ratified spec to be
re-derived against a *variable* input clock tolerance instead of a fixed
±0.25% one. Given that this repo's whole premise is a deliberately narrow,
finishable block (CLAUDE.md), and crystal-less operation is a genuine
scope-*expanding* feature (more logic, a new control loop, a dependency the
integrator's SIE would need to expose SOF timing across the UTMI boundary
back into this block, which breaks the boundary just drawn in §2) rather
than a refinement of the existing scope, it is dropped rather than kept as
an aspirational row. A future scope change to add it would need its own
decision record, per issue #1's own instruction, not a spec row here.

## 8. What "verified" means at the block boundary

**Decision: the corner list is fixed below; the verified quantities are
rise/fall time into the specified load, crossover voltage, driver-output
jitter budget, and full-speed signal-quality (in place of a formal
USB-IF-style eye-pattern compliance mask, per the rationale below).**

### 8.1 PVT corner list (fixed)

| Axis | Points | Count |
|---|---|---|
| Temperature | −40 °C, 27 °C, 125 °C | 3 |
| Supply | 3.3 V − 10% (2.97 V), 3.3 V nominal, 3.3 V + 10% (3.63 V) | 3 |
| Process corner | `tt`, `ss`, `ff`, `fs`, `sf` (standard 5-corner gf180mcu process set, applied consistently to both the digital standard-cell timing corners and analog device corners) | 5 |
| **Total** | | **45 corners** |

This matches the fleet-wide PVT convention used by this repo's siblings
(gf180-bandgap, gf180-pll: "−40/27/125 °C, ±10% supply, process corners"),
adapted here to name the process-corner set explicitly since this repo's own
`CLAUDE.md` does not yet state it. Every electrical claim recorded against
this spec must carry this full 45-corner matrix, or explicitly state and
justify why a subset was used instead — the same append-only,
justify-a-subset convention `sim/README.md` will document once simulation
work begins.

### 8.2 What gets measured, and against which section

| Quantity | Verified against | Method |
|---|---|---|
| Rise/fall time | §6 (4–20 ns, into 50 pF) | Transient simulation at each of the 45 corners, driver output into the specified load |
| Crossover voltage | §6 (1.3–2.0 V) | Transient simulation, same runs as above |
| Driver-output timing jitter | §8.2 limits below: within ±2.0 ns consecutive, within ±1.0 ns paired (USB 2.0 §7.1.13.1.1, quoted in [DR-0009](decisions/0009-driver-output-jitter-limit.md)) | Transient simulation, edge-to-edge timing variation across the corner set, at the D+/D− crossover points into the §6 50 pF load |
| Full-speed signal quality | §6 driver characteristics, checked as a set (rise/fall + crossover + monotonic single-zero-crossing transition) into the 50 pF load | Simulated waveform capture at each corner, checked against the numeric limits directly — **not** a formal USB-IF compliance eye-pattern mask overlay |
| D+ pull-up tolerance | §5 (±5% target) | DC/parametric analysis across the 45 corners |
| Receiver thresholds | §4 | DC/parametric analysis across the 45 corners |
| DRC / LVS | N/A — layout hygiene, not an electrical spec row | `klt drc` / `klt lvs`, clean required before signoff regardless of PVT |

**Decision, and the reasoning behind it: no formal eye-pattern compliance
mask.** The README draft's "eye diagram" entry is interpreted here as "the
driver's output signal quality, verified by simulation" rather than a
literal USB-IF Full-Speed Electrical Test Procedure eye-mask overlay. Two
reasons: first, the formal graphical eye-mask template with defined
geometry is, as best as this repo can determine without the physical
compliance document in hand, a USB-IF *compliance-testing* artifact rather
than a Chapter 7 numeric spec value, and this repo's own top-level README
already states "USB-IF compliance certification is out of scope... meeting
the electrical requirements in simulation is in scope; a certificate is a
different kind of artifact and this repo does not claim one." Second, the
numeric limits in §6 (rise/fall, crossover voltage, load) are themselves
sufficient to bound the same waveform shape an eye-mask would check, for
the purposes of a simulation-only signoff. If a later verification pass
finds the numeric-limits method insufficient (e.g., a corner passes every
individual numeric limit but the waveform is visibly non-conformant in a
way none of those limits catch), that is a trigger to revisit this
decision with its own record — not a reason to invent an unverified mask
geometry now.

**Jitter budget — amended by [DR-0009](decisions/0009-driver-output-jitter-limit.md)
(issue #249).** The 2026-08-10 text left this row without a number and made
that conditional on the limits being "pulled verbatim from the physical USB
2.0 specification text" (Chapter 7, source-jitter tables) before any `sim/`
record claimed a pass/fail against one. DR-0009 does that from *Universal
Serial Bus Specification, Revision 2.0*, §7.1.13.1.1 "Low-/full-speed Data
Source Jitter", quoted there with the Table 7-4 derivation: for full-speed
transmissions, the jitter time for any consecutive differential data
transitions must be within **±2.0 ns**, and within **±1.0 ns** for paired
transitions (JK to next JK, KJ to next KJ). Measured at the crossover
points of the data lines into the §6 test load, these are this block's share
in full — the source driver's own allotment, with source frequency tolerance
(§7) a separate Table 7-4 row. The measurement mapping is DR-0009 Decision 2.
What a pass means is bounded (DR-0009 Decision 3): the USB figure also covers
internal clock source jitter and noise, which `sim/driver-jitter` does not
model, so a simulated pass is evidence about the driver's buffer delay and
rise/fall mismatch only, and no claim made against this row may be worded as
covering the whole source. The specification's electrical tables also give a
looser whole-source total that includes frequency tolerance (TDJ1 ±3.5 ns to
next transition, TDJ2 ±4.0 ns paired), and §7.1.15.1 lets driver jitter be
traded against clock accuracy. This row is stricter than that total, so a
failure against it is not by itself USB 2.0 non-compliance. `sim/` records minted before this amendment carry
no limit by design and are not re-graded by it; the record graded against
these limits is a new one (DR-0009 Decision 5).

## 9. Supply

**Decision: confirmed, single 3.3 V supply, unchanged from the README
draft.**

| Rail | Voltage | Basis |
|---|---|---|
| Supply (single rail, both digital UTMI-side logic and analog front end) | 3.3 V | gf180mcu 3.3 V-class device flavor; matches USB FS driver/receiver voltage range (VOH 2.8–3.6 V with a pull-up regulated to 3.0–3.6 V, receiver common-mode 0.8–2.5 V) with margin |

**Rationale for a single rail (no split digital-core / analog-I/O rail, as
`sky130-usb2-phy` uses):** this block's digital logic (§2 — NRZI, bit
stuffing, line-state decode) is small relative to a full SIE, and gf180mcu
offers a 3.3 V-class standard-cell library suitable for that amount of
logic without requiring a separate lower-voltage core rail or the
level-shifters a split rail would need at the digital/analog seam. A single
3.3 V rail keeps the block self-contained (no second regulator/LDO
dependency handed to the integrator) and is the simpler, FS-optimal choice
per CLAUDE.md's general rule ("take the full-speed-optimal choice"). If the
digital logic later grows enough that a lower-voltage core rail becomes
worth its area/power savings, that is a follow-on decision, not a
retroactive change to this ratification.

## 10. Role and signaling rate

**Decision: both confirmed unchanged from the README draft.**

| Parameter | Ratified value |
|---|---|
| Role | Device (peripheral) only — no host, no OTG, no role switching |
| Signaling rate | Full-speed, 12 Mbps only — high-speed (480 Mbps) is explicitly out of scope (§1), not a stretch goal |

## 11. Signoff

**Decision: confirmed, restated precisely against §8.**

Signoff for this block requires:

- DRC and LVS clean (`klt drc` / `klt lvs`)
- §6's driver characteristics (rise/fall, crossover voltage) verified by
  simulation across the full 45-corner PVT matrix of §8.1, into the 50 pF
  test load
- §5's D+ pull-up tolerance verified by simulation across the same matrix
- §4's receiver thresholds verified by simulation across the same matrix
- The §8.2 driver-output timing-jitter limits (±2.0 ns consecutive, ±1.0 ns
  paired; USB 2.0 §7.1.13.1.1 via DR-0009) recorded by simulation across the
  same matrix, into the 50 pF test load
- Digital UTMI-side logic (§2) verified by a cocotb testbench, bit-exact
  against NRZI/bit-stuffing/SYNC/EOP/line-state behavior — the same
  bit-exact-UTMI-level floor `sky130-usb2-phy` set for its own digital half

## 12. Decision log summary

Every README draft row, resolved:

| Row | Outcome | Section |
|---|---|---|
| Role | Confirmed unchanged | §10 |
| Signaling rate | Confirmed unchanged | §10 |
| Digital interface | **Changed**: UTMI+ subset stretch dropped; UTMI confirmed; interface clock set to 12 MHz (was unstated in draft) with a flagged follow-on note | §3 |
| Supply | Confirmed unchanged, rationale for single-rail choice now recorded | §9 |
| D+ pull-up | Confirmed integrated + enable-controlled; **PVT-tolerance mechanism flagged as an open circuit-level decision**, not silently assumed achievable | §5 |
| Driver rise/fall | Confirmed unchanged, §7.3.2 citation attached per issue #1 | §6 |
| Crossover voltage | Confirmed unchanged, §7.3.2 citation attached | §6 |
| Reference clock | Confirmed 12 MHz ±0.25%; **crystal-less/SOF-trimmed stretch explicitly dropped** (not carried forward) | §7 |
| Receiver | Confirmed unchanged, thresholds now stated explicitly | §4 |
| Signoff | Confirmed, PVT corner list now fixed (was unstated in draft) | §8, §11 |

### 12.1 Post-ratification decision records

The table above closes out the README draft rows this document ratified.
Decisions taken **after** ratification — where design or implementation work
hit a trade-off that a Builder may not settle unilaterally — are recorded as
numbered files under [`spec/decisions/`](decisions/) rather than being folded
into the table above, so the ratification record stays exactly what it was.
None of them change a ratified value; any that ever needed to would be an
amendment to the relevant section, not a decision record.

| Record | Decision | Affects |
|---|---|---|
| [DR-0001](decisions/0001-dplus-pullup-switch-device-flattening.md) | **FLATTEN** `dplus_pullup`'s six `nf=10` pull-up switch devices to one device per drawn gate, so `klt`'s subckt-call → plain-element ingestion (`klt layout-plan` / `klt lvs`) can represent the block. Design-source representation only; §5's 1.5 kΩ ±5 % values are untouched, and the change is backed by a re-run of the full 45-corner §5 evidence proving electrical equivalence. Operator ruling on issue #56, 2026-09-05. Upstream tool gap: klayout-tools#1487. | §5 evidence trail (`sim/dplus-pullup-tolerance/`), `design/dplus_pullup.sch` |
| [DR-0002](decisions/0002-vendored-protocol-rtl-interfaces-and-dispositions.md) | Accepted (issue #84), executing the contract `sky130-usb2-phy`'s DR-0002 Decision 6 assigns this repo. **VENDOR** the four shared PDK-independent protocol transforms (NRZI encode/decode, bit stuff/destuff) byte-exact from the master under `rtl/common/`, pin them with a root `reuse.lock.json` checked in CI, and adapt at this repo's boundary (`usb_utmi_phy.v` and the testbenches) rather than editing the vendored bytes. Records a disposition for every pre-existing `rtl/` file. The transforms' USB-visible behaviour is unchanged, and §2/§3's block list, port set and 12 MHz single-clock architecture are untouched. | `rtl/common/` (new), `reuse.lock.json` (new), `scripts/reuse-check.py` (new), `rtl/usb_utmi_phy.v`, the deleted local transforms, `verification/`, `flow/request-usb-utmi-phy-synth.json` |
| [DR-0003](decisions/0003-rx-bit-sampling-vs-clock-tolerance.md) | **PROPOSED — direction selected, not ratified.** The RX samples once per 12 MHz clock, i.e. once per full-speed bit, so there is no sampling margin against a host running on its own reference: on a 864-case matrix every nonzero offset tested fails by 1024 post-SYNC bytes, every offset ≥ ±2500 ppm fails by 64 bytes in every start phase, and most failures are silent corruption rather than `RxError`. Records options A–D (A: oversample and resync on transition; B: bound packet length; C: tighten the device reference; D: accept and record); the operator selected **A, transition-resynchronized oversampling** (2026-10-19 ruling, issue #126) and authorized the docs-only revision (PR #546, merged 2026-12-08), which adds the phase-error budget, the proposed clock-source, interface and budget choices and the six gates before any RTL. 4x sampling at 48 MHz from an integrator-supplied clock (source S1) is carried as the reference case — the leading candidate, not a selected rate: the sample rate, clock source and owner, UTMI clock direction, reset path, EOP thresholds and budgets are not settled, and all six gates are open. Spec and RTL unchanged by this record. | Once ratified and implemented: §3 (single 12 MHz clock), §7 (reference clock), the pin table in DR-0004, `rtl/usb_utmi_phy.v`, `rtl/usb_sync_detector.v`, `rtl/usb_eop_detector.v`, `verification/` |
| [DR-0004](decisions/0004-digital-analog-pin-contract.md) | **PROPOSED** as to the items flagged for operator ruling; the pin table itself is a structural contract enforced by `scripts/check_pin_contract.py`. Fixes every digital↔analog seam pin and picks the full-speed-minimal option for each, with alternatives recorded: `PU_EN` ← `TermSelect & rst_n` (spec §5's enable-controlled soft-connect, which had no owner), a new active-high driver output-enable `TXOE` so the driver can go high-Z while the host drives the shared `DP`/`DM`, and the `trim[4:0]` port. Does not change the ratified spec, the RTL or the netlists. | `scripts/check_pin_contract.py` (the table it checks), `rtl/usb_utmi_phy.v`, `design/netlist/*.spice`; landed as follow-ups #112 (`pu_en`), #113 (`txoe` RTL), #114 (`TXOE` analog pin), #115 (`trim[4:0]`) |
| [DR-0005](decisions/0005-utmi-reset-reaches-vendored-tx-transforms-synchronously.md) | Accepted (wrapper-internal implementation decision; no spec row changes). Issue #130. The two vendored **TX** transforms' asynchronous reset port takes power-on `rst_n` only; UTMI `Reset` instead clears them through their canonical `bit_in`/`sof` inputs on the sampling edge, because UTMI signals are synchronous to the interface clock. Amends DR-0002 Decision 5 for TX (DR-0002 left unedited as history). Vendored bytes and `reuse.lock.json` stamps unchanged. | `rtl/usb_utmi_phy.v` (TX reset path), `verification/test_usb_utmi_phy.py` |
| [DR-0006](decisions/0006-utmi-reset-reaches-vendored-rx-transforms-synchronously.md) | Accepted (wrapper-internal implementation decision; no spec row changes). Issue #132. The same for the two vendored **RX** transforms — `rst_n` only on their asynchronous port, with `Reset` reaching them through forced `bit_strobe`/`bit_is_jk`/`bit_level` plus one new `rx_dec_mask` wrapper flop that hides the reset edge's own strobe — so UTMI `Reset` no longer reaches an asynchronous reset pin anywhere in this block. Amends DR-0002 Decision 5 and DR-0005 Decision 3 for RX; DR-0005 stays current for TX. | `rtl/usb_utmi_phy.v` (RX reset path), `verification/test_usb_utmi_phy.py` |
| [DR-0007](decisions/0007-retire-bootstrap-harness-counter.md) | **Proposed**, prepared under the operator's 2026-10-19 ruling on issue #207 (option 1: a *conditional* retirement that does not self-ratify). Retire the bootstrap `harness_counter` smoke vehicle — a counter with zero USB semantics added in #7 to prove the cocotb + Icarus + `klt` harness before any PHY logic existed — conditional on replacement coverage and evidence continuity, both established in the same PR (twelve surviving requests re-run 12/12 PASS; superseding smoke records minted; the `FallingEdge` sampling discipline moved into `verification/README.md`). Amends DR-0002 Decision 4's "kept, in-tree" disposition. No spec row, PHY RTL or vendored byte changes. The analog-statistical-rows record that once shared this number is now DR-0011 (DR-0012). | `rtl/harness_counter.v` and its testbench / request / synth-request files (removed), `verification/README.md`, `package.json`, `verification/records/functional-smoke/`, `verification/records/synthesis-smoke/` |
| [DR-0008](decisions/0008-stored-evidence-manifest-forward.md) | Accepted (evidence-storage policy only; no spec row, bound or tolerance changes). Issue #237. New corner-run evidence bytes are stored out of tree through `klt artifact put`; git keeps a per-run `manifests/artifacts/<experiment>-<record-id>.manifest.json` listing each object's name, size and sha256, plus the Markdown record. **Manifest-forward only** — already-committed evidence is not moved, rewritten or deleted, and manifests are themselves append-only. **Fail closed**: no broker or a failed put exits 10 and commits nothing. | `sim/run_corners.py`, `manifests/artifacts/`, `scripts/check_artifact_manifests.py`, `sim/check_records.py` |
| [DR-0009](decisions/0009-driver-output-jitter-limit.md) | **Accepted — ratified on merge of PR #592** by its EE and market key reviews (issue #249). Grade the §8.2 driver-output timing-jitter row against the USB 2.0 §7.1.13.1.1 full-speed source-jitter limits (±2.0 ns consecutive, ±1.0 ns paired), quoted from the specification text with the Table 7-4 derivation. No ratified value changes or is relaxed: the row had no number, and the amendment this PR makes to §8.2 (the row and its note), §11 and §13 closes the open item the 2026-08-10 text left. The evidence step (limits into `sim/driver-jitter`, re-minted envelope, citation, dropped gap, regenerated report) follows the merge under issue #249. | §8.2 driver-output timing-jitter row and note, §11, §13; `sim/driver-jitter/`; T1 item 5 |
| [DR-0010](decisions/0010-dplus-pullup-trim-resistor-grid-snap.md) | Accepted (operator ruling, issue #251). Draw the `dplus_pullup` trim resistors XR0..XR4 at 0.420/0.685/1.370/2.745/5.485 µm (0.005 µm grid; XR0 lengthened to clear SAB/PPLUS width) so the stream is DRC-clean. Layout-only: §5's 1.5 kΩ ±5 % is unchanged and re-verified on the 45-corner matrix. | `layout/analog/plans/dplus_pullup.json`, `sim/dplus-pullup-tolerance/` |
| [DR-0011](decisions/0011-analog-statistical-rows.md) | Accepted (classification only; no spec row, bound or tolerance changes). Issue #189, T1 item 6. Narrows `manifests/README.md`'s "no statistical row" claim to the **digital** partition and classifies §8.2's analog rows: the differential and single-ended receiver thresholds **are** statistical (input-pair offset is a matching quantity); the §5 ±5 % pull-up tolerance is statistical in principle but **not measurable on this PDK** (gf180mcuD ships `mis_r=0` in every `*_u` resistor subcircuit, so no fabricated mismatch model is injected — klayout-tools#355); edge-timing rows are not classified as statistical. Spec bounds are not widened to make a yield figure pass. | §8.2 row classification, `manifests/README.md`, `sim/diff-receiver-mc/`, `sim/se-receiver-mc/` |
| [DR-0012](decisions/0012-renumber-analog-statistical-rows-record.md) | Accepted (identifier bookkeeping only; no spec row, bound or tolerance changes). Issue #381. Renumbers the analog-statistical-rows record from DR-0007 to DR-0011 so every DR number names one decision, and removes `scripts/check_decision_records.py`'s duplicate-prefix exemption. The harness-counter record keeps DR-0007 (frozen evidence records cite it by path). | `spec/decisions/`, `scripts/check_decision_records.py`, citations of the analog record |
| [DR-0013](decisions/0013-single-se-receiver-cell.md) | Proposed. Issue #339. One single-ended receiver cell instantiated for D+ and D−, superseding the affected DR-0004 pin-table rows. | `design/se_receiver.sch`, `layout/analog/se_receiver.gds`, `sim/se-receiver-thresholds/` |

`scripts/check_decision_records.py` (run by `npm run lint`) checks that every
record under [`spec/decisions/`](decisions/) has exactly one row above, that
each row links to a record that exists, and that each record's `DR-NNNN` H1
matches its filename — so this index cannot silently drift from the directory
again.

The analog-statistical-rows record was renumbered from DR-0007 to DR-0011 by
[DR-0012](decisions/0012-renumber-analog-statistical-rows-record.md); DR-0007 now
names only the harness-counter retirement.

## 13. References

- USB Implementers Forum, *Universal Serial Bus Specification, Revision
  2.0*, April 2000 — Chapter 7 ("Electrical"). §7.3.2 (driver
  characteristics) is cited as directed by issue #1's own text; other
  section numbers in this document (§7.1.7.5 reset timing, §7.1.11 frequency
  tolerance, §7.1.13–§7.1.15 source jitter, Table 7-2 DC electrical
  characteristics) follow this repo's best current understanding of the
  standard Chapter 7 structure and are **explicitly flagged throughout this
  document as needing a spot-check against the physical specification text**
  — this ratification was performed without direct access to that text in
  this session (see the note under the document title). Every numeric value
  carried unresolved (the driver rise/fall matching percentage, the pull-up
  tolerance percentage, the source-jitter budget) is stated as an open item
  rather than an invented number, per this repo's own instruction not to
  transcribe from memory as if it were authority. One of those open items
  has since closed: the §8.2 source-jitter limits were quoted from the
  specification text (§7.1.13.1.1, Table 7-4) and added by
  [DR-0009](decisions/0009-driver-output-jitter-limit.md); the other two
  remain as stated.
- [`sky130-usb2-phy`](https://github.com/2AMLogic/sky130-usb2-phy)'s
  [`spec/usb2-phy.md`](https://github.com/2AMLogic/sky130-usb2-phy/blob/main/spec/usb2-phy.md) —
  sibling repo's ratified spec, read for harness/reasoning patterns (jitter
  budget honesty convention, decision-log structure) per CLAUDE.md's
  instruction to copy patterns, not scope. Its numbers are **not** copied
  into this document except where independently confirmed appropriate for
  this repo's narrower (device-only, FS-only, single self-contained block)
  scope.
- `gf180-bandgap` and `gf180-pll` (sibling gf180mcu canary repos) — source
  of the fleet-wide PVT corner convention adapted in §8.1.
