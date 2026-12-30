# DR-0003 gate 1 — receiver timing and SYNC acquisition

**Gate 1 is open.** The extracted receivers resolve differential J/K. At
96 MHz, one allowed late capture produces two J strobes for one alternating
payload bit. The same slip can break SYNC. Every legal integer delay at
each of the five clock schemes misses the steady-state strobe-count budget.
The joint receiver timing distribution and the system late-event bound are
also open. The SYNC counts below score RXD alone: a waveform outside the
#573 sweep makes the SE0 qualifier
[veto a first K](#qualifier-veto-outside-the-573-sweep) that they accept. No
rate or S1 divider is selected. This is engineering evidence for
[#609](https://github.com/2AMLogic/gf180-usb2-phy/issues/609).
[#604](https://github.com/2AMLogic/gf180-usb2-phy/issues/604) tracks the
independent-clock defect through the remaining gates and implementation.

Run from the repository root with Python 3.10 or later. The first command prints each
candidate at each endpoint, including the skew witnesses. The second emits
the acquisition, recovery and strobe counts by candidate, ratio and stimulus.

```sh
python3 scripts/rx_phase_budget.py --no-matrix
python3 scripts/rx_sync_acquisition.py
python3 scripts/test_rx_gate1.py
source sim/env.sh && python3 verification/rx_false_se0_witness.py  # needs ngspice and the PDK
```

The budget also accepts `--json`. Omitting `--no-matrix` replays the separate
864-case baseline check against the current one-sample-per-bit RTL.
[DR-0003, gate 1 and source references](../spec/decisions/0003-rx-bit-sampling-vs-clock-tolerance.md#gates-before-any-rtl)

## Crossover-referenced input timing

The #573 bench drives 0–3.3 V through 36 Ω per pad. It measures the time
from the common pad crossover to each output crossing VDD/2. It exercises
J→K and K→J on 4 and 20 ns edges (10–90%), at 1.3 and 2.0 V crossover,
plus the simultaneous 10 ns ramp from the shared-pad bench. All three outputs
switch in all 450 corner/transition cases. The budget verifies the extracted
three-receiver DUT (`bec48cfb…10b788`) and bench (`673c1286…c707dd`) against
the record. Every extremum below names its stimulus. Figure precision in the
script reflects the recorded columns, with a 10 ps maximum simulation step.
[Receiver-skew record and netlist provenance](../sim/receiver-skew/records/20261224-132401-f4194dc.md)

| Signed time difference, ns | Minimum (corner, edge ns / crossover V, direction) | Maximum (corner, stimulus) |
|---|---|---|
| RXD fall delay − rise delay | −2.9881, sf/125°C/3.63 V, 4/1.3 J→K and 20/1.3 K→J | +8.7559, ss/−40°C/2.97 V, 4/2.0 both directions |
| RXDP − RXDM | −21.0910, ss/−40°C/2.97 V, 20/2.0 K→J | +21.0584, same corner and drive, J→K |
| RXD − RXDP | −10.0236, sf/−40°C/2.97 V, 20/2.0 J→K | +6.7201, sf/125°C/2.97 V, 20/2.0 K→J |
| RXD − RXDM | −14.8079, ss/−40°C/2.97 V, 20/2.0 K→J | +11.6413, same corner and drive, J→K |

The shorter RXD cell loses up to **8.7559 ns**. Each fall/rise comparison
holds PVT fixed and allows the two pad stimuli to differ. The SE pair
overlaps **high** for 2.2409–21.0910 ns. Both-low overlap on these analog
J/K transitions is zero. The last SE edge trails RXD by up to 10.0236 ns
on J→K or 14.8079 ns on K→J. The sampled qualifier check is below.
Interior slew/crossover conditions, flop input thresholds and parasitics of
a future three-chain placement remain assumptions. The older shared-pad
DUT includes the disabled driver and pull-up and uses pad-referenced
delays. Its genuine J/K→SE0 observations remain separate.
[Shared-pad record](../sim/shared-pad-bus/records/20261207-014325-684912b.md)

## Steady-state comparison

USB 2.0 §7.1.11 gives opposing host/device frequency ratios H+
`1.0005/0.9975` and H− `0.9995/1.0025` (the program prints their exact
fractions 667/665 and 1999/2005). S+ `401/399` and S− `399/401` are
engineering stress with both clocks at ±2500 ppm. With up to seven UI
between resets, the signed source-period minus receiver-period drift in
physical ns is −1.754, +1.747, −2.917 and +2.917 respectively.

Each cell below gives the worst **intended-strobe / payload-count** margin in
ns across all four endpoints and all three clock accountings. Table 7-4
binds both minima at every delay in this sweep. Bold marks the delay used
for the SYNC and single-ended replays. Among delays with nonnegative
intended-strobe clearance, the replay uses the highest payload margin.
At 48 MHz rising and 72 MHz, every delay misses the intended strobe, so
the replay uses the delay with the smallest intended-strobe deficit.

| Delay `d` (ticks) | 48 MHz rising | 48 MHz both edges | 72 MHz rising | 96 MHz rising | 144 MHz rising |
|---:|---:|---:|---:|---:|---:|
| 1 | **−8.97 / −29.76** | −11.70 / −31.94 | −7.15 / −29.76 | −10.61 / −29.76 | −14.07 / −29.76 |
| 2 | −29.76 / −29.76 | −2.40 / −21.45 | **−2.05 / −16.90** | −0.22 / −20.37 | −7.15 / −23.83 |
| 3 | — | **+0.33 / −12.15** | −15.90 / −15.90 | **+1.42 / −9.97** | −0.22 / −16.90 |
| 4 | — | −11.15 / −11.15 | −29.76 / −29.76 | −8.97 / −8.97 | +6.71 / −9.97 |
| 5 | — | −20.45 / −20.45 | — | −19.37 / −19.37 | **+4.88 / −3.05** |
| 6 | — | −31.94 / −31.94 | — | −29.76 / −29.76 | −2.05 / −2.05 |
| 7 | — | — | — | — | −8.97 / −8.97 |
| 8 | — | — | — | — | −15.90 / −15.90 |
| 9 | — | — | — | — | −22.83 / −22.83 |
| 10 | — | — | — | — | −29.76 / −29.76 |

At 144 MHz, moving from four to five ticks improves the payload margin
from −9.97 to −3.05 ns with +4.88 ns of intended-strobe clearance. The
nominal SOP-only first-K sensitivity falls from +6.91 to −0.03 ns. The
one-tick first-K confirmation and subsequent recovery are tested below.
Six ticks gives the largest payload margin (−2.05 ns) and misses the
intended strobe by 2.05 ns.

The following payload margins use the replay delay for each scheme. Within
each cell the consecutive and paired checks give the same minimum, in ns.
H+ and S+ share a receiver frequency, as do H− and S−. The executable
report gives all three clock accountings at all four endpoints.

| S1 reference and tick scheme | UTMI divider | Strobe delay `d` (ticks) | H+ and S+ Table 7-4 | H− and S− Table 7-4 | S+ split | S− split | Clock-pin activity / 12 MHz baseline |
|---|---:|---:|---:|---:|---:|---:|---:|
| 48 MHz rising | 4 | 1 | −29.76 | −29.76 | −26.34 | −29.67 | 2.94× |
| 48 MHz both edges | 4 | 3 | −12.06 | −12.15 | −7.64 | −12.07 | 2.94× plus any extra falling-edge bank |
| 72 MHz rising | 6 | 2 | −16.83 | −16.90 | −12.42 | −16.82 | 3.99× |
| 96 MHz rising | 8 | 3 | −9.87 | −9.97 | −5.45 | −9.89 | 5.03× |
| 144 MHz rising | 12 | 5 | −2.91 | −3.05 | +1.51 | −2.96 | 7.12× |

**Strobe count.** At 96 MHz and `d=3`, the intended strobe clears the Table 7-4 envelope
by +1.57 ns at H+ and +1.42 ns at H−. The receiver must also cancel the
next repeat. If captures at ticks `a` and `b` enclose `m` payload bits,
the old level is strobed at `a+d`, then every `N` ticks strictly before
`b`. To emit exactly `m` strobes, the captures must satisfy
`d+(m−1)N < b−a ≤ d+mN`. The closing edge wins a tie.

Each analog RXD crossing rounds up to the next clock tick (including a
coincidence), then may independently slip by up to `u−1` ticks. On a
uniform clock of period `T`, the inclusive interval of RXD spacings that
guarantees the required count at every phase is
`[d+(m−1)N+u, d+mN−(u−1)] × T`.
The lower limit leaves room for a late opening capture and an on-time
close. The upper limit lets a late close cancel the repeat even with an
on-time opening. A receiver delay difference can shorten or lengthen a
pad interval by up to 8.7559 ns. The budget deducts that bound from the
clearance at both limits and checks every run length from one to seven bits.

**Three crossings.** For successive runs of `m` and `n` bits at reference
period `U`, place the pad crossings at `0`, `mU+x`, and
`(m+n)U+x+y`. Both `|x|` and `|y|` must obey the consecutive limit
`C`, and `|x+y|` must obey the paired limit `P`. The middle capture
starts a new strobe schedule. The code evaluates both run clearances at
the vertices of this region, where their linear timing limits reach their
extrema. The pair `x=+C, y=−C` keeps the outer crossings exactly spaced
and gives the middle crossing the full displacement. Reversing the signs
gives the other extreme. This accounts for the equal minima in the table.

Table 7-4 uses the receiver UI with `C/P = 20/12 ns`, including host
source jitter (§7.1.13.1.1, ±2/±1 ns), hub/channel jitter and both
frequency shares. Table 7-9 uses nominal UI and 18.5/9 ns at the pad.
The split check uses the actual source UI and 17/6 ns after removing the
1.5/3 ns source-frequency allocation. All three checks use the actual
receiver clock for strobe and capture timing.
[USB clock accounting and chapter 7 references](../spec/decisions/0003-rx-bit-sampling-vs-clock-tolerance.md#phase-error-budget-hand-analysis-not-simulated-or-measured)

S1 proposes ±2500 ppm at the pin, ≤1 ns peak change between adjacent
periods and ≤1 ns interval error per window of up to seven UI. The latter
bound narrows each side of the spacing window by 1 ns. A cancellation span
longer than seven UI requires two windows and costs 2 ns. Both pin limits
need measurement. For both-edge sampling the 45–55% high-time limit allows
a fall to move by 5% of the longest reference period, or 1.09 ns at nominal
48 MHz including period error. An odd tick span has one falling end. An
even span can have two. `--duty-allowance-ns` overrides the displacement
of one falling edge and follows the same count. Clock-tree duty distortion is unmeasured.

**Payload witness.** At H+, use the measured 4 ns / 2.0 V transitions at
ss/−40°C/2.97 V, 96 MHz, zero S1 jitter and phase 0.22 tick. With source
period `U`, put three alternating payload crossings at `4U, 5U+18 ns, 6U`.
The consecutive pad errors from nominal are +17.958 and −18.042 ns. The
paired error is −0.083 ns. All three satisfy Table 7-9. The on-time RXD
captures at 32, 43 and 48 give J at 35 and K at 46. Delaying only the
middle capture to 44 gives J at **35 and 43** and K at 47. The wire
carried one J. This failure occurs after acquisition.
[Executable payload and SYNC regressions](../scripts/test_rx_gate1.py)

Every S1 option needs an integrator-supplied fast clock and a related 12 MHz
divide. A 48 MHz source alone needs multiplication or replacement for 72,
96 or 144 MHz (1.5×, 2×, 3×), plus a fast tree timed at 13.89, 10.42 or
6.94 ns respectively. Both-edge 48 MHz needs half-cycle timing and a
characterized duty cycle. The activity estimates count the proposed 36 fast
and 59 slow flops against the 69-flop baseline. Gate 4 still needs mapped
timing and power. [DR-0003 clock and area estimates](../spec/decisions/0003-rx-bit-sampling-vs-clock-tolerance.md#timing-area-and-power-budgets-proposed)

## First K and later SYNC recovery

From idle J, the first observed RXD fall arms recognition. Require K again
one tick later, credit it once and wait for the first K→J rise. A miss drops
the attempt. **That rise re-centers timing.** Schedule a strobe `d` ticks
after it and every subsequent observed edge. Repeat every `N` ticks during
a hold. An edge cancels a coincident or pending strobe. Require the wire
pattern `KJKJKJKK` exactly. The eighth bit has no opening transition.
A two-sample both-low qualifier can veto data. SE1 supplies no J/K veto.

The pad closing rise stays at zero. At every endpoint the first-bit sweep
is centered on the **nominal** 83⅓ ns UI. The opening fall ranges continuously
from −108⅓ to −58⅓ ns (the ±25 ns first-bit distortion of §7.1.14.1).
Each edge independently takes any RXD delay between its measured directional
extrema **at the same PVT**, then the first possible capture tick or one
tick later. Fixed pipeline latency cancels. The program enumerates each
sampler coincidence and the open interval between successive coincidences.
Only at those boundaries can an earliest/latest capture or an oracle bit
window change tick. This covers placements between tabulated endpoints.
The S1 interval allowance widens the observation windows and tightens the
strobe oracle. For both-edge sampling, allowing falling-edge error on
either parity includes both possible initial clock edges. These independent
choices form a conservative envelope. With that nominal first bit the
measured RXD delays give a first K of 49.58–111.32 ns. Subsequent bits use
the actual source UI, which differs from nominal by up to 0.21 ns on the
stress grid. At H+ the one-tick confirmation can land up to `3T + 1 ns`
after the opening RXD edge, 63.66 ns at 48 MHz
rising or 32.33 ns at 96 MHz. Waiting for the closing rise prevents a
second first-K credit on a lengthened bit.

After the closing rise, the nominal fixture uses the actual source period.
Two more fixtures displace every subsequent fall early or late by
`18.5 ns − 2 × |source UI − nominal UI|`. This reserves source drift within
TJR1 for the longest two-UI SYNC interval. Equal-polarity crossings after
the reset keep their spacing within TJR2. From the closing rise the maximum free run is two UI (the final KK).
Its clock drift is at most 0.50 ns at the host endpoints or 0.84 ns under
stress. SOP displacement is charged only to the first-K test. The recovery oracle independently requires one strobe
inside each later source bit, including both cells of the final KK. A
toggling first payload bit bounds the last cell. The malformed control
ends SYNC with J.

**These acquisition, false-lock and recovery counts are RXD-only.** The
scorer does not apply the SE0 qualifier's veto. The
[separate replay](#single-ended-qualification) finds no veto on the #573
triples, and the
[witness below](#qualifier-veto-outside-the-573-sweep) shows one outside
them. A count of zero here does not establish qualified acquisition.

Each fixture counts a PVT/ratio/phase class once if **any** allowed capture
sequence gives the indicated outcome. There are 11,160 classes per valid
fixture and 11,880 per malformed fixture per candidate. Counts describe the
sweep and have no probability interpretation. Misses include mistimed locks.
The JSON also counts distinct captured-edge schedules at each representative
phase (`capture_schedules`), and how many yielded a missed or false acquisition
(`missed_acquisitions`, `false_acquisitions`). Each schedule contributes once
even when its detector state coincides with that of another schedule.

| Candidate | Delay `d` (ticks) | First-K miss, nominal | SYNC miss, nominal / early / late | False lock, valid nominal / early / late | Recovery error after closing rise, nominal / early / late | False lock, malformed |
|---|---:|---:|---:|---:|---:|---:|
| 48 MHz rising | 1 | 5,328 | 6,264 / 11,160 / 11,160 | 0 / 0 / 5,870 | 5,830 / 11,136 / 11,160 | 2,014 |
| 48 MHz both edges | 3 | 0 | 0 / 2,758 / 6,686 | 0 / 0 / 316 | 0 / 3,690 / 6,686 | 0 |
| 72 MHz rising | 2 | 0 | 0 / 6,654 / 9,164 | 0 / 0 / 572 | 0 / 7,508 / 9,164 | 0 |
| 96 MHz rising | 3 | 0 | 0 / 924 / 4,538 | 0 / 0 / 70 | 0 / 1,320 / 4,538 | 0 |
| 144 MHz rising | 5 | 0 | 0 / 0 / 198 | 0 / 0 / 0 | 0 / 0 / 198 | 0 |

At 144 MHz the late-fall fixture misses 198 of 11,160 phase classes at
`d=5`. The same fixture at `d=4` misses 6,982 classes.

A reproducer uses a single measured stimulus (ss/−40°C/2.97 V, 4 ns,
2.0 V), H+, 96 MHz, zero clock jitter, +18 ns on all falling crossovers
and sampler phase 0.22 tick. The first K lasts 65⅓ ns. The on-time RXD
capture ticks are −5, 1, 11, 17, 27, 32, 43 and 56. If the fall at 43
arrives one tick late, the counter strobes J at 35 **and 43** before it
re-centers at 44. That inserts a J and breaks the match. The regression
replays both capture outcomes.
[Executable witness](../scripts/test_rx_gate1.py)

### Single-ended qualification

The replay pairs adjacent transitions from #573's measured triples at the
same PVT, taking any of the five stimuli for each, and samples all three
chains on one clock. It follows the RXD strobe schedule: the first-K
confirmation, then for payload runs the data strobe and each repeat until
the next RXD edge cancels them. All six captures are independently on time
or one tick late. The first run is continuous over the nominal UI ± 25 ns.
Payload runs cover one through seven bits at either level. For a run of
`m` bits the pad spacing ranges continuously from `m × nominal UI − 18.5 ns`
to `m × nominal UI + 18.5 ns`. This Table 7-9 line envelope includes source
frequency error. The replay uses a constant receiver period at each endpoint
and 50% duty. A case is one PVT point, stimulus pair, run and endpoint. It
counts once if any sampler phase, spacing and capture assignment reaches
the outcome. The four endpoints give 4,500 first-K and 63,000 payload cases
per candidate. Endpoints with the same receiver clock repeat the same SE
cases. These counts have no probability interpretation.

| Candidate | Delay `d` (ticks) | First-K confirmation: raw SE0 / SE1 | Payload strobes: raw SE0 / SE1 | Qualified SE0, any tick |
|---|---:|---:|---:|---:|
| 48 MHz rising | 1 | 1,768 / 4,500 | 62,720 / 63,000 | 0 |
| 48 MHz both edges | 3 | 0 / 4,500 | 52 / 13,222 | 0 |
| 72 MHz rising | 2 | 0 / 4,500 | 37,060 / 60,558 | 0 |
| 96 MHz rising | 3 | 0 / 4,500 | 52 / 13,222 | 0 |
| 144 MHz rising | 5 | 0 / 4,500 | 0 / 20 | 0 |

**Raw SE0 does reach strobes**, because the following transition can move one
SE chain while the RXD detector still holds the old level. At H+, 48 MHz
rising, take the 20 ns / 1.3 V stimulus both ways at ff/27°C/3.63 V, a
58⅓ ns first bit and phase 0.06 tick. The on-time (RXD, RXDP, RXDM) captures
are (1,1,1) and (3,3,3). Allowed captures (2,1,1) and (4,4,3) give raw SE0 on
the confirmation at tick 3. Tick 2 was K, so the two-low qualifier stays
clear. SE1 also reaches a repeat: in the payload witness above, with both SE
chains on time, RXDM rises at 42 and RXDP falls at 44, so the repeat at 43
reads SE1. An immediate veto on either raw code would discard differential
data.

The seven-bit Table 7-9 interval is 564.833–601.833 ns. At H+, 96 MHz
and `d=3`, take 4 ns / 1.3 V in both directions at tt/−40°C/2.97 V,
a K→J opening, a J→K closing at 601.75 ns and phase 0.36 tick.
The on-time capture triples are (0,0,1) and (59,59,58). Delaying the
closing RXD and RXDP by one tick gives (60,60,58). The repeat at tick 59
then reads SE1. No replayed case produces two consecutive low samples.
[Seven-bit boundary regression](../scripts/test_rx_gate1.py)

At either polarity the analog rising SE crosses before the falling SE.
Quantization on the same monotone clock preserves that order until a chain
slips, so **on the measured #573 waveforms**, each false both-low run from a
J/K crossing lasts at most **one tick** under `u=2`. The two-low qualifier
suppresses these transients in that replay, including between strobes. Neither
result holds for every waveform within the edge-time and crossover limits
([witness](#qualifier-veto-outside-the-573-sweep)). Allowing clock jitter, duty error where applicable and unequal
capture, the upper bounds on both-high samples per crossing are respectively
3, 4, 3, 4 and 5 ticks in the table's order. At the two static differential
levels both-high can persist indefinitely. Genuine EOP onset/release, reset
and the UTMI LineState latency remain gate 3 work.

### Qualifier veto outside the #573 sweep

The #573 bench drives linear ramps. A monotone pair with a slope that changes
during the edge produces false SE0 on analog J→K, with 19.8 ns (10–90%) edges
crossing at 1.31 V. At TT/−40°C/3.63 V on the same extracted DUT, 36 Ω per
pad, the source points are:

```text
time (ns)    0    48    50    52    53    54    67.8   69.8   71.8
D+   (V)    3.3   3.3   2.97  1.34  1.31  1.00   0.99   0.33   0
D−   (V)    0     0     0.33  1.28  1.31  1.34   1.36   2.97   3.3
```

The first K closes one H+ source UI after the 53 ns crossover. Later SYNC
transitions are 5 ns ramps centered on the source bit boundaries. RXD falls at
61.258 ns, RXDP falls at 62.427 ns and RXDM rises at 69.755 ns, giving
**7.328 ns of false SE0**. At H+, 144 MHz the tick is 6.962 ns. With ticks at
62.600 and 69.562 ns, zero jitter and every capture on time, RXD reads K on
both and RXDP/RXDM read 0/0 on both. The second is the first-K confirmation at
`d=5`, so **the two-low qualifier vetoes the first K and SYNC is not
acquired**. The RXD-only scorer, given all eight captured RXD edges, reports
`first_k_missed=0` and `missed_acquisitions=0`.

These numbers come from one local ngspice-47 run (50 ps maximum step, models
of open_pdks `c6d73a35f524070e85faff4a6a9eef49553ebc2b`). It is a single
corner and phase. The worst false-SE0 duration over allowed waveforms is
unbounded by this evidence, and so is the number of qualifier samples needed
to reject it. Gate 1 stays open on this point as well.
[Testbench](rx_false_se0_witness.py) ·
[Regression on the captured edges](../scripts/test_rx_gate1.py)

## Differential polarity and decision 4

Across all 45 #573 corners, 2.4/2.1 V gives RXD=1 (J) and 2.1/2.4 V
gives RXD=0 (K). RXDP/RXDM read 1/1 for both. At ±200 mV differential
the extracted sensitivity sweep separately checks each polarity at
0.8, 1.65 and 2.5 V common mode at all 45 corners. Minimum J output is
0.999998 VDD and maximum K output is 0.00000735 VDD. The largest absolute
threshold is 83.97 mV at 2.5 V common mode, fs/125°C/2.97 V. These are
discrete common-mode checks spanning the specified range. The record pins
the selected differential extraction (`d308795d…1fd74d`) and its DC bench.
[Extracted sensitivity record](../sim/diff-receiver-sensitivity/records/20261117-013614-7cd74e7.md)

**Proposed wording for DR-0004 decision 4 review**

“Add digital input
`rxd` from `differential_receiver.RXD`. Use synchronized RXD as the sole
J/K polarity for SYNC, NRZI and destuffing. Use synchronized RXDP/RXDM to
qualify SE0, EOP, reset and UTMI LineState. Ignore RXD during qualified
SE0. A both-high SE pair alone cannot invalidate differential data.”

**Open against this wording:** a two-sample SE0 qualifier can veto a first K
during an analog J→K transition
([witness](#qualifier-veto-outside-the-573-sweep)). Adoption needs a false-SE0
bound over the accepted input waveforms and a qualifier rule that does not
reject acquisition within that bound.
The operator decision, pin-table change and production implementation follow
the DR-0003 gates. [Current DR-0004 decision](../spec/decisions/0004-digital-analog-pin-contract.md#decisions)

## Mismatch and late-event evidence

The extracted differential DC campaign has 100 mismatch draws at each of
45 PVT points, 4,500/4,500 passing, at the same three common modes. Within
corner, threshold sigma spans 4.5–7.6 mV. Its deterministic control has
zero sigma and both split-offset controls complete. The schematic SE
campaign has 4,500/4,500 passing threshold draws **per receiver**.
The joint dynamic RXD/RXDP/RXDM delay and overlap bounds in #573 have
**zero mismatch draws**. DC threshold sigma alone supplies no delay
distribution or worst-case timing derating.
[Differential campaign and DUT hashes](../sim/diff-receiver-mc/results/20261228-extracted-n100-controls/summary.json)
[Single-ended campaign and schematic provenance](../sim/se-receiver-mc/README.md)

The system target in events per operating hour is **unassigned**. RXD,
RXDP and RXDM each need a selected GF180 synchronizer cell, characterized
resolution time constant and aperture/prefactor per PVT, and minimum
available resolution time including clock-to-Q, clock skew, route and
next-stage setup. Both-edge capture needs the shortest delivered half-cycle.
Alternating data can toggle each input 12.006 million times/s at the fast
host endpoint or 12.030 million/s on the stress grid. A bound on all
transitions including glitches and EOP is missing. For each candidate use
its maximum sample frequency (nominal tick rate × 1.0025) and evaluate
each chain at the **same** corner. Sum the three upper event rates per
hour, then compare the largest corner sum with the agreed target.
No characterized sum can be computed from the committed inputs. The
two-tick latency remains unverified for all three chains.
