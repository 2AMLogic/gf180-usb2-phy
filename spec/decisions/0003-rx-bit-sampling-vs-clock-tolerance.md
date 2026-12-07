# DR-0003 — RX bit sampling vs. the §7 reference-clock tolerance

- **Status**: Proposed -- **direction selected, not ratified**. The operator
  selected option A on 2026-10-19 and authorized a docs-only PR for this
  revision on 2026-12-06 (issue #126). Nothing here is ratified: the sample
  rate, clock source, interface choices and budgets below are leading
  candidates and open gates ("Gates before any RTL"), and the ratified
  spec and the RTL are unchanged by this record.
- **Date**: 2026-10-08 (raised); 2026-12-07 (revised, issue #126)
- **Raised by**: Builder agent, issue #108; revised by Builder agent,
  issue #126
- **Evidence**:
  - [Independent-host rerun `20261017-030001-10a29e9`](../../verification/records/utmi-framing-functional/records/20261017-030001-10a29e9.md)
    (issue #108). The original [864-case matrix](../../verification/records/utmi-framing-functional/artifacts/20261008-210900-2875d57/usb-rx-clock-tolerance-matrix.json)
    is the reference copy.
  - [Input-synchronization rerun `20261017-030002-10a29e9`](../../verification/records/utmi-framing-functional/records/20261017-030002-10a29e9.md)
    (issue #123). [`20261009-123738-05087d5`](../../verification/records/utmi-framing-functional/records/20261009-123738-05087d5.md)
    is the original experiment.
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
fails at 64 bytes, so this is not only a worst-case-pair effect.

Consistent mechanism: with bit period equal to the sample period there is
no sampling margin, so about one bit is dropped (host fast) or repeated
(host slow) per `1e6/|ppm|` bits from the starting phase. Full-speed data
packets are far longer than the tens of bits that survive.

The §7 tolerance row is itself flagged as an unverified standard citation;
that is not litigated here. Whatever the correct host tolerance is, any
nonzero value implies a finite tolerated packet length for this sampler.

### What the evidence is, and is not

The rerun `20261017-030001-10a29e9` matches all 12 input hashes at this
revision and reproduces the original 864-case matrix byte for byte. The
harness passed and the measured PHY tolerance failure carries forward.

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
  roughly token/handshake-sized packets only, which excludes data packets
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
at 6%, below the ideal 7.14% estimate. That gap motivates measuring the
GF180 margin. Gate 1 should evaluate reuse at the selected rate with
GF180's paired-input qualification and external clock assumptions.
OpenTitan's full-speed usbdev uses a 48 MHz input and adjusts sampling
on line transitions, establishing a precedent for that architecture.
Gate 1 determines whether the GF180 receiver, with its own skew and
detection uncertainty, has enough margin at 4x.

4x is therefore a reference case, not a result. The record's own Table 7-4
accounting (below) leaves 20.83 - 1.0 = 19.83 ns against the ±20 ns
consecutive-transition budget even before DP/DM and `RXD`-to-SE skew, a
0.17 ns shortfall, and the same 19.83 ns against the ±25 ns first-bit
SYNC distortion, a shortfall of about 5.2 ns. No simulation or
measurement supports any rate, and the sibling's real sampler lost about
16% of its ideal margin (first failure at 6% against 7.14% ideal). The
lowest ratio in the table below that clears both hand budgets with
`u = 2` is 6x at 72 MHz (2 ticks, 27.78 - 1.0 = 26.78 ns). The stated
rate must therefore be the lowest rate gate 1 shows to close, which the
hand analysis puts at 6x or above, or none. The S1 frequency is coupled
to that choice: it moves with the rate. Every figure costed at 4x in this
record (the 20.83 ns timing target, the area and power estimates, the
2-bit phase counter, the 8-tick EOP and 120-tick reset counts) is a
reference-case placeholder and must be re-costed at the selected rate: a
higher rate shortens the period, widens the phase counter and scales the
tick-count thresholds by N/4.
[Sky130 PHY §4](https://github.com/2AMLogic/sky130-usb2-phy/blob/e0018f3498f3f586ae6df059da4da3f6d6f48f90/spec/usb2-phy.md#L62-L84),
[Sky130 sampler](https://github.com/2AMLogic/sky130-usb2-phy/blob/e0018f3498f3f586ae6df059da4da3f6d6f48f90/rtl/usb_bit_sync.v),
[measured offset sweep](https://github.com/2AMLogic/sky130-usb2-phy/blob/e0018f3498f3f586ae6df059da4da3f6d6f48f90/docs/bit-sync-budget.md),
[OpenTitan usbdev clocking](https://github.com/lowRISC/opentitan/blob/545460fd47010f37474c9911aa05645850e02ecc/hw/ip/usbdev/README.md#L49-L70).

No RTL, clock-generator or spec change follows from this record by itself.

## Phase-error budget (hand analysis; not simulated or measured)

Model (UI = one bit time, 83.33 ns at 12 Mbps): resample the phase on
every J/K transition; sample `d` fast ticks after the tick that first sees
the transition.

- **Host/device endpoints (USB 2.0 §7.1.11, printed p. 159).** §7.1.11
  specifies ±500 ppm for hosts transmitting at any speed and ±2500 ppm
  for full-speed-only functions transmitting. The device receiver uses the
  ratified spec §7 reference tolerance of ±2500 ppm (also the sibling's
  §4). The two opposing host/device rate ratios are therefore
  `1.0005/0.9975` (+3007.52 ppm relative offset) and `0.9995/1.0025`
  (−2992.52 ppm). These are the specified endpoint cases; they are not
  the ±2500 ppm-on-both-sides ratios `1.0025/0.9975` and `0.9975/1.0025`
  (about ±5000 ppm), which exceed what §7.1.11 permits between a host and
  this device and belong to the stress grid below.
  [USB 2.0 specification, chapter 7](https://www.usb.org/document-library/usb-20-specification)
- **Engineering stress grid.** The historical grid takes *both* clocks to
  ±2500 ppm, a deliberate stress beyond the §7.1.11 endpoints above. The
  ratio table below retains the rounded ±5000 ppm relative offset as a
  conservative bound. Six ones and the stuffed zero give at most seven data bit times between
  transitions, for about **0.035 UI** of drift (7 × 0.005). The later
  tests use the exact ratios in "Context".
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
  The table subtracts 0.035 UI of drift. Deduct the bounds on fast-clock
  jitter and effective line timing error from the result.

| Ratio N | `u = 1` margin | `u = 2` margin | Note |
|---|---|---|---|
| 2x | none | none | rejected: every sampling choice lands on a boundary |
| 3x | 0.298 UI (24.8 ns) | none | fails if late resolution is credited |
| **4x** | **0.215 UI (17.9 ns)** | **0.215 UI (17.9 ns)** | lowest ratio centered for `u = 2` (`d = 1`); same margin for `u = 1` (`d = 2`) |
| 5x | 0.365 UI (30.4 ns) | 0.165 UI (13.7 ns) | more margin only if `u = 1` holds; 60 MHz is awkward to derive |
| 6x | 0.298 UI (24.9 ns) | 0.298 UI (24.9 ns) | comparison at 72 MHz, before jitter and skew |

The phase budget also includes these terms.

- **DP/DM skew at the analog receiver outputs.** This needs a new RX
  requirement. Spec §8.2 covers paired and consecutive source-driver
  jitter on TX. Gate 1 must bound the DP-to-DM timing difference across
  the supported PVT and input conditions, then account for its effect on
  J/K detection and false SE0/SE1. #119's analog transient characterization
  supplies no such bound.
- **Host driver jitter and duty distortion.** DR-0009 (itself Proposed)
  quotes the USB 2.0 §7.1.13.1.1 full-speed source-jitter limits, +/-2.0 ns
  consecutive and +/-1.0 ns paired, about 0.024 UI and 0.012 UI. Gate 1
  also needs the receive requirements, including the source and channel
  contributions they already cover.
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

**Receiver requirements can change the ratio.** Table 7-4 in USB 2.0
§7.1.15.1 gives separate allowances for consecutive and paired transitions.

- At the receiver input crossover, the limits are **±18.5 / ±9 ns**
  (Table 7-9, TJR1/TJR2). This includes source driver jitter, source
  frequency error and hub jitter. When varying host rate explicitly,
  include its edge displacement in that input allowance.
- In the receiver's time base, Table 7-4 adds **1.5 / 3 ns** for
  destination frequency tolerance, giving **±20 / ±12 ns**. Compare the
  sampler window before frequency deductions with those totals, or drive
  the input limits above and model the actual destination clock. Both
  comparisons charge each clock once. The separate 0.035 UI stress
  calculation already includes both clock offsets.

At 4x the modeled window before frequency deductions is 0.25 UI. The
1.0 ns S1 interval allocation leaves 19.83 ns, already short of the 20 ns
consecutive budget before DP/DM skew. The 16.9 ns figure belongs to the
separate stress calculation, which already includes the clock offsets, and is
not compared with Table 7-4 or the SYNC limit. Against the ±25 ns SYNC
distortion the comparison is the same 19.83 ns, short by about 5.2 ns at 4x. Gate 1 must evaluate both jitter patterns
and compare higher rates or a different sampling rule. Check initial SYNC
acquisition separately by varying the first K bit by ±25 ns and acquiring
from subsequent transitions
(§7.1.14.1, FS15). [USB 2.0, chapter 7](https://www.usb.org/document-library/usb-20-specification)
and [TI SPRAAT5A, FS15/FS17/FS18](https://www.ti.com/lit/an/spraat5a/spraat5a.pdf).

## Faster-clock source, owner and UTMI relationship (proposed)

Do not assume ordinary synchronous logic can derive the faster clock from
the 12 MHz input. Its source has to be chosen and owned.

| Source | Owner | Cost | Disposition |
|---|---|---|---|
| **S1. External 48 MHz clock input** with a phase-aligned divide-by-four for the 12 MHz `clk` | Integrator supplies both inputs and meets the clock limits at the PHY pins. Proposed `clk_fast` tolerance is ±2500 ppm, the device contribution in both endpoint calculations. Division preserves this fractional tolerance at `clk`. Gate 1 selects the rate and corresponding divider. The 48 MHz frequency and 20.83 ns period apply at 4x | §7 clock amendment specifying frequency and jitter, and DR-0004 pin-table amendment | **Proposed default** with no new analog macro. Its frequency follows the rate gate 1 selects |
| S2. 12 MHz input plus an on-chip x4 PLL | Block (needs an analog macro) | A PLL is a separate, large analog deliverable. No PLL design exists in this repo: `git grep -il pll -- design spec README.md` finds only this record and the spec's prose. The ratified spec (§8.1, §13) names `gf180-pll` as a sibling gf180mcu canary repo; whether it could supply a 48 MHz clock locked to the 12 MHz reference inside this block's budgets was not assessed here | Separately scoped dependency; do not fold it into an RX edit |
| S3. 12 MHz input plus 4-phase DLL/delay-line sampling | Block (analog, PVT-dependent) | Avoids a fast clock but needs PVT-stable delay taps | Not proposed |
| S4. Unlocked on-chip oscillator | -- | Fails the phase-error budget | Rejected |
| S5. Both edges of 12 MHz (2x) | -- | Fails the phase-error budget | Rejected |

**Proposed UTMI relationship (S1).** The integrator supplies `clk_fast`
and derives the UTMI input `clk` from that same clock by dividing by four
with a fixed rising-edge relationship at the PHY pins. Gate 3 specifies
the aligned edge, permissible skew and reset alignment so timing analysis
can constrain the crossings as synchronous paths. The alternative is
a PHY-generated divided output. Either choice requires a pin-contract
amendment. DR-0004's table carries `clk` as a current,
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
  destuffer.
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
  How RX behaves during the device's own TX was not traced here.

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
| Timing | Close fast-domain paths at 20.83 ns (48 MHz) at every spec §8.1 corner with the S1 clock uncertainty. Constrain `clk` and `clk_fast` as related clocks | Period from S1 | Effective setup and hold margins including clock uncertainty and pin-to-pin skew |
| Area | Proposed ceiling of +25% mapped cell area (about 3,196 µm²), excluding a clock generator | Estimate of about 2,942 µm² for 26 flops and 30 combinational cells, derived below | Synthesize the chosen sampler, including any additional byte buffering and reset logic |
| Power | **Unsized.** No ceiling is proposed. Compare at matched PVT, voltage and sustained full-speed RX traffic, including the internal clock tree and excluding the external clock source | No baseline mW exists in `verification/records/`. Edge-rate arithmetic at the 4x reference case: about 22 of the 26 added flops sit in the 48 MHz domain (4 clock edges per UTMI cycle), against the 69 baseline flops at 12 MHz, so sequential clock edges rise by about 2.3x (about 2.5x if all 26 were fast), before the new fast clock tree. A 1.25x ceiling is inconsistent with that | Establish the baseline in mW and its clock-power fraction, then set an integrator-approved ceiling at the selected rate (gate 4). Verify against post-layout power in the implementation follow-up |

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
respectively, 2,942 µm² in total. The earlier +15% allowance
(1,917 µm²) would already be exceeded by the flops. The +25% ceiling
allows about 254 µm² of headroom over the estimate. The per-flop average
blends 56 plain `dffq` with 13 reset or set flops (11 `dffrnq`, 2 `dffsnq`), so a different mix shifts the
estimate. Gate 4 reviews the
estimate using the mapped baseline. The implementation must verify the
chosen ceiling with its own mapped results.

## Gates before any RTL

No RTL work starts before all six close. The EOP/reset thresholds are also
undecided and are settled with gate 3.

1. **Primary-source USB limits and the updated phase budget.** At the
   §7.1.11 host/device endpoints (±500 ppm host against the ±2500 ppm
   device receiver: ratios `1.0005/0.9975` and `0.9995/1.0025`), and
   separately at the ±5000 ppm stress case, show the margin for consecutive and
   paired edges at the input and in the receiver time base using the
   Table 7-4 accounting above. Check initial SYNC acquisition separately.
   Bound RX DP/DM skew from USB transition limits and GF180 receiver
   characterization. Bound the `RXD`-to-SE-pair skew the same way, show
   that `RXD` resolves the correct J/K polarity across the §7.1.4.1
   differential range (including 2.4/2.1 V and 2.1/2.4 V, where the SE
   pair reads 1/1), and settle the DR-0004 decision 4 amendment that makes
   `rxd` a digital input. Include the S1 frequency tolerance and both jitter
   limits. Select the rate and S1 divider only if the combined budget
   closes for the relevant transition patterns.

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
   a stretched last data bit (§§7.1.9, 7.1.13.2, 7.1.14). Check the reset
   threshold in elapsed time at the fastest allowed clock and earliest
   detection phase against §7.1.7.5 and Table 7-14 (2.5 µs minimum).
4. **Budgets.** Use existing synthesis and timing evidence to ratify
   targets for the chosen rate. Set an integrator-approved active digital
   power ceiling in mW. Report baseline active digital mW and its
   clock-power fraction, then estimate candidate mW for the same voltage,
   corner and sustained RX traffic. Use both to set the ceiling, which is
   unsized until then. Report external clock-source power separately.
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
  clock accounting and check acquisition with ±25 ns first-bit SYNC
  distortion in a separate run. Report the tested grid.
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
