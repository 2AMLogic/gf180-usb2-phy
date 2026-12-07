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
  - `verification/records/utmi-framing-functional/records/20261008-210900-2875d57.md`
    (issue #108; full matrix:
    `.../artifacts/20261008-210900-2875d57/usb-rx-clock-tolerance-matrix.json`)
  - `verification/records/utmi-framing-functional/records/20261009-123738-05087d5.md`
    (issue #123, the input-synchronization experiment)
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

The 864-case matrix is historical evidence. This record preserves it and
does not re-characterize it.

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

**Leading candidate, not a decision: 4x sampling with an
integrator-supplied 48 MHz clock**, the 12 MHz UTMI clock being a
phase-aligned divide-by-four of it (source S1 below). 4x leads because it
is the lowest ratio that keeps margin when a transition may be detected
one fast tick late (next section). It is not shown to be sufficient until
the analog inputs of the budget have numbers and the validation plan below
passes.

No RTL, clock-generator or spec change follows from this record by itself.

## Phase-error budget (hand analysis; not simulated or measured)

Model (UI = one bit time, 83.33 ns at 12 Mbps): resample the phase on
every J/K transition; sample `d` fast ticks after the tick that first sees
the transition.

- **Worst relative offset:** 5000 ppm, two +/-2500 ppm clocks (the
  endpoint ratios in "Context"), so 0.005 UI of slip per bit.
- **Longest free run between transitions:** 7 UI (six 1s, then the stuffed
  0). Drift per run: 7 x 0.005 = **0.035 UI**. This is why slip no longer
  scales with packet length.
- **Detection uncertainty `u`** (ticks): `u = 1` if every input flop
  resolves cleanly; `u = 2` if a flop that samples a transition near its
  clock edge may resolve one tick late. Digital simulation cannot measure
  the second case, so the budget keeps both.
- The sample point lands in `(d/N, (d+u)/N]` UI after the true edge, where
  N is the oversampling ratio. Margin is the distance from that interval
  to the nearer bit boundary, minus the 0.035 UI drift; `d` is chosen to
  maximize it.

| Ratio N | `u = 1` margin | `u = 2` margin | Note |
|---|---|---|---|
| 2x | none | none | rejected: every sampling choice lands on a boundary |
| 3x | 0.298 UI (24.8 ns) | none | fails if late resolution is credited |
| **4x** | **0.215 UI (17.9 ns)** | **0.215 UI (17.9 ns)** | lowest ratio centered for `u = 2` (`d = 1`); same margin for `u = 1` (`d = 2`) |
| 5x | 0.365 UI (30.4 ns) | 0.165 UI (13.7 ns) | more margin only if `u = 1` holds; 60 MHz is awkward to derive |

The margin must still absorb inputs this record does not yet size:

- **DP/DM skew in the analog receiver.** Spec §8.2 flags the paired-skew
  numbers as unverified, and #119's analog transient characterization does
  not feed this budget.
- **Host driver jitter and duty distortion.** DR-0009 (itself Proposed)
  quotes the USB 2.0 §7.1.13.1.1 full-speed source-jitter limits, +/-2.0 ns
  consecutive and +/-1.0 ns paired, about 0.024 UI and 0.012 UI. Those are
  the source driver's own allotment; the receiver-side rows of the
  Table 7-4 budget are not quoted there. Folding them into this budget is
  gate 1.
- **Fast-clock error.** A fast clock that is not locked to the 12 MHz
  reference adds about `7e` UI per free run (e = the clock's relative
  error), so e must stay below roughly 1 % to leave margin. An unlocked
  ring/RC oscillator is rejected: its PVT spread is far larger (typically
  +/-10–30 %, from general knowledge, not measured here). Under S1 `clk`
  is divided from `clk_fast`, so the two cannot drift against each other
  and this term does not apply.

Conclusion: **4x is the leading candidate and remains a candidate.** It is
not shown to be sufficient until the analog inputs above have numbers and
the validation plan passes. The arithmetic above was re-derived by hand
when this revision was written; no simulation has checked it.

## Faster-clock source, owner and UTMI relationship (proposed)

Do not assume ordinary synchronous logic can derive the faster clock from
the 12 MHz input. Its source has to be chosen and owned.

| Source | Owner | Cost | Disposition |
|---|---|---|---|
| **S1. External 48 MHz clock input**; the 12 MHz `clk` is a phase-aligned divide-by-four of it | Integrator/board supplies it; the block consumes it | Amends §7 (the reference becomes 48 MHz, or a second pin); DR-0004 pin-table amendment; no analog development | **Proposed default**: smallest change, no new analog macro |
| S2. 12 MHz input plus an on-chip x4 PLL | Block (needs an analog macro) | A PLL is a separate, large analog deliverable. No PLL design exists in this repo: `git grep -il pll -- design spec README.md` finds only this record and the spec's prose. The ratified spec (§8.1, §13) names `gf180-pll` as a sibling gf180mcu canary repo; whether it could supply a 48 MHz clock locked to the 12 MHz reference inside this block's budgets was not assessed here | Separately scoped dependency; do not fold it into an RX edit |
| S3. 12 MHz input plus 4-phase DLL/delay-line sampling | Block (analog, PVT-dependent) | Avoids a fast clock but needs PVT-stable delay taps | Not proposed |
| S4. Unlocked on-chip oscillator | -- | Fails the phase-error budget | Rejected |
| S5. Both edges of 12 MHz (2x) | -- | Fails the phase-error budget | Rejected |

**Proposed UTMI relationship (S1).** `clk` stays the UTMI interface clock
and remains an input; the block adds `clk_fast`. The integration
constraint is that `clk` is `clk_fast`/4, phase-aligned, so the crossings
between the two are synchronous multi-cycle paths, not asynchronous CDC.
Whether the block instead generates `clk` as a divided output is an **open
interface choice**: it changes the UTMI clock direction. Either way the
pin contract changes. DR-0004's table carries `clk` as a current,
integrator-owned row, and `scripts/check_pin_contract.py` requires every
module port to have a row, so a new clock port or a changed `clk` row is a
DR-0004 amendment.

## Interfaces and clock-domain transfer (proposed)

- **Fast domain (`clk_fast`).** A 2-flop synchronizer on each of
  `rxdp`/`rxdm` (the structure #123 evaluated), then an SE0/SE1
  persistence filter (a one-tick SE0 must not count: #123's skew sweep
  shows skew can manufacture SE0/SE1 runs), a J/K transition detector, a
  0..3 phase counter reset on each transition, and a bit strobe at phase
  `d` feeding the existing NRZI decoder, SYNC detector and destuffer.
- **Byte transfer.** Bytes arrive every ~8 host bit times (7.96–8.04 `clk`
  periods at +/-0.5 %), and UTMI has no RX back-pressure. A byte register
  plus a one-`clk`-wide strobe, stretched from the fast domain, keeps
  successive `RxValid` pulses distinct. Not traced here: whether the
  vendored modules hold state cleanly when `in_valid` is low.
  `rtl/usb_sync_detector.v`'s header says the decoder is fed continuously;
  the implementation scope must check this and keep the vendored files
  byte-identical where their strobe interfaces suffice (`reuse.lock.json`).
- **RxActive, EOP and bus reset.** SE0 qualification moves to the fast
  domain. EOP is nominally 2 UI = 8 ticks, and bus reset is >= 2.5 µs =
  30 `clk` = 120 ticks (`rtl/usb_eop_detector.v`: `EOP_CYCLES = 2`,
  `RESET_CYCLES = 30`). The EOP/reset thresholds and whether
  `usb_eop_detector` keeps its `clk`-rate input are open choices. The
  validation plan requires a real EOP at every grid phase and no false EOP
  from a manufactured SE0.
- **Reset.** UTMI `Reset` and `rst_n` need a fast-domain reset path that
  keeps the synchronous contract of DR-0005 and DR-0006 (UTMI `Reset`
  reaches the transforms on the sampling edge, never an asynchronous
  reset pin). Open.
- **TX.** Unchanged, in the 12 MHz domain; no TX timing change is proposed.
  How RX behaves during the device's own TX was not traced here.

## Input synchronization: what #123 measured, and what it cannot show

Issue #123 (closed) ran a verification-only experiment, record
`20261009-123738-05087d5`: two independent flops on `rxdp` and two on
`rxdm`, in a test-only wrapper in front of the unchanged RTL, compared
with the unwrapped baseline. It is not a production change, a
synchronizer decision or a fix. It claims no USB compliance, no
clock-tolerance envelope, and no analog metastability, resolution-time or
MTBF coverage.

Measured, in zero-delay RTL:

- **Latency.** The candidate is a pure +2-clock delay: the `RxActive`
  rise, every `RxValid` and the `RxActive` fall are exactly baseline + 2
  clocks in all 588 cases that pass in both designs.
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
  one-clock skew on every transition), 21 SE0 and 22 SE1 samples are
  manufactured on DP alone, and every packet is dropped at SYNC. With both
  lines injected, or neither, none are manufactured.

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
2. *Independent chains, coherent paired capture, or a qualifier.* The
   proposal keeps independent chains and adds the one-tick SE0/SE1
   persistence filter. That filter is a qualifier of the kind #123 flags
   as changing the EOP/reset criteria, so those thresholds stay an open
   choice.
3. *Clock domain and owner.* The fast domain, inside the block; the clock
   itself is the integrator's under S1.
4. *Bounding analog inter-line skew.* Open; it is part of gate 1.

## Timing, area and power budgets (proposed)

| Budget | Proposal | Basis | Unresolved |
|---|---|---|---|
| Timing | Fast-domain paths close at 20.83 ns (48 MHz) at every spec §8.1 corner; `clk`-to-`clk_fast` paths are constrained as synchronous | Arithmetic from S1 | Slack at 12 MHz in the existing place-and-route/STA records was not read into this budget; the fast-domain logic depth is a few gates (not measured) |
| Area | Cap at about +15 % of the current PHY, excluding any clock generator; about 1,917 um2 on the baseline | Baseline 330 mapped instances / 12782.6496 um2 (`synthesis-smoke` record `20261015-011500-32db02a`, synthesis only; re-confirmed unchanged by `20261020-033001-4be8f5b`). The increment is an enumerated structure (about 30–50 flops/gates), **not synthesized** | Real cost after synthesis |
| Power | Report a fast-domain toggle-rate estimate; no spec limit exists | The spec has no power budget; fast-domain flops toggle at about 4x the 12 MHz rate | The integrator's power ceiling; whether to gate `clk_fast` when idle (glitch risk) |

## Gates before any RTL

No RTL work starts before all six close. The EOP/reset thresholds are also
undecided and are settled with gate 3.

1. **Primary-source USB limits and the updated phase budget.** Pull the
   USB 2.0 primary-source limits for data-rate tolerance (commonly cited
   as §7.1.11), receiver jitter and DP/DM skew, and re-run the phase-error
   budget with them. DR-0009 quotes the source-driver jitter limits; the
   receiver-side rows are still to pull. Spec §7 and §13 already flag the
   citations as unverified.
2. **Clock source.** Operator choice between S1 and S2, with the §7 and
   DR-0004 amendments it implies.
3. **UTMI clock direction and reset path.** Whether `clk` stays an input
   or becomes a divided output, and the fast-domain reset path for UTMI
   `Reset` and `rst_n`.
4. **Budgets.** Timing, area and power ratified once synthesis gives real
   numbers.
5. **Reviews.** Engineering and market review, through the `ratification/`
   review lane's EE and market keys.
6. **Ratification and scope.** Final DR/spec ratification, and a separate
   approved implementation scope.

## Validation plan for the gated implementation issue (not filed)

Draft title for the follow-up: *Implement transition-resynchronized RX
oversampling (gated on DR-0003 ratification)*. It is filed only after the
clock, rate and budget choices are ratified, as its own approved scope.
Its plan is preserved here so the acceptance grid is not lost:

- [ ] Re-run the full existing independent-host grids byte-for-byte: this
  record's 864-case matrix and #123's 1080-case grid with its extra
  +/-1-tick phases. Require `RxActive` to terminate and no `RxError` on
  clean stimuli, including the opposing endpoint ratios and the 1024-byte
  engineering stress length.
- [ ] Add phases at and +/-1 ps around each sampler tick and each `k/N` UI
  boundary; sweep the fast clock's offset against the reference (the `e`
  of the phase-error budget). Report the tested grid, not a continuous
  envelope.
- [ ] Negative controls: corrupt, truncated and extra bytes are rejected
  by the scoreboard with `RxError` low.
- [ ] Paired-input skew, one-tick capture delay, a real two-bit EOP,
  sustained reset, reset mid-packet and recovery, reusing #123's harness.
- [ ] The existing codec, UTMI, stuffing-error/recovery, EOP and reset
  regressions pass; the vendored hashes are unchanged
  (`python3 scripts/reuse-check.py .`).
- [ ] Append new records beside `20261008-210900-2875d57` and
  `20261009-123738-05087d5`, each stating what it supersedes and why. No
  historical record is edited.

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
