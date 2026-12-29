# Roadmap

`gf180-usb2-phy` is a full-speed (12 Mbps), device-only USB 2.0 PHY on the open
gf180mcu PDK, ending at the UTMI boundary, built to be finished and verified
with the open flow and to surface klayout-tools (`klt`) gaps along the way.
The deliverable it is driving toward is every applicable T1 (design-evidence
tier) row graded `met` in its machine-graded signoff manifest, with no
ratified spec row relaxed to get there (tracking issue #3). Today 17 of 22
rows are `met` and one is `not_applicable` (item 6 in the digital partition,
which has no statistical row). The four `unmet` rows are all in the analog
partition; closing them gives 21 `met` and one `not_applicable`, and that is
the target.

**Since 2026-12-26 (#586):** the #582 RTL has a regenerated digital chain.
The pinned deck reports zero DRC violations after removing the overlapping
Metal3 via split, and the frozen report has all applicable digital rows
`met`.
[Digital DRC record](../verification/records/digital-drc/records/20261226-054917-a284deb5.md)

Status as of 2026-12-21, `main` @ `31fa9bef`.

This file orders the work; it is not evidence. The verdict of record stays the
machine-graded manifest (`manifests/gf180-usb2-phy.json`, frozen report
`manifests/t1-signoff-report.json`, explained in `manifests/README.md`) and the
per-row index `sim/spec-coverage.md`. Tracker state is as read on 2026-12-21.

## Where it stands

Spec ratified 2026-08-10 (`spec/usb2-device-phy.md`). Nothing has been taped
out; `measurements/` stays empty until then.

The frozen report, graded by `klt` 0.10.10, reads **17 of 22 T1 item rows `met`,
one `not_applicable`, four `unmet`, tier `null`**. The digital partition is
`met` on every row that applies to it (item 6 is `not_applicable` there). The
four unmet rows are all analog:

| T1 item (analog) | Report says | What is missing | Issue |
|---|---|---|---|
| 3 DRC clean | `unmet`, `no_evidence` | a cited `klt drc` envelope per block, for the post-merge block set | #246 |
| 5 Full corner verification | `unmet`, `partial_coverage` | monotonicity checks on both driver transitions and the DR-0009 jitter run on the delivered driver with exact crossover count at the PDK pin | #540, #249 |
| 6 Statistical evidence | `unmet`, `no_evidence` | receiver mismatch on the delivered extraction and a pull-up mismatch model | DR-0011 |
| 7 Post-layout verification | `unmet`, `no_evidence` | a citable `klt pex` report per block | none open |

What has landed since the 2026-11-15 edition of this file:

- **Analog post-layout PVT exists for all five blocks.** The original eight analog PVT
  experiments indexed in `sim/spec-coverage.md` were re-run over the
  45-corner matrix on extracted netlists (#51, #53, both closed 2026-12-07).
  The first routed driver failed its rise/fall and crossover limits. The
  re-routed driver met them on the December 7 worker sweep (#484). On the
  0.10.10 extraction, the §4 receiver, §5 pull-up and §6 driver results
  are **unconfirmed at the repository PDK pin**. The nine deterministic
  campaigns ran on open_pdks `f6eeac7d`. Confirmation requires reruns at
  `c6d73a35`, including the fixed-per-die trim check for the pull-up.
  [Per-row results](../sim/spec-coverage.md)

  Of the two receiver Monte Carlo campaigns (`sim/diff-receiver-mc/`,
  `sim/se-receiver-mc/`), the differential one has a post-layout repeat
  (#579, closed 2026-12-28) with all four variants at N=100 on the 0.9.2
  extraction, graded with the schema-2 campaign grader
  (`sim/diff-receiver-mc/results/20261228-extracted-n100/`). `mismatch` and
  `control` are complete -- 4500 / 4500 units each at 45 / 45 points, control
  sigma exactly 0 on all nine measurements, mismatch threshold sigma 0.0045 to
  0.0076 V above 0 at every point -- and the pooled mismatch distribution
  matches the schematic within 0.23 mV of mean and 4 % of sigma on all three
  `vth_*` rows. `degraded_neg` is detected on all three `hi_*` rows. The
  campaign is **not cited** for `6.analog`: the `degraded` (+0.25 V) control
  errors on 97 of 4500 draws (96 at `fs/2.970V/125C`, 1 at `fs/2.970V/27C`)
  because the offset pushes `vth_cm250_mv` past the bench's -0.5 V sweep
  edge. The split-offset repeat (#600) passed all seventeen gates on the
  same DUT (`d308795d…`). Mismatch coverage is pending for the 0.10.10
  extraction (`7e3e3bc5…`). The [campaign summary](../sim/diff-receiver-mc/README.md#differential-receiver-evidence-for-6analog)
  identifies both deliveries. The manifest omits the schematic
  regrade, and the single-ended campaign (`sim/se-receiver-mc/`) is still
  schematic-only: its committed results date from 2026-11-05 and its
  requests inline the schematic netlists under `design/netlist/`. The two
  December partial runs (`20261226-extracted-pilot/`,
  `20261226-extracted-n100-partial/`) are kept as historical schema-1
  records.
- **Resistor dimensions are checked** against the netlists (#370), closing
  the gap the analog LVS match declares (it compares MOS `L`/`W` only).
- **The `klt` pin moved 0.9.0 to 0.9.2** (#483) and the streams, LVS, ERC and
  DRC records were re-measured at it (`docs/klt-pin-history.md`).
- **DR-0003 has a selected direction** (#126, closed by PR #546): see Later.

What the `met` rows do not say, in the repo's own words: item `11.analog` is
a *structural* power-delivery claim, not a clean ERC verdict; `7.digital` is
a functional check against annotated cell delays, not a setup/hold signoff,
and its citation carries no `content_hash` (`manifests/README.md`).

## Now

Little is dispatchable. The path to `3.analog` no longer waits on a ruling:
the operator ruled on the receiver merge on 2026-12-21, and its next step is
a fleet run. The path to `5.analog` needs waveform checks for monotonicity
and the jitter-bench rerun with the exact crossover-count check. The path to
`7.analog` still waits on a ruling (see Blocked and waiting; the
2026-12-15 Guide note on #3 predates the receiver ruling).

1. **Finish the single-ended receiver merge in PR #463 (#339 and #462
   together).** The operator ruled `merge-now` on 2026-11-18: one
   `se_receiver` cell instantiated twice, sequenced ahead of #246. On
   2026-12-21 the operator ruled that #462's superseding evidence is folded
   into PR #463, so the cell merge and its evidence land in one merge and
   #462 closes with it. #462 is not a step after the PR. At head `20f9e7da`
   the record-lint errors are cleared by append-only superseding records and
   CI passes. Still owed in the same PR: fresh 45-corner PVT and Monte Carlo
   campaigns for the merged cell, the records that supersede the per-line
   ones, and the remaining citation re-keying. The campaigns need a worker
   that can submit batch jobs and store artifacts. The last attempt could do
   neither, so the PR is parked until it is redispatched on one. Done when
   `main` has four analog blocks, the merge has closed #462 and
   `npm run check:ci` passes.
2. **Routing-method counts for single-method analog layouts (#488).** In
   triage; a build-now ruling is recorded in the issue and awaits a verified
   resolution before Curator can enrich it.

## Next

- **Cite `3.analog` (#246).** After PR #463 merges: one clean, pinned
  `klt drc` envelope per block in `layout/analog/provenance.json`, cited as a
  list, with the coverage block quoted in `manifests/README.md`. The pin
  precondition is discharged (#483); a 5/5 grade was reproduced on the
  pre-merge streams with a scratch manifest, which describes the wrong block
  set and is not cited.
- **Move the `klt` pin past 0.9.2 (#538, PR #540), then re-cite `7.digital`
  with a `content_hash` (#461).** At 0.10.0 the analog layout replay gate
  fails: no block regenerates fully routed (#539), so the move as written
  would break regeneration of every analog stream. The operator selected
  0.10.10, which contains the upstream routing fix (klayout-tools#9174), and
  the five-block replay (`scripts/gen_analog_layout.py --check`) passes at it
  in PR #540. What remains is landing that PR, then the `7.digital` citation
  (#461).
- **Cite `7.analog`.** The measurements exist; the citation does not. Item 7
  takes a `klt pex` report per block, none is citable on the committed
  streams, and a partial list would grade the whole partition `met`, so the
  citation lands only when every block has one. `manifests/README.md` records
  that this path has had no owner since #53 closed.

## Later

- **Close `5.analog`.** Check both driver transitions for monotonicity
  over the 45-corner grid and exercise an in-rail reversal as a control.
  For the driver-output timing jitter row (#249), the December 29 DR-0009 repeat (#608) passed
  the exact crossover-count check and both jitter limits on the earlier
  driver. Run `sim/driver-jitter` on the delivered driver at the PDK pin
  before citing the envelope.
- **RX sampling against independent host clocks (DR-0003).** `Proposed`:
  direction selected, not ratified. The operator selected
  transition-resynchronized oversampling; the record carries a phase-error
  model, leading candidates for sample rate and clock source, and six gates
  before any RTL. [Issue #604](https://github.com/2AMLogic/gf180-usb2-phy/issues/604)
  tracks the open §7 failure. At +2500 and −2500 ppm the current RX
  failed 64-byte packets at every tested phase. Gate 1 is open. Rate
  selection requires a phase budget that closes with the receiver skew and synchronizer
  bounds in it. No RTL follows until all six close. Gate 1's phase-error
  budget is now a checked script (#572). It times `RXD` from the D+/D−
  differential crossover. Across the 0.10.10 receiver-only edge and crossover
  sweep on open_pdks `f6eeac7d`, 4x misses by 8.65 ns and 6x/72 MHz by
  1.70 ns (4 ns, 2.0 V). The
  loaded shared pad's contribution is unverified: its record times `RXD` from
  D+. The positive margins at 8x, 12x and both edges of 48 MHz are
  diagnostic. Closure requires crossover timing on the loaded five-block
  composite at the repository PDK pin.
  First-K recognition is open. The earlier check counted the SOP shift
  twice by stacking the Table 7-4 allowance on the first-bit distortion.
  Gate 1 still needs a validated acquisition rule, edge and crossover coverage
  on the loaded bus including false SE0 and SE1, receiver mismatch data,
  flip-flop metastability characterization and dynamic timing in the differential
  range.
- **Close the folds the #586 regeneration carried.** #320 (one P&R request)
  and #350 (the `txoe` tests in the main suite) are done in the tree and wait
  only on their issues closing; #375 has its first manifest-backed
  `post-layout-pvt` record (`20261226-045005-830975cc`) and still owes the
  `klt artifact verify` and the DR-0008 amendment.
- **Staged move of the sim harness onto the shared `klt sim` runner (#195).**
  Direction ruled, and the operator released the cutover on 2026-12-21: the
  four existing 45/45 batch records are accepted as parity evidence. The
  remaining work is PR #561, which is open with changes requested.
- **Decision records still `Proposed`:** DR-0004 (pin contract, with items
  flagged for operator ruling) and DR-0007.
- **`VPU_REG` rail.** Row G of `docs/chipalooza/challenge-5-proposal.md` is
  recorded unmet at the 2.97 V supply corner. That is a spec decision record,
  not a design tweak, and none has been raised.

## Blocked and waiting

| Item | Waiting on |
|---|---|
| #3 tracker | every applicable T1 row `met` (21 `met`, `6.digital` `not_applicable`); stays parked by design |
| #339, #462 / PR #463 | redispatch on a worker that can submit batch jobs and store artifacts, to run the 45-corner PVT and Monte Carlo campaigns and finish the superseding evidence and citation re-keying in the PR; #462 closes with the PR (operator ruling, 2026-12-21) |
| #246 (`3.analog`) | PR #463 merging |
| `5.analog` | Monotonicity checks, exact crossover-count rerun (#249) and report regeneration |
| `6.analog` | Receiver mismatch on the delivered extraction and the resistor mismatch model described in DR-0011 |
| #538 / PR #540, #461 | PR #540 (klayout-tools 0.10.10, five-block replay passing) landing; then the `7.digital` citation in #461 |
| `7.analog` citation | an owner, and `klt pex` reports on the committed streams |
| #320, #350, #375 | closing (#320 and #350 are in the #586 tree; #375 owes its verify and DR-0008 amendment) |
| #195 / PR #561 | PR #561 landing (open, changes requested); the executor prerequisite was lifted by the operator ruling of 2026-12-21 |
| #488 | a verified resolution of its decision block |
| #98 | parked as an audit-only record; no Builder deliverable |

#50 is an auto-maintained digest, not a work item.

## Not planned

- High-speed (480 Mbps), host or OTG operation (`README.md`, `CLAUDE.md`).
- A serial interface engine above UTMI: endpoints, CRC, enumeration.
- USB-IF compliance certification.
- Inheriting the broader scope of the sibling `sky130-usb2-phy` (`CLAUDE.md`).
- Relaxing a ratified spec row to make a result pass.

## Open direction questions

1. Who owns the `7.analog` citation now that #53 is closed: should an issue
   be opened to mint a `klt pex` report per block on the committed streams,
   and should it wait for the receiver merge (PR #463) so it covers four
   blocks rather than five?
2. DR-0003: which clock source (S1 or S2) does the operator choose for gate
   2? Gate 1 is engineering work that no choice closes: it needs a
   phase-error budget that closes at the candidate sampling rate, with the
   receiver skew bounds and the synchronizer late-event bound in it, and the
   rate is selected only if that budget closes. The 48 MHz reference can
   supply eight ticks per bit using both edges, with provisional margin
   under the proposed duty limit. The 72 MHz model misses a measured
   receiver-only case. Loaded-bus skew bounds, mismatch evidence, a
   metastability bound and SYNC acquisition validation are still needed
   before any rate can be selected. The remaining gates then precede RTL.
3. `VPU_REG`: does the block regulate the pull-up rail itself, or does the
   spec take a narrower supply guarantee?
4. Once every applicable T1 row is `met`, is there a next deliverable (for
   example the test-chip wrapper RTL that
   `docs/chipalooza/challenge-5-proposal.md` lists as open), or is the block
   finished at T1?
