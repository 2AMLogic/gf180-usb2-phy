# DR-0003 — RX bit sampling vs. the §7 reference-clock tolerance

- **Status**: Proposed -- **direction selected, not ratified**. The operator
  selected option A on 2026-10-19 and authorized a docs-only PR for this
  revision on 2026-12-06 (issue #126). Nothing here is ratified: the sample
  rate, clock source, interface choices and budgets below are leading
  candidates and open gates ("Gates before any RTL"), and the ratified
  spec and the RTL are unchanged by this record.
- **Date**: 2026-10-08 (raised); 2026-12-07 (revised, issue #126);
  2026-12-24 (gate 1 budget added, issue #572)
- **Raised by**: Builder agent, issue #108; revised by Builder agent,
  issue #126; gate 1 budget added by Builder agent, issue #572
- **Evidence**:
  - [Independent-host rerun `20261017-030001-10a29e9`](../../verification/records/utmi-framing-functional/records/20261017-030001-10a29e9.md)
    (issue #108). The original [864-case matrix](../../verification/records/utmi-framing-functional/artifacts/20261008-210900-2875d57/usb-rx-clock-tolerance-matrix.json)
    is the reference copy.
  - [Input-synchronization rerun `20261017-030002-10a29e9`](../../verification/records/utmi-framing-functional/records/20261017-030002-10a29e9.md)
    (issue #123). [`20261009-123738-05087d5`](../../verification/records/utmi-framing-functional/records/20261009-123738-05087d5.md)
    is the original experiment.
  - [Shared-pad bus record `20261229-180628-39ca034`](../../sim/shared-pad-bus/records/20261229-180628-39ca034.md)
    (issue #572): receiver delays that the checked gate 1 budget reads.
- **Affects (once ratified and implemented)**: `spec/usb2-device-phy.md`
  §3 (single 12 MHz clock) and §7 (reference clock), the pin table in
  DR-0004, `rtl/usb_utmi_phy.v`, `rtl/usb_sync_detector.v` (header
  comment's bit-lock argument), `rtl/usb_eop_detector.v` (its thresholds
  are an open choice), `verification/`
- **Does not change**: the ratified spec, the RTL, any evidence record, or
  the full-speed-only / UTMI-boundary-only scope.

## Context

Spec §7 ratifies a 12 MHz reference at +/-2500 ppm, unsynchronized to host
SOF. The RX samples once per 12 MHz clock = once per full-speed bit, with
no oversampling and no clock/data recovery (`rtl/usb_sync_detector.v`
header: bit-lock "reduces to" SYNC recognition because the decoder "must
itself have been tracking"). That argument assumes the host bit clock and
the device sample clock are the same clock. The host transmits on its own
clock, so they are not.

Issue #108 added the first testbench with an independent host rate and
phase. Result (sampled grid, 864 cases, not a continuous envelope): zero
offset passes everywhere; **every nonzero offset tested (+/-1000 ppm and
beyond) fails at 1024 post-SYNC bytes; every offset of magnitude >= 2500
ppm fails at 64 bytes in every start phase; the +/-5000 ppm class (the
~0.5 % worst relative offset of two +/-2500 ppm clocks, exact ratios
1.0025/0.9975 and 0.9975/1.0025) fails some phases even at 8 bytes.**
Failures are mostly silent corruption (398 of 408 include a wrong byte;
295 of the 408 never raised `RxError`). Pass/fail did not depend on
payload pattern. +/-2500 ppm against a *nominal* device clock already
fails at 64 bytes. [Issue #604](https://github.com/2AMLogic/gf180-usb2-phy/issues/604)
tracks this open §7 failure through end-to-end verification.

Consistent mechanism: with bit period equal to the sample period there is
no sampling margin, so about one bit is dropped (host fast) or repeated
(host slow) per `1e6/|ppm|` bits from the starting phase. Full-speed data
packets are far longer than the tens of bits that survive.

The §7 tolerance row is itself flagged as an unverified standard citation;
that is not litigated here. Whatever the correct host tolerance is, any
nonzero value implies a finite tolerated packet length for this sampler.

### What the evidence is, and is not

The October independent-host rerun and the [rerun on the #582 RTL](../../verification/records/utmi-framing-functional/records/20261225-150010-1228a96.md)
both reproduced the original 864-case matrix byte for byte. The harness
completed and the measured PHY tolerance failure carries forward.

- **Result.** 456 of 864 cases pass and 408 fail (398 `corrupt_byte`, 6
  `extra_bytes`, 4 `truncated`); 295 of the 408 failures never asserted
  `RxError`. Pass/fail was identical across the three payload patterns.
- **The 1024-byte length is an engineering stress length**, not an asserted
  maximum USB packet size (the PHY treats all bytes as opaque).
- **A sampled grid, not a tolerance envelope.** Nothing is inferred between
  grid points, and the grid is not independent USB compliance proof.
- **A digital-model result.** It says nothing about analog metastability.

## Options (recorded 2026-10-08; A selected by the 2026-10-19 ruling)

- **A. Resync-on-transition with a sample clock above the bit rate.**
  Oversample the line (e.g. 4x or higher, clocked by an internal faster
  clock or PLL derived from the 12 MHz reference), and re-center the bit
  sampling phase on every J/K transition; NRZI plus bit stuffing guarantee
  a transition at least every 7 bit times, which bounds the free-running
  interval between resyncs, so the slip budget no longer scales with
  packet length. This is the standard full-speed approach and is
  full-speed-motivated (not HS). Cost: a clock above 12 MHz inside the
  block, which contradicts the §3 "single 12 MHz clock" architecture and
  needs a spec amendment; a new timing/area/power budget; a decision on
  where the faster clock comes from. Verification: this issue's matrix is
  the acceptance test and should pass at the endpoint ratios and 1024
  bytes.
- **B. Bound the supported packet length.** Declare the PHY correct only up
  to some maximum wire length at the §7 tolerance. The measured grid
  suggests the usable bound is below ~74 wire bits at +/-5000 ppm, i.e.
  roughly token/handshake-sized packets only, which excludes data packets.
  Even that is optimistic at some phases: 6 of the matrix's 216 one-byte
  cases (8-9 stuffed wire bits) fail with `extra_bytes` at +5000 and
  +5012.5 ppm, phase 1 eighth, in all three patterns
  and so does not make a USB device PHY. Listed for completeness; the
  evidence argues against it.
- **C. Tighten the device reference tolerance.** Does not help: the
  dominant term is the host's own offset, which the device cannot choose;
  the +/-2500 ppm-vs-nominal row already fails at 64 bytes.
- **D. Accept the limitation as-is and record it.** Leave RTL and spec
  unchanged and keep the failing record as the known-limitation evidence;
  the block then cannot claim §7 compliance and is not a functional
  receiver for real asynchronous hosts. Not recommended for a block whose
  point is to be finished and verified.

Recommendation (non-binding): **A**, because it is the only option that
makes the §7 claim true at packet lengths that matter; it is
full-speed-optimal in the sense that it adds only what 12 Mbps with
asynchronous clocks needs and nothing for high speed. The minimum
oversampling ratio and the clock source are the operator's call and should
be argued from this matrix.

That recommendation was written on 2026-10-08. Outcome: the operator
selected **A** on 2026-10-19 ("Rulings" below). B, C and D stay recorded
as the alternatives that were live. None is implemented.

## Rulings

**2026-10-19 (operator, attended fleet-decide; issue #126).** Pursue
transition-resynchronized oversampling, option A, to address reception
from independently clocked full-speed hosts. The authorized deliverable
was a concrete architecture proposal, not production RTL or final spec
ratification. Engineering must justify the sampling rate (4x was, and
remains, a candidate), the faster-clock source and owner, its
relationship to the 12 MHz UTMI clock, the clock-domain interface and the
timing/area/power budgets. That ruling approved no production RTL,
clock-generator implementation, simulation spending, final spec
ratification, merge or closure.

**2026-12-06 (operator, attended fleet-decide round 20261206-r27, slate
M; resolution recorded on #126 on 2026-12-07).** Option a: a docs-only PR
applies the proposed DR-0003 update (transition-resynchronized 4x
oversampling, external 48 MHz clock); then promote the implementation.
This revision is landed under that authorization.

**Settled:** the direction (option A), and that this record carries the
proposal. **Not settled:** the sample rate, the clock source and owner,
the UTMI clock direction, the reset path, the EOP thresholds and the
budgets. The 2026-12-06 ruling sequences promotion of the implementation
after this update lands; that promotion still follows the gates below, the
last of which is a separate approved implementation scope.

## Selected direction (proposed; not ratified)

**Option A: transition-resynchronized oversampling.** The receiver samples
the line with a clock above the bit rate, re-centers its sampling phase on
every J/K transition, and produces a bit strobe that feeds the existing
NRZI decoder, SYNC detector and destuffer. NRZI plus bit stuffing
guarantee a transition at least every 7 bit times, which bounds the
free-running interval between resyncs, so the slip budget no longer scales
with packet length.

**Direction, not a decision: transition-resynchronized oversampling
with an integrator-supplied fast clock** (source S1 below). The rate is
**not selected**; gate 1 determines it. 4x at 48 MHz, with the 12 MHz UTMI
clock a phase-aligned divide-by-four, is carried as the *reference case*
because it is the cheapest and matches OpenTitan, not because it clears
the budget (see below). For this 12 Mbps
full-speed-only receiver, re-centering at every J/K transition limits the
drift interval to 7 UI. In the phase model below, 4x is the first ratio
with positive margin when detection can be one tick late. It also lets
S1 use a lower-frequency external clock and a simple divide-by-four.

The full-speed-only `sky130-usb2-phy` ratifies a 12x minimum (144 MHz)
and a cycle-to-cycle jitter budget below 5% of one bit time (4.17 ns)
for its on-chip PLL. Its parameterized sampler also re-centers on each
transition. Its 12x sweep passed at 5.5% relative offset and first failed
at 6%, below the ideal 7.14% estimate (0.5 UI / 7 UI). That gap is
largely explained by the model below: at N = 12 with d = 6 and u = 1 the
sample lands in (0.500, 0.583] UI, leaving 0.417 UI to the nearer bit
boundary, and 0.417 / 7 gives 5.95%. That is inside the 0.5% sweep step
around the first failure at 6%, so the model reproduces that datapoint.
The 4x figure of 0.215 UI comes from the same model, but GF180's skew
and detection uncertainty are not covered by that datapoint, so measure
the GF180 margin. Gate 1 should evaluate reuse at the selected rate with
GF180's paired-input qualification and external clock assumptions.
OpenTitan's full-speed usbdev uses a 48 MHz input and adjusts sampling
on line transitions, establishing a precedent for that architecture.
Gate 1 determines whether the GF180 receiver, with its own skew and
detection uncertainty, has enough margin at 4x.

At 4x the modeled margin is 19.83 ns after the 1.0 ns clock allowance,
already 0.17 ns short of the Table 7-4 consecutive-transition budget
before acquisition drift or input skew. At 6x (72 MHz), the same model
gives 26.78 ns before acquisition drift. The checked budget below
("Gate 1 phase-error budget, checked") times `RXD` from the differential
crossover. On the receiver-only sweep at open_pdks `f6eeac7d`, the margins
are -8.65 ns at 4x and -1.70 ns at 6x. The loaded shared pad is unverified.
The first-bit SYNC distortion (±25 ns, five hubs) moves only
the idle-to-K edge (§7.1.7.4.1, printed p. 151; §7.1.14.1, pp. 162–163,
which advises synchronizing on later SYNC bits). Delaying only SOP by
25 ns shortens the first K from 83.33 ns to 58.33 ns, and the
unchanged K-to-J edge still leaves a full 83.33 ns to the next nominal
transition. A rule that re-centers on that K-to-J edge therefore sees
the ordinary margin above, and the distortion becomes a first-K
recognition question, handled under "Initial SYNC acquisition" below.
A candidate that retains the SOP phase through SYNC instead carries the
25 ns as a residual (about 5.2 ns short at 4x; at 6x, +1.36 ns at one UI
falling to -1.15 ns at seven UI of stress drift, before input skew. The
residual crosses zero near 4.3 UI, so it is positive margin only for
free-run intervals shorter than that, and negative at the seven-UI bound);
those residuals are specific to that rule, not to the rate. Gate 1
must show that a sampling rule closes at the chosen rate. The S1 frequency
follows that choice. Every figure costed at 4x in this
record (the 20.83 ns timing target, the area and power estimates, the
2-bit phase counter and the nominal 120-tick reset count) is a
reference-case estimate. Recalculate at the selected rate and derive the
EOP and reset thresholds from their gate 3 bounds.
[Sky130 PHY §4](https://github.com/2AMLogic/sky130-usb2-phy/blob/e0018f3498f3f586ae6df059da4da3f6d6f48f90/spec/usb2-phy.md#L62-L84),
[Sky130 sampler](https://github.com/2AMLogic/sky130-usb2-phy/blob/e0018f3498f3f586ae6df059da4da3f6d6f48f90/rtl/usb_bit_sync.v),
[measured offset sweep](https://github.com/2AMLogic/sky130-usb2-phy/blob/e0018f3498f3f586ae6df059da4da3f6d6f48f90/docs/bit-sync-budget.md),
[OpenTitan usbdev clocking](https://github.com/lowRISC/opentitan/blob/545460fd47010f37474c9911aa05645850e02ecc/hw/ip/usbdev/README.md#L49-L70).

No RTL, clock-generator or spec change follows from this record by itself.

## Phase-error budget (hand analysis; not simulated or measured)

Model (UI = one bit time, 83.33 ns at 12 Mbps): resample the phase on
every J/K transition; sample `d` fast ticks after the tick that first sees
the transition.

- **Host/device endpoints (USB 2.0 §7.1.11, printed p. 159).** The USB-IF
  base specification assigns ±500 ppm to hosts, hubs and high-speed-capable
  functions when transmitting at any speed. It assigns ±2500 ppm at full
  speed to full-speed-only functions. With this receiver using the
  ratified spec §7 reference tolerance of ±2500 ppm, the opposing
  host/device rate ratios are
  `1.0005/0.9975` (+3007.52 ppm relative offset) and `0.9995/1.0025`
  (−2992.52 ppm). Keep the wider two-clock grid for engineering stress
  and for the generic timing calculation that allows a ±2500 ppm source.
  [USB 2.0 specification, chapter 7](https://www.usb.org/document-library/usb-20-specification)
- **Engineering stress grid.** The historical grid takes *both* clocks to
  ±2500 ppm. The exact source-to-receiver ratios are `401/399` and
  `399/401` (+5012.53 and −4987.53 ppm). Six ones and the stuffed zero
  give at most seven data bit times between transitions. Using the larger
  absolute rate error gives a conservative bound of **0.03509 UI**
  (2.924 ns at nominal 12 MHz). The host/device endpoints above give
  **0.02106 UI** (1.754 ns) over the same interval.
- **Detection uncertainty `u`** (ticks): `u = 1` if every input flop
  resolves cleanly; `u = 2` if a flop that samples a transition near its
  clock edge may resolve one tick late. The 4x margin of 0.215 UI with
  `d = 1` is conditional on detection within two ticks. Later captures
  remain possible. Gate 1 budgets the combined rate over all three input chains: a late
  `rxd` transition mis-times the phase re-centering, while a late `rxdp` or
  `rxdm` sample mis-times line-state qualification (false or missed SE0/SE1)
  and breaks the same two-tick assumption for EOP detection.
- For a uniform fast clock, the sample point lands in `(d/N, (d+u)/N]` UI
  after the true edge, where N is the oversampling ratio. Choose `d` to
  maximize the distance from that interval to the nearer bit boundary.
  The table subtracts the seven-UI stress drift. Deduct the bounds on fast-clock
  jitter and effective line timing error from the result.

| Ratio N | `u = 1` margin | `u = 2` margin | Note |
|---|---|---|---|
| 2x | none | none | rejected: every sampling choice lands on a boundary |
| 3x | 0.298 UI (24.85 ns) | none | fails if late resolution is credited |
| **4x** | **0.215 UI (17.91 ns)** | **0.215 UI (17.91 ns)** | lowest ratio centered for `u = 2` (`d = 1`); same margin for `u = 1` (`d = 2`) |
| 5x | 0.365 UI (30.41 ns) | 0.165 UI (13.74 ns) | more margin only if `u = 1` holds; 60 MHz is awkward to derive |
| 6x | 0.298 UI (24.85 ns) | 0.298 UI (24.85 ns) | comparison at 72 MHz, before jitter and skew |

The phase budget also includes these terms.

- **DP/DM skew at the analog receiver outputs.** This needs a new RX
  requirement. Spec §8.2 covers paired and consecutive source-driver
  jitter on TX. Gate 1 must bound the DP-to-DM timing difference across
  the supported PVT and input conditions, then account for its effect on
  J/K detection and false SE0/SE1. #119's analog transient characterization
  supplies no such bound.
- **Host driver jitter and duty distortion.** Ratified DR-0009 sets the
  PHY's §8.2 TX limits from USB 2.0 §7.1.13.1.1: ±2.0 ns consecutive
  and ±1.0 ns paired, about 0.024 UI and 0.012 UI. Gate 1 uses the receive
  limits, which already include source and channel contributions.
- **Fast-clock frequency error.** A fast clock that is not locked to the 12 MHz
  reference adds about `7e` UI per free run (e = the clock's relative
  error), so e must stay below roughly 1 % to leave margin. An unlocked
  ring/RC oscillator is rejected: its PVT spread is far larger (typically
  +/-10–30 %, from general knowledge, not measured here). Under S1 `clk`
  is divided from `clk_fast`, removing this extra term. The host-to-device
  drift term still applies.
- **Fast-clock jitter under S1.** Propose a peak 1.0 ns cycle-to-cycle
  limit (absolute change between adjacent periods) and a peak 1.0 ns
  interval-error limit. For rising-edge times `t[i]` at the PHY pin and
  `T_fast` the mean fast-clock period at the operating condition, require
  `abs(t[i+k] - t[i] - k*T_fast) <= 1.0 ns` for every window of 1 to 28
  ticks at 4x (up to 7 UI). The interval bound covers phase error accumulated
  since the last phase reset. The divider alone cannot bound either form
  of jitter. Deducting 1.0 ns (0.012 UI) leaves 16.9 ns at 4x before line
  timing error. A 4.17 ns interval error would consume about 23% of the
  original 17.9 ns. OpenTitan specifies ±1 ns integrated over 1–7 bit
  periods. S1 needs separate pin measurements of adjacent-period change
  and interval error. Measure the latter for every window length from one
  tick through `7*N` ticks at ratio N. Gate 1 must confirm both limits.
- **Fast-clock duty cycle under S1.** Propose a high time of **45 to 55%**
  of each period at the PHY pin. It matters only to a scheme that samples on
  both edges, where it moves the falling edge by up to 5% of the period
  (1.04 ns at 48 MHz). The sibling PHY
  [sg13g2-usb2-phy](https://github.com/2AMLogic/sg13g2-usb2-phy/blob/9c5072b/spec/target-spec.md)
  (row IF-CLK) states the same range for its half-cycle 48 MHz capture, after
  its rising-edge 4x budget failed. That row is itself proposed, on another
  PDK, so it is a precedent for the number and not evidence for it. The
  limit is a pin limit: duty distortion added by the on-die clock tree is
  separate and unmeasured here (gates 1 and 4). A source guaranteed for
  40-60% high time, the range accepted by the TI TUSB1210 input, cannot
  guarantee the proposed both-edges limit. At 48 MHz that wider range
  would cost 2.08 ns per side and leave −0.31 ns on the recorded
  receiver-only skew, which misses the budget.
  S1 needs a pin measurement.
  [TI TUSB1210, §6.13](https://www.ti.com/document-viewer/lit/html/SLLSE09J/GUID-36088727-9851-4757-9BFF-056EEE8C0493)

**Receiver requirements can change the ratio.** Table 7-4 in USB 2.0
§7.1.15.1 (printed p. 164) gives separate allowances for consecutive and
paired transitions.

- At the receiver input crossover, the limits are **±18.5 / ±9 ns**
  (Table 7-9, TJR1/TJR2, printed p. 181). This includes source driver
  jitter, source frequency error and hub jitter. When varying source rate
  explicitly, include its displacement in that input allowance.
- In the receiver's time base, Table 7-4 adds **1.5 / 3 ns** for
  destination frequency tolerance over up to seven bit times for
  consecutive transitions and fourteen for paired transitions, giving
  **±20 / ±12 ns**. Table 7-4 budgets a separate 1.5 / 3 ns source
  contribution over those same intervals. Compare the sampler window
  before frequency deductions with those totals. For a clock-explicit
  check, stay within the input allowance at the line and model drift at
  the actual receiver clock. Use the endpoint and stress calculations
  above to check drift between resynchronizations.

At 4x the modeled window before frequency deductions is 0.25 UI. The
1.0 ns S1 interval allocation leaves 19.83 ns, already short of the 20 ns
consecutive budget before input skew. The 16.9 ns stress-grid result is
the residual after both clock offsets and the 1.0 ns clock allowance.

**Initial SYNC acquisition.** Two questions, kept separate. (1)
*Recognizing the first K.* Keep the ±25 ns first-bit sweep (five hubs at
±5 ns each; USB 2.0 §7.1.7.4.1, printed p. 151; §7.1.14.1, pp. 162–163;
TI SPRAAT5A FS15 lists the ±25 ns figure). The sweep moves the idle-to-K
edge, so the first K lasts 58.33 to 108.33 ns while the K-to-J edge
stays nominal. Gate 1 must show how the receiver recognizes a shortened
or lengthened first K: where the SOP-locked sample falls inside that
interval, with the 20.83 ns (4x) or 13.89 ns (6x) sampler spacing, the
clock allowance and input skew, and what the SYNC detector does if that
sample misses. (2) *Timing recovery on later SYNC bits.* Compute the
margin from the edge the receiver actually re-centers on (for
re-centering on the K-to-J edge, the 19.83 ns at 4x or 26.78 ns at 6x
margin above, with no first-bit deduction). Drift costs 0.25 ns per UI
at the host/device endpoints or 0.42 ns per UI on the stress grid,
counted over the actual interval between the re-centering edge and the
last edge used. If a candidate retains the SOP phase instead, subtract
the 25 ns, and label the resulting residuals (at 6x, 1.78 ns for drift
and skew; if the rule can free-run seven UI, about +0.02 ns and
−1.15 ns before skew) as specific to that rule. These are sensitivity
checks. Gate 1 must show the acquisition rule, its actual drift interval
and the remaining skew margin before selecting a rate.
[USB 2.0, chapter 7](https://www.usb.org/document-library/usb-20-specification)
and [TI SPRAAT5A, FS15/FS17/FS18](https://www.ti.com/lit/an/spraat5a/spraat5a.pdf).

## Gate 1 phase-error budget, checked (issue #572)

[`scripts/rx_phase_budget.py`](../../scripts/rx_phase_budget.py) computes the
budget above from the shared-pad and receiver-only measurements, and
[`scripts/test_rx_phase_budget.py`](../../scripts/test_rx_phase_budget.py)
pins each of its properties (`npm run lint` runs it). It changes no figure
in the hand analysis. With every skew set to zero it is an explicit
reproduction mode (`--zero-skew`, never a fallback) that returns this
record's 19.83 ns and 26.78 ns and its whole hand table. With the skew read
from a record the result differs, and **every verdict in this section is
provisional** for the reasons listed at its end. Nothing here selects a
rate, closes gate 1, or changes the RTL or the ratified spec.
The steady-state bit budget can close only on the loaded five-block
composite, `layout/analog/extracted/shared_pad_dut_extracted.spice`.
Measure both polarities from D+ = D− to `RXD` for all five stimuli at all
45 corners of spec §8.1. The replay requires a reviewed testbench path and
hash for that configuration. The receiver-skew bench instantiates only the
three receivers even with the five-cell library. The shared-pad bench
instantiates all five but times from D+. Neither qualifies. The submitter
and every worker must report the repository PDK revision, with a model-library
match for each worker and no conflicting stamp comparison. A negative margin rules
out a candidate under the measured conditions. Positive margins from the
receiver-only sweep, an incomplete grid or unverified models are diagnostic.

**Model.** The hand model, restated so the skew has a place to enter. With
`N` fast ticks per bit, strobe delay `d` and detection uncertainty `u` in
ticks, the data sample lands in `(d, d + u]` ticks after the transition as
the input synchronizer sees it. The early margin is `d` ticks after the
reference edge and the late margin is `N - d - u` ticks before the next bit
boundary. A both-edges scheme also loses the duty-cycle allowance from both
sides. The S1 interval bound costs 1.0 ns on each side once. For period
`P[i] = t[i+1] - t[i]`, the one-tick interval error is `P[i] - T_fast`.
Cycle-to-cycle jitter is `P[i] - P[i-1]`. Alternating periods of
`T_fast + 1 ns` and `T_fast - 1 ns` meet the interval bound for every
window but differ by 2 ns on adjacent cycles. Check both limits at the pin.
Receiver skew comes off the late side only, because the
reference edge opens the eye and the next transition closes it sooner or
later by the difference between the two polarities' receiver delays. The
shorter cell loses that difference whichever polarity it is, so the term is
its magnitude, not its sign. `d`
is chosen per candidate to maximize the Table 7-4 consecutive margin.

The Markdown report shows the Table 7-4 and clock-explicit margins. JSON
also includes the stress residual. **Table 7-4** gives the ±20 / ±12 ns
limits in the receiver's time base.
Source jitter, source frequency error and the destination's frequency
error are inside them (18.5 + 1.5 and 9 + 3 ns: Table 7-9 plus the
destination allowance) and are not subtracted. **Clock-explicit:** Table
7-9's ±18.5 / ±9 ns at the line plus the receiver clock's own drift, 7 UI
at 2500 ppm = 1.46 ns, for both patterns, because a rule that re-centers on
every transition never free-runs the 14 UI of a paired check. Its
consecutive margin is 0.04 ns more generous than Table 7-4's (1.46 ns of
drift against a 1.5 ns allowance) and its paired margin 1.54 ns more
generous, because Table 7-4's 3 ns covers that 14-UI free run. Neither
difference changes a verdict. **Stress:** the two-clock 401/399 residual, a
frequency-only figure and not a USB limit.

**Shared-pad measurements.** The five-block bus record
[`20261229-180628-39ca034`](../../sim/shared-pad-bus/records/20261229-180628-39ca034.md)
covers the extracted DUT (sha256 `4bd18b306422...`) at 45 corners. The
script verifies both the DUT and testbench hashes and requires every
measurement it uses to come from a passing corner. The host drives simultaneous
10 ns linear ramps between 0 and 3.3 V through 36 ohm on each pad. The
measurement cards trigger when each loaded pad crosses VDD/2. The batch
worker reported open_pdks `f6eeac7d` against the submitter's `c6d73a35`.
The record flags this revision mismatch and has no worker model hashes for
comparison. The
provisional margins below use the reported worker measurements.

| Shared-pad quantity | Range over 45 corners | Worst corner | Enters as |
|---|---|---|---|
| `RXD` rise/fall delay difference, D+-referenced (magnitude; fall lags rise at every corner) | up to 6.41 ns (maximum) | `ss_-40c_2.97v` | bench comparison only; not a budget input |
| False SE1 after J-to-K (`RXDP` fall minus `RXDM` rise) | unmeasured | — | SE0/SE1 qualification |
| False SE1 after K-to-J (`RXDM` fall minus `RXDP` rise) | unmeasured | — | SE0/SE1 qualification |
| False SE0 on J/K transitions | unmeasured | — | SE0/SE1 qualification |
| SE pair settling after `RXD` on J-to-K and K-to-J | unmeasured | — | qualification |
| SE0 at the SE outputs after the pad enters SE0 | 7.95 to 16.92 ns from J; 7.38 to 14.69 ns from K | `ss_-40c_2.97v` | EOP qualifier (gate 3) |

On J-to-K the record times `RXDP` falling from D+ falling and `RXDM` rising
from D− rising. To obtain the signed output interval, subtract the RXDM
delay from the RXDP delay and add `t(D+↓) − t(D−↑)`. The table lacks this
pad-crossing offset for J-to-K and its counterpart for K-to-J. The host
swing is fixed while VDD/2 varies by corner, and the pull-up loads D+ alone. The
record therefore supplies neither the order of the SE outputs nor their
settling time relative to `RXD`. Both require output crossings on a common
time base. The proposed receiver uses `RXD` for J/K timing and the SE pair
for line-state qualification. Only one pad changes on entry to genuine
SE0, so its pad-to-output delay is available in the last row.

**Time reference.** The USB jitter limits apply at the differential
crossover, where D+ equals D−, so the budget times `RXD` from that instant.
The D+ VDD/2 offset from the crossover changes sign with edge polarity, so
timing from D+ changes the width of the modeled bit cell. D+-referenced
figures are kept for comparison with D+-timed bench measurements and do not
enter any verdict.

**The loaded shared pad is unverified.** The five-block record times `RXD`
from D+ crossing VDD/2 and has no crossover-to-`RXD` columns, so its
contribution to the bit budget is unmeasured. Loading can affect the two
polarities differently. On the common 10 ns ramp at SS, −40 °C and 2.97 V,
the two committed records give 6.41 ns of D+-referenced asymmetry on the
loaded pad and 4.14 ns on the receiver-only DUT. This comparison points
toward less margin under load. Both polarities must be timed from D+ = D−
on the loaded pad to quantify the effect in the budget.
[Shared-pad record](../../sim/shared-pad-bus/records/20261229-180628-39ca034.md) ·
[Receiver-only record](../../sim/receiver-skew/records/20261229-180628-39ca034.md)

**Receiver-only measurements.** The worker executed open_pdks `f6eeac7d`
while the submitter used the repository pin `c6d73a35`. The record reports
`pdk_stamp_comparison: mismatch` and `runner_hash_unavailable` for the
model library. The 8.4798 ns asymmetry and all margins below describe that
off-pin run. The three-receiver DUT omits the disabled
driver and the pull-up. Its sweep pairs J-to-K and K-to-J at each combination
of edge time (4 or 20 ns, 10–90%) and crossover (1.3 or 2.0 V) at each of
the 45 corners, and repeats the 10 ns shared-pad ramp (`spb`). The budget
takes the absolute difference of the crossover-to-`RXD` fall and rise delays
at the same corner and stimulus. The script checks this record's DUT and
testbench hashes, and requires each record's rows to cover its declared
process × temperature × supply grid exactly once.
[Receiver-skew record](../../sim/receiver-skew/records/20261229-180628-39ca034.md)

At SS, −40 °C and 2.97 V, the 4 ns, 2.0 V case gives
`11.6339 − 3.1541 = 8.4798 ns` of asymmetry, the largest in the sweep. At
72 MHz with `d = 2` the Table 7-4 consecutive margin is −1.70 ns. The 20 ns,
1.3 V case, limiting when timed from D+, has +6.19 ns at FS, −40 °C, 3.63 V.

**Candidates.** Each row uses one strobe delay across the receiver-only
stimuli, chosen to maximize the smallest Table 7-4 consecutive margin. The
table charges the largest crossover-referenced asymmetry once. The first-K
column gives the SOP-only sensitivity described below. All margins are in ns.

| Candidate | Reference, divider | `d` | Early | Late | Consecutive (vs 20) | Paired (vs 12) | First K (SOP-only) | Steady-state bit budget (receiver-only; shared pad unverified) |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **4x, 48 MHz (reference case)** | 48 MHz, /4 | 1 | 19.83 | 11.35 | **-8.65** | -0.65 | -13.65 | does not close |
| 8 ticks, both edges of 48 MHz | 48 MHz, /4 | 3 | 29.21 | 20.73 | +0.73 | +8.73 | -4.27 | positive, diagnostic |
| 6x, 72 MHz | 72 MHz, /6 | 2 | 26.78 | 18.30 | **-1.70** | +6.30 | -6.70 | does not close |
| 8x, 96 MHz | 96 MHz, /8 | 3 | 30.25 | 21.77 | +1.77 | +9.77 | -3.23 | positive, diagnostic |
| 12x, 144 MHz | 144 MHz, /12 | 4 | 26.78 | 32.19 | +6.78 | +14.78 | +7.19 | positive, diagnostic |

The 4x and 6x candidates each have a negative steady-state margin
in at least one measured condition. The other three candidates have positive
modeled margins on the receiver-only stimuli; none is verified on the loaded
shared pad. Eight ticks from both edges of 48 MHz leave 0.73 ns after
the proposed 45–55% duty limit. Any additional duty distortion between
the pin and sampling flops consumes that margin. Gate 1 remains open.

**Clock cost.** Every candidate needs the S1 external clock and the §7 and
DR-0004 amendments; 72, 96 and 144 MHz also change the reference frequency
of the 48 MHz reference case. The nominal fast tick (20.83, 13.89, 10.42,
6.94 ns at 4x, 6x, 8 ticks and 12x) is shorter than the archived whole-PHY
critical period at `tt_025C_1v80` (23.47 ns) for every candidate. In the
both-edges case, the half-cycle path also pays for clock-tree duty
distortion. Gate 4 must time the selected partition.

The reference flop count under "Timing, area and power budgets" yields
2.94× baseline clock-pin edges per UTMI cycle for either 48 MHz scheme.
The 72, 96 and 144 MHz references yield 3.99×, 5.03× and 7.12×. Each fast
flop contributes one active clock edge per reference period. An added
bank of `n` falling-edge flops at 48 MHz would contribute another `4 × n / 69` of
baseline activity. Its size depends on the gate 4 mapping.

The 96 and 144 MHz candidates ask the integrator for two and three times
the 48 MHz reference respectively. The SAM D5x/E5x provides a 48 MHz USB
generic clock with on-chip clock recovery, and the TI TUSB1210 accepts
19.2 or 26 MHz with its own PLL. If gate 1 selects above 48 MHz, record
which required margin the 48 MHz option could not meet and the
integration cost of the selected reference.
[Microchip SAM D5x/E5x, §38.5.3](https://onlinedocs.microchip.com/oxy/GUID-F5813793-E016-46F5-A9E2-718D8BCED496-en-US-15/GUID-99666338-E59C-4F8B-BB43-26CBEF83A451.html),
[TI TUSB1210, §6.13](https://www.ti.com/document-viewer/lit/html/SLLSE09J/GUID-36088727-9851-4757-9BFF-056EEE8C0493)

**First K.** The SOP-only sweep under "Initial SYNC acquisition" holds the
closing K-to-J edge nominal and moves the opening J-to-K edge. The late
SOP case gives a 58.33 ns first K at the pad. The table deducts the `RXD`
asymmetry and the latest strobe, `(d + u)` ticks plus the proposed S1
jitter and any duty allowance. Table 7-4 measures a consecutive interval
from the previous transition, which here is the moved SOP edge. The
earlier calculation stacked the full ±20 ns allowance on the ±25 ns
displacement, counting the SOP shift twice and giving negative margins
for every modeled strobe even at zero skew. The SOP-only figures measure
sensitivity to that one edge displacement. First-K recognition stays open
until gate 1 tests an actual SYNC acquisition rule across legal edge
placements. Re-centering on a later SYNC edge (§7.1.14.1) starts the
steady-state timing check at that edge.

**How much the positive margins can absorb.** With the strobe re-optimized,
the maximum RXD asymmetry that meets the steady-state budget is 9.21 ns
for both edges of 48 MHz, 10.25 ns for 8x and 20.67 ns for 12x. The
receiver-only sweep samples four edge/crossover pairs and the 10 ns ramp.
With 8.48 ns already observed, another 0.73 ns of asymmetry would consume
the both-edge margin and 1.77 ns would consume the 96 MHz margin. The
D+-referenced comparison above motivates checking both against the loaded
bus. It supplies no crossover-referenced scale factor. Gate 1 still needs
the loaded sweep and mismatch data.

**Qualification at each rate.** The false SE1 sample count is unmeasured
for every candidate. It requires the both-high duration on the loaded bus.
False SE0 likewise requires the both-low duration.
The sky130 PHY observed both SE outputs low for up to 2.56 ns at
20 ns and 1.3 V crossover. Its ratified DR-0018 bounds each single-ended
output to within three `clk_144` cycles of `rxd`. That window uses a fixed
144 MHz clock and schematic sweeps at 1.3, 1.65 and 2.0 V. Here the clock
and line-state qualifier are still open. The rate decision depends on the
delay difference between consecutive `RXD` edges on the shared bus. The
disabled driver, pull-up and routing load both pads and can shift those
edges unequally, so the budget requires the extracted composite. The
gf180 sweep tests the §6 crossover endpoints to expose sensitivity to
edge rate and polarity. The receiver-only `spb` stimulus crosses near
1.65 V in both directions at an 8 ns edge time. The 4 ns and 20 ns edges
at 1.65 V and crossover-to-`RXD` delays on the loaded bus remain unmeasured.
The endpoint data alone cannot exclude a larger offset in the interior or establish a
qualification window. The sky130 schematic's largest SE offsets and both-high
interval grew from 4 ns / 1.3 V to 20 ns / 2.0 V. Here the measured
quantity is differential `RXD` rise/fall delay asymmetry. It peaks at
8.48 ns at 4 ns / 2.0 V and falls to 5.01 ns at 20 ns / 2.0 V (1.61 ns
at 20 ns / 1.3 V). The sibling's trend cannot bound gf180's loaded bus.
[Sibling receiver measurements, §7](https://github.com/2AMLogic/sky130-usb2-phy/blob/1b715d8f/docs/bit-sync-budget.md)
[DR-0018](https://github.com/2AMLogic/sky130-usb2-phy/blob/285125c2fd1faeb3e12bd91f9e36219f61f894c4/spec/decision-records/0018-single-ended-receiver-output-skew-window.md)

Whether a data strobe or UTMI
`LineState` can see a false SE0 or SE1 requires loaded-bus skew bounds
and the selected qualifier's timing. Genuine SE0 reaches the SE outputs
at the delays in the table. The record lacks SE0-to-`RXD` delay, which
gate 3 needs to bound the EOP qualifier.

**The committed matrix.** The script also models the current RTL sampler
(one sample per bit at 12 MHz) as a free-running grid with no window and
predicts each of the 864 cases of the
[original matrix](../../verification/records/utmi-framing-functional/artifacts/20261008-210900-2875d57/usb-rx-clock-tolerance-matrix.json)
from the host's edge times alone. A packet survives while every wire bit
whose mis-sampling changes the decoded output is sampled exactly once: the
SYNC and data bits, plus the two SE0 bits of the EOP together (the EOP
needs two SE0 samples), with a slip on the last wire bit harmless (a
repeated bit completes no byte and a dropped trailing stuffed zero removes
no data). The prediction matches all 864 cases: 456 pass and 408 fail, no
disagreement, and no verdict changes with the side on which a sample
landing exactly on a host edge is read (the 108 phase-0 cases, which the
matrix testbench itself does not claim). The matrix was measured on the
12 MHz RTL with ideal digital inputs and holds no oversampled data; it is
not evidence for or against any candidate above.

**Open, with what is missing.**

- *Metastability.* No characterized flip-flop data exists under `design/`
  or `sim/`. Missing: the selected GF180 synchronizer flop cell; its
  metastability constants (resolution time constant, aperture or
  setup/hold window) at each supported corner; the settling-time budget
  (fast tick less routing and setup) at the selected rate; the sample and
  worst-case toggle rates; and the agreed target late-event rate. Until
  they exist `u = 2` is an assumption on every row, and no late-event rate
  or MTBF is claimed.
- *Input conditions.* The shared-pad record covers one ramp and crossover,
  and lacks crossover-referenced `RXD` delays.
  The receiver-only sweep covers the endpoints of the §6 edge and crossover
  ranges. Closure on the loaded bus still needs edge and crossover coverage,
  including false SE0 and SE1, output transition durations and the
  synchronizer input threshold.
- *`RXD` in the differential range.* The receiver-only record resolves the
  correct J/K polarity at the two static 2.4/2.1 V and 2.1/2.4 V inputs.
  Dynamic timing across the differential range and the DR-0004 decision 4
  amendment that makes `rxd` a digital input remain open.
- *Mismatch.* The skew record declares "Statistical convention: N/A", so
  the asymmetry is corner-only. T1 item 6 does not let an analog partition
  claim `not_applicable`
  ([design-evidence tiers](https://github.com/2AMLogic/klayout-tools/blob/df2f981d/docs/design-evidence-tiers.md)),
  so any rate that rests on this term needs Monte Carlo mismatch evidence.
- *S1 limits.* The 1.0 ns jitter limits and the 45-55% duty-cycle limit are
  proposals of this record, not measurements. The duty distortion of the
  on-die clock tree, which the both-edges row also pays for, is not
  characterized.

Replay both inputs from the repository root. The arguments below are the
defaults. The JSON field `stimulus_table74_consecutive_ns` reports each
stimulus at the strobe used for the verdict. Use `--duty-allowance-ns`
to override the both-edges row's duty allowance.

```sh
python3 scripts/rx_phase_budget.py --json \
  --skew-record sim/shared-pad-bus/records/20261229-180628-39ca034.md \
  --receiver-skew-record sim/receiver-skew/records/20261229-180628-39ca034.md
```

## Faster-clock source, owner and UTMI relationship (proposed)

Do not assume ordinary synchronous logic can derive the faster clock from
the 12 MHz input. Its source has to be chosen and owned.

| Source | Owner | Cost | Disposition |
|---|---|---|---|
| **S1. External fast-clock input** and a related 12 MHz `clk` | Integrator supplies `clk_fast` at the PHY pin with the proposed ±2500 ppm tolerance. An integer divide by the selected ratio preserves the fractional tolerance at `clk`. The PHY or the integrator supplies the divide, subject to gate 3 | §7 clock amendment specifying frequency and jitter, and DR-0004 pin-table amendment | **Proposed source** with no new analog macro. 48 MHz, 20.83 ns and divide-by-four are the 4x reference values. Gate 1 selects the rate and divider |
| S2. 12 MHz input plus an on-chip x4 PLL | Block (needs an analog macro) | A PLL is a separate, large analog deliverable. No PLL design exists in this repo: `git grep -il pll -- design spec README.md` finds only this record and the spec's prose. The ratified spec (§8.1, §13) names `gf180-pll` as a sibling gf180mcu canary repo; whether it could supply a 48 MHz clock locked to the 12 MHz reference inside this block's budgets was not assessed here | Separately scoped dependency; do not fold it into an RX edit |
| S3. 12 MHz input plus 4-phase DLL/delay-line sampling | Block (analog, PVT-dependent) | Avoids a fast clock but needs PVT-stable delay taps | Not proposed |
| S4. Unlocked on-chip oscillator | -- | Fails the phase-error budget | Rejected |
| S5. Both edges of 12 MHz (2x) | -- | Fails the phase-error budget | Rejected |

**Proposed UTMI relationship (S1).** Start the gate 3 comparison with one
external reference and a PHY-generated divided UTMI output, following the
single-reference clocking precedent in OpenTitan. Compare the
integrator-generated, phase-aligned UTMI input. Gate 3 selects the
producer and specifies the aligned edge, permissible skew and reset
alignment so timing analysis can constrain the crossings as synchronous
paths. Either choice requires a pin-contract amendment. DR-0004's table
carries `clk` as a current,
integrator-owned row, and `scripts/check_pin_contract.py` requires every
module port to have a row, so a new clock port or a changed `clk` row is a
DR-0004 amendment.

## Interfaces and clock-domain transfer (proposed)

- **Differential data input (carries DR-0004 decision 4).** The two
  single-ended receivers cannot supply J/K data. At D+/D- = 2.4/2.1 V and
  2.1/2.4 V the differential polarity reverses (+300 mV to -300 mV) while
  both pins sit above the 2.0 V single-ended high threshold, so
  `rxdp`/`rxdm` read 1/1 for either polarity even at zero skew; USB 2.0
  §7.1.4.1 requires differential data reception across that range. The
  proposal therefore **uses `RXD` (the differential receiver output) as the
  sole source of J/K data** for the SYNC detector, NRZI decoder and
  destuffer, and keeps `rxdp`/`rxdm` for SE0/SE1 qualification only (EOP,
  bus reset, `LineState`). That reverses DR-0004 decision 4: `rxd` becomes
  a digital input and its pin-table row changes from `-` to a `current`
  digital port, a DR-0004 amendment that needs the operator ruling that
  decision already flags (spec §4 vs. `RXD` unused). Relationship to the
  SE0 path: a sampled bit is data only while the qualified SE state is not
  SE0; while `rxdp` and `rxdm` are both low the `RXD` value is ignored,
  and the qualified SE0 run (not `RXD`) ends the packet. Gate 1 bounds the
  `RXD`-to-SE edge skew in both directions, since the data strobe and the
  EOP qualifier now sit on different receivers. Verification at this
  boundary: drive `RXD` and the SE pair from a model that reproduces the
  2.4/2.1 V and 2.1/2.4 V reversal (SE pair 1/1 throughout), and check J/K
  polarity, edge timing and the J-to-SE0 and SE0-to-J transitions under
  the validation plan's skew sweep.
- **Fast domain (`clk_fast`).** Synchronize `rxd`, `rxdp` and `rxdm` with
  two flops per line (the structure #123 evaluated, which covered two
  lines; the `rxd` chain is added to its late-event accounting in gate 1).
  Qualify line state before detecting EOP. A J/K transition on the
  synchronized `rxd` re-centers the phase counter (0..3 at 4x), and the
  bit strobe at phase `d` feeds the NRZI decoder, SYNC detector and
  destuffer in the reference partition. This keeps consumption in the
  sampling domain and carries bytes and events across to UTMI. The
  [Sky130 RX top](https://github.com/2AMLogic/sky130-usb2-phy/blob/e0018f3498f3f586ae6df059da4da3f6d6f48f90/rtl/usb_rx_path.v#L80)
  also clocks its decoder, destuffer and framer fast and crosses to UTMI.
  Gate 4 checks GF180 timing for this partition and compares a fast
  front end with 12 MHz decoding. For that alternative, account for
  buffering sampled bits and preserving their order and arrival rate
  across the related-clock boundary.
- **Byte transfer.** The destuffer consumes stuffed zeros before byte
  assembly. Consecutive bytes can be 8–10 wire bits apart. Only the
  unstuffed 8-bit interval spans 7.96–8.04 UTMI `clk` periods on the
  historical stress grid. Size the transfer for the shortest interval
  (about 7.96 periods), since UTMI has no RX back-pressure. Hold each
  completed byte in a fast-domain register until the related UTMI clock
  captures it. Signal completion with a toggle and emit one `RxValid`
  strobe per toggle, with the corresponding `DataIn` stable at the link.
  Check that the vendored modules hold state between bit strobes, since
  `rtl/usb_sync_detector.v` assumes continuous input to the decoder.
  Preserve the locked files where their strobe interfaces suffice.
- **Error transfer.** The destuffer clears `stuff_err` on its next
  processing edge. At 4x the whole pulse can fall between UTMI edges.
  Latch an in-packet violation in the fast domain until the UTMI side
  acknowledges it. On first observing the pending error, UTMI asserts
  `RxError` for one `clk` cycle while `RxActive` is high. The error edge
  may coincide with `RxValid` (UTMI 1.05 §4.4), but `RxValid` must be low
  on every UTMI rising edge after it (§4.4). Treat the error as a packet
  abort (§§5.8-5.8.1): the same fast-domain latch that holds the
  violation also sets an `abort` state that discards, rather than
  delivers, any byte still pending in the transfer register and every byte
  completed afterwards, until the end of that packet. The destuffer may
  keep decoding, but no toggle is sent and no `RxValid` is produced while
  `abort` is set. Order packet end after delivery of any pending error,
  including a violation just before EOP; `abort` clears (together with
  `RxActive`) only at that packet's EOP or reset, so the next clean packet
  starts with no inherited error or abort. Re-arm for the next violation
  and clear transfer state on reset in both domains.
- **RxActive, EOP and bus reset.** For a persistence qualifier, let
  `F` be the longest false SE0 run and `G` the shortest genuine EOP SE0
  run, in consecutive samples at the qualifier input. Bound both at the
  selected rate across phase, clock tolerance/jitter, allowed DP/DM skew
  and unequal capture within the gate 1 assumption. Include transition
  SE0 up to 14 ns (§7.1.4). An integer threshold `q` must satisfy
  `F < q <= G`, with return to J qualifying a single EOP. At 48 MHz an
  82 ns pulse spans 3.94 nominal periods and can yield just three samples
  even before unequal capture. If the bounds overlap, revisit the
  qualifier, capture scheme or rate. The current bus-reset threshold is
  2.5 µs (30 `clk` periods, nominally 120 fast ticks,
  `rtl/usb_eop_detector.v`). The new EOP/reset thresholds and whether
  `usb_eop_detector` keeps its `clk`-rate input are open choices.
- **Reset.** UTMI `Reset` and `rst_n` need a fast-domain reset path that
  keeps the synchronous contract of DR-0005 and DR-0006 (UTMI `Reset`
  reaches the transforms on the sampling edge, never an asynchronous
  reset pin). Open.
- **TX.** Unchanged, in the 12 MHz domain; no TX timing change is proposed.
  How RX behaves during the device's own TX was not traced here, and gate 3
  owns it (below). The baseline RX pipeline is not `txoe`-gated:
  `rx_receiving` is armed from `sync_next` and cleared only by `eop_pulse`
  or `bus_reset` (`rtl/usb_utmi_phy.v:605-621`), and `txoe` only enables the
  driver (`rtl/usb_utmi_phy.v:490`). The baseline was traced later (issue
  #580, next section); the fast domain is still untraced.

## RX during the device's own TX: the present 12 MHz pipeline (issue #580)

Evidence for gate 3. It is the behavior of the **baseline** RTL, not of the
proposed fast-domain receiver, so gate 3 stays open for the fast domain.
The counts are asserted by `verification/test_usb_utmi_rx_during_tx.py`
(RTL, zero delay; run by `npm run test`).

**Line model.** `txdp`/`txdm` of each clock cell are copied to `rxdp`/`rxdm`
in the middle of the same cell and sampled at the edge that ends it. There
is no wire, driver or receiver delay and no skew, and the counts depend on
this. One clock is one bit time. Clock 0 is the first cell with `txoe` high
(the first SYNC K); "rises at n" means the output first reads 1 in cell n,
"falls at n" that it first reads 0 there.

**The receiver reports the device's own packet as a received packet.**

| Device packet | `TxReady` reads 1, `txoe` high | First SE0 | `txoe` falls | `RxActive` rises / falls | `RxValid` pulses | `RxError` |
|---|---|---:|---:|---|---|---|
| one byte (`0x55`) | 14 | 16 | 19 | 10 / 20 | 19 | never |
| bit stuffing (`00 FF FF 3C 01`) | 14, 23, 32, 40, 48 | 50 | 53 | 10 / 54 | 19, 28, 37, 45, 53 | never |
| long (64 bytes, `(7i+3) mod 256`) | 14 + 8i (i = 0..35), then 304 + 8i (i = 0..27) | 522 | 525 | 10 / 526 | 19 + 8i (i = 0..35), then 309 + 8i (i = 0..27) | never |

- Each byte's `RxValid` comes 5 clocks after the `TxReady` cell listed for
  it.
- At the end of the packet, `RxActive` falls 4 clocks after the first SE0
  cell and **1 clock after `txoe` falls**. The last `RxValid` is in the
  clock where `txoe` falls. So `txoe` alone does not mask the echo: the last
  byte and the end of `RxActive` arrive after the driver is released. An
  integrator ignores the whole `RxActive` episode that opens while `txoe`
  is high.

**Turnaround.** The gap is the number of idle J bit times between the last
cell of the device's EOP (its J, the last cell with `txoe` high) and the
host's first SYNC K. Gaps 0 to 16 were swept with host packet `69 FF 00 FC`,
checking every byte.

| Device packet | Last data level | Smallest gap received whole (and all above, to 16) |
|---|---|---:|
| one byte | K | 0 |
| bit stuffing | J | 0 |
| long | K | 0 |

When first traced (#580), the host packet was missed whole at gap 0 after a
packet that ends on K: no `RxActive`, `RxValid` or `RxError`. The EOP's J
decodes as a 0 there, so `usb_sync_detector` saw eight 0s before SYNC's 1 and
restarted too late. #582 makes the detector hold its match through a longer
run of 0s, and the table above is the behaviour after that change. It is RTL
simulation; the committed gate-level netlist predates the change. The USB 2.0
§7.1.18 minimum inter-packet delay of 2 bit times would put gap 0 out of
bounds; that figure is **not verified** against the primary text, and `spec/`
has no minimum-gap row.

Negative control: with J in place of the device's two SE0 cells, no swept gap
delivers the host packet. `RxActive` stays high from the device's packet
through the host's SYNC, and only one `RxActive` episode is seen.

**UTMI `Reset` abort.** `Reset` was raised in every clock of the one-byte and
bit-stuffing transmissions (SYNC through the EOP J), for 1 and for 3 clocks.
Raised in clock n, `txoe`, `RxActive`, `RxValid` and `RxError` all read 0
from clock n + 1. Bytes whose `RxValid` was at n or earlier have been
delivered and no others follow. A host packet sent after an idle line is
received whole. The long packet and short gaps after an abort were not swept.

## Input synchronization: what #123 measured, and what it cannot show

Issue #123 compared two independent flops on `rxdp` and two on `rxdm` in
a test-only wrapper with the unwrapped baseline. The original record
`20261009-123738-05087d5` has four stale inputs: the PHY top, the wrapper
testbench, the clock-tolerance test and its shared helper. The supersession
chain includes reruns after the RX reset-path change and wrapper changes.
The latest measured rerun, `20261017-030002-10a29e9`, matches all 15
input hashes at this revision and carries the original characterization
outputs forward byte for byte. Its scope is a digital experiment with the
existing 12 MHz sampler, so evaluating 4x reception still requires the
validation plan below.

Measured, in zero-delay RTL:

- **Latency.** Across the grid, the `RxActive` rise, the first `RxValid`
  and the `RxActive` fall are each exactly baseline + 2 clocks in all 588
  cases that pass in both designs; the grid summary compares those three
  edges only. A separate zero-offset, half-cycle-phase control checked
  every `RxValid` strobe in three eight-byte packets (`ones`, `zeros`,
  `mixed`) as baseline + 2. In that control the intervals were eight
  clocks for `zeros` and 9, 9, 10, 9, 9, 10, 9 for `ones`. The grid
  compares only the three named edges at other offsets and phases.
  [Archived latency control](../../verification/records/utmi-framing-functional/artifacts/20261009-123738-05087d5/controls.json)
- **Frequency slip is not corrected.** Baseline and candidate both pass
  588 of 1080 grid cases and fail 492; 349 of the failures never raised
  `RxError`; pass/fail is identical case for case. The wrapper's baseline
  subset reproduces the 864-case matrix in all 864 cases. **A two-flop
  synchronizer leaves this record's accumulated frequency slip
  unresolved.**
- **Paired-input skew.** Independent chains add no protection against
  inter-line skew and no extra harm. Without injection a manufactured
  SE0/SE1 run never exceeds one sample, so no premature `eop` (it needs
  two SE0 samples) and no `bus_reset` occurred in any skew-only case.
- **Unequal capture.** With one extra capture flop on one line (a
  one-clock skew on every transition), the injection self-check (one
  mixed eight-byte packet, zero input skew, half-cycle phase) manufactured
  21 SE0 and 22 SE1 samples on DP alone, and none with both lines
  injected or neither. Those zero counts hold only at zero input skew. In
  the skew sweep, DP-only injection dropped all 750 packets at SYNC. The
  sweep also shows that input skew alone can manufacture SE0 or SE1
  without injection: for `ones` at phase `-1tick` with skew
  `all:J->K:dp-leads:T/8`, both `candidate` and `candidate+inj_both` had 9
  manufactured SE0 samples and no coincident host edge, and each of those
  variants had 120 noncoincident rows with manufactured SE0 or SE1.
- **False EOP at 12 MHz.** With DP-only delay and DM leading K→J by T/8,
  four of 30 cases had an EOP pulse count different from one in each
  sweep (all transitions and payload only). At `-1tick`, both `ones` and
  `mixed` had two-sample false SE0 runs with zero coincident host edges.
  They produced six and ten EOP pulses respectively. Gate 3 derives its
  threshold in ticks of the selected clock.
- **Missed EOP with DM-only injection.** The same sweep's `candidate+inj_dm`
  rows (750) show the opposite failure: 702 had zero EOP pulses (the EOP
  was missed), 8 had exactly one, and 40 had 2, 5, 6, 7 or 8 pulses (8
  rows each). The `candidate+inj_dp` rows (750) split 718 with one pulse,
  16 with six and 16 with ten, which is the false-EOP slice above. Gate 3's
  `G` bound (the shortest genuine EOP SE0 run that must still qualify)
  turns on this missed-EOP mode as much as on the false-EOP one.
  [Archived skew sweep](../../verification/records/utmi-framing-functional/artifacts/20261009-123738-05087d5/skew-injection-sweep.json)

Limits of that experiment:

- The injection is a deterministic digital stand-in for unequal capture,
  **not a metastability model**. Every flop resolves cleanly in zero-delay
  RTL. **Digital simulation cannot measure analog metastability or MTBF**,
  and no record here claims either.
- Cases where a host line event lands exactly on a DUT rising edge are
  scheduler-dependent and not claimed (108 of the 1080 grid cases).
- It does not bound analog inter-line skew at the receiver outputs.

#123 left four questions open for this record. The proposal treats them as
follows, without deciding them:

1. *Whether a synchronizer is needed at all.* The proposal keeps one
   2-flop synchronizer per line, now sampled by `clk_fast` (previous
   section).
2. *Independent chains, coherent paired capture, or a qualifier.* Paired
   line-state qualification after the independent chains is a candidate.
   Gate 3 must show it can reject the longest manufactured SE0 and
   preserve the shortest EOP before choosing a rule.
3. *Clock domain and owner.* The fast domain, inside the block; the clock
   itself is the integrator's under S1.
4. *Bounding analog inter-line skew.* Open; it is part of gate 1.

## Timing, area and power budgets (proposed)

| Budget | Proposal | Basis | Unresolved |
|---|---|---|---|
| Timing | Close setup and hold at every spec §8.1 corner with the S1 clock uncertainty and related-clock constraints. The fast-period target is 20.83 ns at 4x (**unsubstantiated:** no recorded slack covers the 14 migrating flops at that period) | The 20.83 ns figure is the selected S1 period (48 MHz). The 12 MHz baseline STA below records no slack for those flops | Map and time the candidate RX paths and crossings, including clock uncertainty and pin-to-pin skew. Compare the 12 MHz decode alternative if the fast partition misses timing |
| Area | **No ceiling set; deferred to gate 4.** A +25% allowance (about 3,196 µm²) is not proposed, because the baseline's own cell mix breaches it. Excludes a clock generator | Planning range, derived below: about 2,942 µm² if the added logic needs only 30 combinational cells (that count has no derived basis), about 4,817 µm² (+37.7%) at the baseline's combinational-to-sequential ratio | Synthesize the chosen sampler, including any additional byte buffering and reset logic, then set the ceiling from mapped results (gate 4) |
| Power | **Unsized.** Compare at matched PVT, voltage and sustained full-speed RX traffic, including the internal clock tree and excluding the external clock source | Archived STA estimates at 12 MHz and reference-partition clock-pin edge counts below | Establish a workload-matched baseline and clock-power breakdown, then set an integrator-approved ceiling in mW at the selected rate (gate 4). Verify with post-layout activity in the implementation follow-up |

The [archived post-layout STA](../../verification/records/post-layout-pvt/records/20261015-011505-32db02a.md)
reports whole-PHY fmax of 42.6164 MHz at `tt_025C_1v80` and 17.3513 MHz
at `ss_125C_1v62`. The extracted slow-corner worst path runs from
`_357_` to `_356_`, which the [mapped DEF](../../layout/digital/usb_utmi_phy.def)
identifies as TX state flops `tx_state[2]` and `tx_state[1]`. That path
stays at 12 MHz, so the one recorded `ss_125C_1v62` setup path (25.7004 ns
slack against the 83.333 ns period) belongs to a domain this change does not
touch. No archived STA path reports slack for any of the 14 migrating RX flops
at 20.83 ns, so the Timing target is marked unsubstantiated, as the Power row
is marked unsized. The existing STA leaves fast-domain RX timing open.
Gate 4 must identify which candidate paths need one fast period, prove
the launch and capture enables for any multicycle exceptions, and time
the retimed paths and crossings at the selected rate.

The same STA estimates 0.1430 mW at `tt_025C_1v80`, 0.1188 mW at
`ss_125C_1v62`, and 1.4819 mW at `ff_n40C_5v50` for the existing PHY.
The [STA request](../../verification/records/post-layout-pvt/artifacts/20261015-011505-32db02a/request-sta-corners.json)
uses an ideal 83.333 ns clock and supplies no sustained-RX activity
trace. These default-activity estimates record the existing PHY across
corners. Gate 4 needs sustained-RX activity for both designs and a clock
power breakdown to size the ceiling.

For the 4x reference partition, the mapped DEF has 3 decoder, 5 SYNC
detector and 6 destuffer flops that would move from 12 MHz to 48 MHz.
Count those 14 migrated flops, 22 added fast flops, 4 added slow flops
and the other 55 baseline flops at 12 MHz. That gives
`(55 + 4 × 14 + 4 × 22 + 4) / 69 = 2.94` times the baseline
clock-pin edges per UTMI cycle before any other RX state moves. Gate 4
must recount after mapping the selected partition. A total-power ceiling
also requires clock-tree capacitance, switched data loads and leakage.

At 6x (72 MHz, 13.89 ns period), the same count gives
`(55 + 6 × 14 + 6 × 22 + 4) / 69 = 3.99` times the baseline clock-pin
edges per UTMI cycle, 35% above the 4x figure. The 20.83 ns timing target
becomes 13.89 ns for the same 14 migrating flops, and the phase counter
widens from 2 to 3 bits (one more flop, about 81 µm² at the baseline
average, not included in the 26-flop planning count). This is a
count-based estimate only, with no STA or synthesis behind it; gate 4
must cost the selected rate. Each budget figure above remains a 4x
reference case.

Market context for gate 4: the TUSB1106 lists 6–8 mA operating and
2.3–2.5 mA I/O supply current in full-speed TX/RX. The TUSB1210 lists
31.7 mA typical across its supplies in synchronous full-speed operation.
These cover an analog transceiver and a full mixed-signal PHY with
different rails and test conditions, respectively. Use these figures
for system-level comparison, and derive the digital-only ceiling from
the workload-matched GF180 results.
[TI TUSB1106, electrical characteristics](https://www.ti.com/lit/ds/symlink/tusb1106.pdf)
and [TI TUSB1210, Table 9-2](https://www.ti.com/lit/ds/symlink/tusb1210.pdf).

The [mapped baseline](../../verification/records/synthesis-smoke/records/20261015-011500-32db02a.md)
has 330 cells and 12,782.6496 µm² of area. The
[`20261020-033001-4be8f5b` bookkeeping record](../../verification/records/synthesis-smoke/records/20261020-033001-4be8f5b.md)
pins that synthesis result. The measured baseline averages 81.48 µm² per
sequential cell (5,622.2208 µm² / 69) and 27.43 µm² per remaining cell.
For planning, allow 14 fast-control flops (6 input synchronizers, two per line for
`rxd`, `rxdp` and `rxdm`, 3 for line qualification and edge history, 2 for
the phase counter, and 3 for strobes and reset state), 8 byte-staging
flops, 4 transfer-control flops (26 flops in all) and 30 combinational
cells. At the baseline averages those cost about 2,119 µm² and 823 µm²,
respectively, 2,942 µm² in total. The 30-cell count is a placeholder with no
derived basis. The mapped baseline has 330 cells, 69 of them sequential, so
261 are combinational, a 3.78 combinational-to-sequential ratio. Applying that
ratio to 26 added flops gives about 98 combinational cells (26 × 3.78 = 98.3). At
the baseline averages (27.43 µm² per combinational cell) the total is
about 2,119 + 2,698 = 4,817 µm², which is +37.7% of 12,782.65 µm². Whether the
added partition is lighter in logic than the baseline mix is not shown here.
The earlier +15% allowance (1,917 µm²) would already be exceeded by the flops.
A +25% ceiling (3,196 µm²) would leave only about 254 µm² over the 30-cell
estimate, 9.3 combinational cells, and would be breached by the ratio-based
figure. So this record sets no ceiling: the estimate range above is planning
input only, and gate 4 sets the ceiling from mapped results. The per-flop average
blends 56 plain `dffq` with 13 reset or set flops (11 `dffrnq`, 2 `dffsnq`), so a different mix shifts the
estimate. Gate 4 reviews the
estimate using the mapped baseline. The implementation must verify the
chosen ceiling with its own mapped results.

## Gates before any RTL

No RTL is merged into `rtl/` before all six close. The EOP/reset thresholds
are also undecided and are settled with gate 3.

*Candidate evidence for gate 4 (ordering).* Gate 4 needs mapped timing,
area and activity for a candidate RX partition that does not yet exist,
and the implementation issue is filed only after the budgets are
ratified. Two kinds of evidence are therefore kept apart. **Provisional
budgets** are set at gate 4 from the archived 12 MHz baseline (STA,
synthesis, cell mix) plus a candidate netlist from a separate,
operator-authorized *feasibility* issue. That issue is not the
implementation issue: its output is evidence only (a throwaway candidate
netlist, its synthesis and STA reports and a short activity run, kept
under `verification/`, never in `rtl/`), it ships no behavior and it
does not start before gates 1–3 name the rate and partition. The
**implementation sign-off** measurements, with the finished sampler,
post-layout extraction and the validation-plan activity, are the later
checks listed in the validation plan. Provisional budgets can be revised
by that sign-off, with a decision record saying why.

1. **Primary-source USB limits and the updated phase budget.** Use the
   USB-IF values checked above for §7.1.11, Table 7-4 and Table 7-9, and the
   first-bit SYNC distortion of §7.1.14.1 with its printed page and per-hub
   allowance.
   At the host/device endpoints (`1.0005/0.9975` and `0.9995/1.0025`)
   and the two-clock stress endpoints (`401/399` and `399/401`), show
   the margin for consecutive and paired edges using the clock
   accounting above. Check first-K recognition under the ±25 ns first-bit
   sweep separately from timing recovery on later SYNC edges, using the
   edge the rule re-centers on for the latter. Compare a 48 MHz-compatible candidate (for example, a
   different sampling rule) with any higher-rate candidate. Include
   clock generation and distribution cost for each candidate requiring
   a new reference frequency.
   Bound RX DP/DM skew from USB transition limits and GF180 receiver
   characterization. Bound the `RXD`-to-SE-pair skew the same way, show
   that `RXD` resolves the correct J/K polarity across the §7.1.4.1
   differential range (including 2.4/2.1 V and 2.1/2.4 V, where the SE
   pair reads 1/1), and settle the DR-0004 decision 4 amendment that makes
   `rxd` a digital input. Include the S1 frequency tolerance and both jitter
   limits. Select the rate and S1 divider only if the combined budget
   closes for the relevant transition patterns. The phase-error part of
   this gate is computed by `scripts/rx_phase_budget.py` (issue #572), with
   the proposed duty-cycle limit for a both-edges scheme; see
   "Gate 1 phase-error budget, checked" above. The 4x and 6x rows miss
   the steady-state budget across the measured conditions. At 6x the
   receiver-only sweep reaches −1.70 ns, and the loaded shared pad is
   unverified. The three faster tick rates have positive diagnostic margins
   on the off-pin receiver-only stimuli. Eight ticks from both edges of
   48 MHz leave 1.04 ns less steady-state
   margin than 8x at 96 MHz. First-K recognition awaits validation of the
   acquisition rule.

   Set an acceptable system rate (events per operating hour) for any of the
   three input chains (`rxd`, `rxdp`, `rxdm`) to deliver a transition later
   than the two-tick assumption.
   For each selected GF180 synchronizer flop, use characterized
   metastability parameters, a conservative settling-time budget including
   routing and setup, sample frequency and worst-case input toggle rate. Evaluate
   all three chains at each supported PVT corner. The sum of the three
   per-chain late-event rates bounds the system rate without assuming
   independence.
   Require that bound to meet the agreed target. Missing characterization
   or a missed target leaves the gate open. The MTBF estimate quantifies
   the residual risk in the 0.215 UI calculation.
2. **Clock source.** Operator choice between S1 and S2, with the §7 and
   DR-0004 amendments it implies.
3. **UTMI clock direction, reset and EOP.** Set the clock producer,
   divider phase/skew and reset alignment, and define the fast-domain
   reset path for UTMI `Reset` and `rst_n`. At the selected rate, derive
   `F` and `G` from the gate 1 bounds. Require zero false EOPs and exactly
   one EOP for 82–250 ns SE0 followed by J across sampling phases, including
   a stretched last data bit (§§7.1.9, 7.1.13.2, 7.1.14). Trace RX behavior
   during the device's own TX, covering `RxActive`, the abort latch and
   SE0 qualification now in the fast domain: state what the receiver sees
   while the device drives, and add the matching validation item. Check the reset
   threshold in elapsed time at the fastest allowed clock and earliest
   detection phase against §7.1.7.5 and Table 7-14 (2.5 µs minimum).
4. **Budgets.** Map and time the chosen RX partition at the selected rate
   and use the baseline synthesis and timing evidence to ratify timing
   and area targets. Recount baseline and added flops by domain. Report
   baseline active digital mW and its clock-power fraction, then estimate
   candidate mW for the same voltage, corner and sustained RX traffic.
   Use both to set an integrator-approved active digital power ceiling.
   Report external clock-source power separately.
5. **Reviews.** Engineering and market review, through the `ratification/`
   review lane's EE and market keys.
6. **Ratification and scope.** Final DR/spec ratification, and a separate
   approved implementation scope.

## Validation plan for the gated implementation issue (not filed)

Draft title for the follow-up: *Implement transition-resynchronized RX
oversampling (gated on DR-0003 ratification)*. It is filed only after the
clock, rate and budget choices are ratified, as its own approved scope.
Its plan is preserved here so the acceptance grid is not lost:

- [ ] Re-run the historical 864- and 1080-case grids, preserving their
  opposing ±2500 ppm clocks, ±1-tick phases in #123 and 1024-byte stress length.
  The archived grids contain neither §7.1.11 host/device endpoint, so
  keep them as stress tests and add both ratios (`1.0005/0.9975`,
  `0.9995/1.0025`) across the lengths, patterns and start phases. For each clean packet,
  require exact UTMI data and byte count, one `RxValid` per byte (including
  unstuffed and densely stuffed traffic), no `RxError`, and one
  `RxActive` episode ending at the genuine EOP. Carry the measured §7
  failure forward until the replacement demonstrates these results.
- [ ] Add phases at and +/-1 ps around each sampler tick and each `k/N` UI
  boundary. Sweep independent host offset and the separate fast-clock
  offset `e` where applicable. Inject fast-clock jitter at both S1
  bounds. Exercise consecutive and paired input jitter using the gate 1
  clock accounting. In a separate run, sweep the first K from 58.33 to
  108.33 ns (±25 ns on SOP only, K-to-J edge nominal) and require correct
  first-K recognition, then check timing recovery from the edge the rule
  re-centers on. Report the tested grid.
- [ ] Negative controls: corrupt, truncated and extra bytes are rejected
  by the scoreboard with `RxError` low.
- [ ] Reuse #123's harness. Sweep both skew polarities up to the gate 1
  bound and unequal capture on either line. Exercise the worst false SE0
  run at the selected clock and require zero premature EOP pulses. Sweep
  genuine 82–250 ns SE0 followed by J, including both endpoints, nominal
  two-bit EOP and widths at qualifier count boundaries. Cross these with
  phase, supported clock offsets and final-bit stretch up to 75 ns.
  Require one EOP, correct final data and no false stuffing error,
  including up to six bit times without a transition before EOP.
  Retain sustained reset, mid-packet reset and recovery.
  [TI SPRAAT5A, FS14–FS16](https://www.ti.com/lit/an/spraat5a/spraat5a.pdf)
- [ ] At every fast-clock phase relative to UTMI, inject a single
  stuffing violation mid-byte and immediately before EOP. Observe exactly
  one `RxError` on a rising UTMI edge during `RxActive` in each case.
  Check that `RxValid` is low on every UTMI rising edge after the
  `RxError` edge through the end of that packet (the `RxError` edge itself
  may coincide with `RxValid`). Include a mid-byte violation followed by
  enough trailing data to complete several more bytes, so a later
  strobe would be exposed, and a violation with a byte pending in the
  transfer register. Check the next clean packet for correct bytes and no
  inherited error or abort.
- [ ] Differential data input: drive `RXD` and the SE pair from a model
  with the 2.4/2.1 V and 2.1/2.4 V polarity reversal (SE pair reading 1/1
  for both), and sweep `RXD`-to-SE skew in both directions up to the gate 1
  bound. Require correct J/K polarity, SYNC acquisition, bit-edge timing
  and a single EOP; a model that feeds J/K from `rxdp`/`rxdm` alone must
  fail this check (negative control).
- [ ] RX during the device's own TX: drive packets from the device while
  the line carries its own J/K/SE0 pattern, and require no spurious
  `RxActive`, `RxValid`, `RxError` or EOP in the fast domain, against the
  gate 3 trace of that behavior.
- [ ] The existing codec, UTMI, stuffing-error/recovery, EOP and reset
  regressions pass; the vendored hashes are unchanged
  (`python3 scripts/reuse-check.py .`).
- [ ] Verify the ratified timing and area limits with the implemented
  sampler. Recheck the three-chain (`rxd`, `rxdp`, `rxdm`) late-capture rate with
  extracted settling times. Check active digital power with post-layout activity on the
  same RX workload used for the baseline.
- [ ] Append new records beside the measured reruns
  `20261017-030001-10a29e9` and `20261017-030002-10a29e9`, each stating
  what it supersedes and why. Leave the historical records intact.

**Evidence the change would invalidate** (re-mint, never rewrite): the
`synthesis-smoke`, `place-and-route`, `digital-drc` / `digital-erc` /
`digital-lvs`, `post-layout-functional` and `post-layout-pvt` records,
and the zero-delay and SDF gate-level runs (#93, #53).

## Constraints on any follow-up

- A separate issue, gated on this record's ruling, does any RTL or spec
  change. No agent relaxes §7 to make the result pass.
- The existing record is not edited; a fix produces a new record that
  re-runs `verification/request-usb-rx-clock-tolerance.json` and says why
  it supersedes or sits beside this one.

## Revisions

- **2026-10-08**: raised with the 864-case characterization (issue #108).
- **2026-12-07**: docs-only revision (issue #126) under the 2026-12-06
  authorization. "Context", "Options" and "Constraints on any follow-up"
  are kept as written on 2026-10-08. The rulings, the selected direction,
  the phase-error budget, the clock/interface/budget proposals, the #123
  evidence, the six gates and the validation plan are added. The status
  stays Proposed.
- **2026-12-07 (Doctor, PR #546 review)**: names `RXD` as the J/K data
  source (DR-0004 decision 4 reversal proposed, not ratified) and adds its
  gate 1 and validation checks; specifies packet abort at the UTMI
  boundary (`RxValid` low after `RxError` until end of packet) with a
  matching validation check. Status stays Proposed.
- **2026-12-08 (Doctor, PR #546 second review)**: separates first-K
  recognition from timing recovery on later SYNC edges, so the ±25 ns
  first-bit distortion is no longer subtracted from the re-centered
  margin (residuals labeled rule-specific), and gives gate 4 a
  feasibility-evidence path with provisional budgets distinct from
  implementation sign-off. Status stays Proposed.
- **2026-12-08 (PR #546 review)**: corrects the reference-partition clock
  edge count, cites the archived STA power estimates, and identifies the
  timing and activity measurements needed for gate 4. Checks the USB
  source limits and makes the SYNC drift interval explicit. Status stays
  Proposed.
- **2026-12-25 (issue #580)**: adds the baseline trace of RX during the
  device's own TX and at the turnaround, as gate 3 evidence. Status,
  options and gates are unchanged.
- **2026-12-25 (issue #582)**: updates the turnaround table after the SYNC
  detector change: all three device packets are followed by a whole host
  packet from gap 0. Status, options and gates are unchanged.
