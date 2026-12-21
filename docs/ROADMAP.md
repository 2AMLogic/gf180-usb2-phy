# Roadmap

`gf180-usb2-phy` is a full-speed (12 Mbps), device-only USB 2.0 PHY on the open
gf180mcu PDK, ending at the UTMI boundary, built to be finished and verified
with the open flow and to surface klayout-tools (`klt`) gaps along the way.
The deliverable it is driving toward is every T1 (design-evidence tier) row
graded `met` in its machine-graded signoff manifest, with no ratified spec row
relaxed to get there (tracking issue #3). Today 18 of 22 rows are `met`; the
three `unmet` rows are all in the analog partition.

Status as of 2026-12-21, `main` @ `31fa9bef`.

This file orders the work; it is not evidence. The verdict of record stays the
machine-graded manifest (`manifests/gf180-usb2-phy.json`, frozen report
`manifests/t1-signoff-report.json`, explained in `manifests/README.md`) and the
per-row index `sim/spec-coverage.md`. Tracker state is as read on 2026-12-21.

## Where it stands

Spec ratified 2026-08-10 (`spec/usb2-device-phy.md`). Nothing has been taped
out; `measurements/` stays empty until then.

The frozen report, graded by `klt` 0.9.2, reads **18 of 22 T1 item rows `met`,
one `not_applicable`, three `unmet`, tier `null`**. The digital partition is
`met` on every row that applies to it (item 6 is `not_applicable` there). The
three unmet rows are all analog:

| T1 item (analog) | Report says | What is missing | Issue |
|---|---|---|---|
| 3 DRC clean | `unmet`, `no_evidence` | a cited `klt drc` envelope per block, for the post-merge block set | #246 |
| 5 Full corner verification | `unmet`, `partial_coverage` | spec 8.2 has no numeric driver-jitter limit to grade against | #249 |
| 7 Post-layout verification | `unmet`, `no_evidence` | a citable `klt pex` report per block | none open |

What has landed since the 2026-11-15 edition of this file:

- **Analog post-layout PVT exists for all five blocks.** Every analog `sim/`
  experiment was re-run over the 45-corner matrix on extracted netlists (#51,
  #53, both closed 2026-12-07). The receivers and the D+ pull-up pass. The
  driver's rise time, fall time and crossover failed on its first routed
  layout and pass 45/45 on the re-routed stream (#484;
  `sim/driver-signal-quality/records/20261207-010219-330eed6.md`). No limit was
  relaxed. `sim/spec-coverage.md` carries the per-row numbers.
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

Almost nothing is dispatchable: every path to the three unmet rows waits on a
ruling (see Blocked and waiting, and the 2026-12-15 Guide note on #3).

1. **Finish the single-ended receiver merge (#339, PR #463, then #462).** The
   operator ruled `merge-now` on 2026-11-18: one `se_receiver` cell
   instantiated twice, sequenced ahead of #246. PR #463 carries the first
   half and is held with failing CI and requested changes; #462 is the
   second half (fresh PVT and Monte Carlo records, superseding LVS and ERC
   evidence, re-keying the manifest). Done when `main` has four analog blocks
   and `npm run check:ci` passes.
2. **Routing-method counts for single-method analog layouts (#488).** In
   triage; a build-now ruling is recorded in the issue and awaits a verified
   resolution before Curator can enrich it.

## Next

- **Cite `3.analog` (#246).** After #462: one clean, pinned `klt drc` envelope
  per block in `layout/analog/provenance.json`, cited as a list, with the
  coverage block quoted in `manifests/README.md`. The pin precondition is
  discharged (#483); a 5/5 grade was reproduced on the pre-merge streams with
  a scratch manifest, which describes the wrong block set and is not cited.
- **Move the `klt` pin past 0.9.2 (#538, PR #540), then re-cite `7.digital`
  with a `content_hash` (#461).** At 0.10.0 the analog layout replay gate
  fails: no block regenerates fully routed (#539), so the move as written
  would break regeneration of every analog stream. Parked by operator ruling
  pending a later release; the target release is not chosen.
- **Cite `7.analog`.** The measurements exist; the citation does not. Item 7
  takes a `klt pex` report per block, none is citable on the committed
  streams, and a partial list would grade the whole partition `met`, so the
  citation lands only when every block has one. `manifests/README.md` records
  that this path has had no owner since #53 closed.

## Later

- **Close `5.analog` (#249).** The only declared gap is the driver-output
  timing jitter row. DR-0009
  (`spec/decisions/0009-driver-output-jitter-limit.md`) proposes a limit and
  is `Proposed`, not in force. It is a spec-target record, so it goes through
  the two key reviews in `ratification/` before the operator ratifies.
- **RX sampling against independent host clocks (DR-0003).** `Proposed`:
  direction selected, not ratified. The operator selected
  transition-resynchronized oversampling; the record carries the phase-error
  budget, leading candidates for sample rate and clock source, and six gates
  before any RTL. No RTL follows until all six close.
- **Folds queued behind the next digital layout regeneration** (#320, #350,
  and the first manifest-backed `post-layout-pvt` record, #375). All three
  are decided and wait on that event; no issue schedules it.
- **Staged move of the sim harness onto the shared `klt sim` runner (#195).**
  Direction ruled; cutover waits on a demonstrated capable executor.
- **Decision records still `Proposed`:** DR-0004 (pin contract, with items
  flagged for operator ruling) and DR-0007.
- **`VPU_REG` rail.** Row G of `docs/chipalooza/challenge-5-proposal.md` is
  recorded unmet at the 2.97 V supply corner. That is a spec decision record,
  not a design tweak, and none has been raised.

## Blocked and waiting

| Item | Waiting on |
|---|---|
| #3 tracker | every T1 row `met`; stays parked by design |
| #339 / PR #463 | an operator hold; clearing its record-lint errors needs evidence that belongs to #462 |
| #462 | PR #463 merging |
| #246 (`3.analog`) | #462 |
| #249 (`5.analog`) | ratification of DR-0009 (two key reviews, then the operator) |
| #538 / PR #540, #461, #539 | an operator choice of the klayout-tools release to pin |
| `7.analog` citation | an owner, and `klt pex` reports on the committed streams |
| #320, #350, #375 | the next digital layout regeneration |
| #195 | a verified executor for the shared runner |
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

1. Which klayout-tools release should the repository pin move to (#538, PR
   #540), given that 0.10.0 breaks the analog layout replay gate (#539) and
   later releases exist?
2. Who owns the `7.analog` citation now that #53 is closed: should an issue
   be opened to mint a `klt pex` report per block on the committed streams,
   and should it wait for the receiver merge (#462) so it covers four blocks
   rather than five?
3. DR-0003: which sampling rate and clock source close its first two gates,
   so the remaining gates and then RTL can start?
4. `VPU_REG`: does the block regulate the pull-up rail itself, or does the
   spec take a narrower supply guarantee?
5. Once every T1 row is `met`, is there a next deliverable (for example the
   test-chip wrapper RTL that `docs/chipalooza/challenge-5-proposal.md` lists
   as open), or is the block finished at T1?
