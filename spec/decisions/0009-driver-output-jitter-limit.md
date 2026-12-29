# DR-0009 — Numeric limit for the §8.2 driver-output timing-jitter row

- **Status**: Accepted — **ratified on merge** of this PR (PR #592, issue
  #249), once both the EE key and the market key have approved this PR's
  head; see "Ratification" below.
- **Date**: 2026-10-27
- **Raised by**: Builder agent, issue #249
- **Does not change**: any ratified numeric value or bound, the
  full-speed-only, device-only, UTMI-boundary scope, or any existing
  evidence record. The §8.2 driver-output timing-jitter row had no number:
  its note left the limit an open item until the limits were pulled from the
  physical specification text. PR #592 closes that item by amending §8.2
  (the row and its note), §11 and §13, as Decisions 1 and 5 record.

## Context

T1 item 5 (full corner verification) renders `unmet` only because §8.2's
"Driver-output timing jitter" row has no numeric limit to grade against. The
§8.2 note says the limit must be "pulled verbatim from the physical USB 2.0
specification text" before any `sim/` record claims pass/fail, and that the
section numbers (§7.1.13–§7.1.15) were unconfirmed. The row is therefore
recorded as engineering data (`sim/driver-jitter/records/20261015-104027-d109790.md`)
and its envelope is deliberately uncited, since an envelope with no limited
measurement grades `pass` vacuously (klayout-tools#3769).

## Source (quoted, not recalled)

Text taken from *Universal Serial Bus Specification, Revision 2.0*, April 27,
2000, as extracted from a third-party mirror of the PDF
(`https://eater.net/downloads/usb_20.pdf`, 2026-10-27). The repo does not hold
the document, so the ratifier should re-check these quotes against the
usb.org copy.

**§7.1.13.1.1 Low-/full-speed Data Source Jitter:**

> The data jitter is measured with the same load used for maximum rise and
> fall times and is measured at the crossover points of the data lines, as
> shown in Figure 7-36.
>
> For full-speed transmissions, the jitter time for any consecutive
> differential data transitions must be within ±2.0 ns and within ±1.0 ns
> for any set of paired (JK-to-next JK transition or KJ-to-next KJ
> transition) differential data transitions.
>
> These jitter numbers include timing variations due to differential buffer
> delay and rise and fall time mismatches, internal clock source jitter, and
> noise and other random effects.

**§7.1.15.1 / Table 7-4 Full-speed Jitter Budget**, row "Source Driver
Jitter": next transition 2.0 ns, paired transition 1.0 ns. The table lists
"Source Frequency Tolerance (worst-case)" as a separate row (0.21 ns/bit) and
the text says the frequency-tolerance component "has been allocated to the
appropriate device", so the ±2.0 / ±1.0 ns above are the driver's own
allotment, not a share of a larger source number.

Correction to the §8.2 pointer: the limit is in §7.1.13.1.1; §7.1.15 is the
*receiver* jitter section and carries the budget table that confirms it.

## Derivation to this block's share

This block is the full-speed source driver, so its share of the system
budget is the Table 7-4 "Source Driver Jitter" row in full: no further
apportioning. Hub jitter, destination frequency tolerance and the receive
budget belong to other devices in the path.

The specification's full-speed electrical table also states a looser bound for
the source as a whole: "Source Jitter Total (including frequency tolerance)",
TDJ1 ±3.5 ns to next transition and TDJ2 ±4.0 ns for paired transitions.
§7.1.15.1 adds that "The output driver jitter can be traded off against the
device clock accuracy in a particular implementation as long as the jitter
specification is met." This record takes the stricter "Source Driver Jitter"
figures and does not use that trade. A later failure against them is therefore
a failure of this block's target, not by itself USB 2.0 non-compliance.

## Decisions

1. **Branch taken: numeric limit** (not "not pass/fail"). Add to the §8.2
   graded row set, for the driver-output timing-jitter row, measured at the
   differential crossover into the §6 50 pF load:
   - consecutive transitions: |deviation| ≤ **2.0 ns**
   - paired transitions: |deviation| ≤ **1.0 ns**
2. **Mapping to measurements** (`sim/driver-jitter`). The testbench reduces
   each crossing to `dev[k]`, its deviation from the bit grid anchored on the
   first crossing. The consecutive limit applies to `jit_cons_max_ps`, the
   largest deviation of any consecutive-transition interval from its nominal
   bit count. The paired limit applies to `jit_pair_max_ps`,
   `max(abs(dev[k+2] - dev[k]))` over every `k`: transitions alternate in
   direction, so crossings `k` and `k+2` are a JK transition and the next JK,
   or a KJ and the next KJ. The existing request does not compute
   `jit_pair_max_ps`; the evidence step of Decision 5 adds it. The
   peak-to-peak `jit_grid_pp_ps` is an upper bound on it (no pair can exceed
   the spread of all crossings), so a spread within 1.0 ns shows the measured
   pairs pass, but a larger spread shows nothing either way and is not graded.
   For example, grid deviations alternating between 0 and 1.5 ns have a
   1.5 ns spread and a 1.5 ns consecutive error, yet every pair's error is
   zero.
3. **What a pass would and would not show.** The existing testbench drives an
   ideal PWL stimulus, so its deviations are the driver's buffer delay and
   rise/fall mismatch only. The spec figure also includes internal clock
   source jitter and noise, which this block's simulation does not model.
   A pass is therefore evidence about the driver's contribution, not a claim
   about the whole source, and not about the TDJ1/TDJ2 total, which includes
   frequency tolerance. Any claim wording must say so.
4. **Expected margin (engineering data, not a verdict).** Across the 45
   corners of record 20261015-104027-d109790 the largest `jit_grid_max_ps` is
   0.163 ps and the largest `jit_cons_max_ps` is 0.143 ps (peak-to-peak
   columns reach 0.261 ps). That is more than 6000× inside 1.0 ns and more
   than 13000× inside 2.0 ns. The current record,
   `20261207-010219-330eed6` (the extracted re-routed driver, issue #484),
   reads 16.70 ps for `jit_grid_pp_ps` and 16.43 ps for `jit_cons_max_ps` at
   their largest corners: about 60× inside 1.0 ns and about 120× inside
   2.0 ns. Neither record is graded, since both were minted without the
   limits, and neither exercises the longest legal transition intervals
   (Decision 5); the verdict belongs to the new record of Decision 5.
5. **The spec text, and the evidence step.** PR #592 puts the limits into
   §8.2: the driver-output timing-jitter row names them, and the note under
   the §8.2 table replaces the open item it carried with their source. The
   §11 signoff bullet and the §13 reference note say the same. No other
   ratified text changes. **The evidence step is separate and follows the
   merge**: extend the `sim/driver-jitter` stimulus as below, put the limits
   into its request per Decision 2, re-mint the envelope (append-only), cite it with
   `rows: ["driver-output-timing-jitter"]`, drop the declared gap and
   regenerate the report (issue #249). The existing limit-free envelope is
   not cited.

   **Stimulus the graded record must cover.** Bit stuffing permits seven bit
   periods between transitions (six ones, then the stuffed zero), and so
   fourteen across a pair. The existing request's longest interval is six bit
   periods and its longest paired interval seven, so it cannot detect a
   crossing delay that changes only after a longer run. The graded record
   must include seven-bit-period intervals in both line states (J and K) and
   fourteen-bit-period pairs of both polarities (JK to next JK, KJ to next
   KJ); three consecutive seven-bit intervals provide all four. The
   testbench's indices and measurements change with the stimulus, and the
   full 45-corner set is run again. The same step replaces the pre-amendment
   claim text in `sim/driver-jitter/testbench/tb.json` and the header of
   `driver_jitter_tb.spice`, which still say §8.2 has no confirmed limit.

## Alternatives rejected

- **Not a pass/fail row for this block.** The spec gives a numeric limit for
  exactly this quantity at the source driver, so there is no reason to remove
  the row from grading.
- **Amending §8.2 without ratification.** The amendment is this record's: it
  lands only in the PR whose merge ratifies the record, and not before.
- **Citing the existing limit-free envelope.** It would grade `pass`
  vacuously (klayout-tools#3769).
- **Stating figures without a quote.** Rejected by the §8.2 note; the figures
  above are quoted from the specification text.
- **Grading paired transitions on `jit_grid_max_ps`**, the 2026-10-27
  wording. Rejected on re-derivation (Decision 2): a pair's deviation is a
  difference of two grid deviations, which that measurement bounds only by
  twice itself.
- **Grading paired transitions on `jit_grid_pp_ps`.** It is an upper bound
  over all crossings, including opposite-polarity pairs the specification
  does not limit, so it can fail a driver that meets the paired limit
  (Decision 2).
- **Grading the existing 18-bit pattern.** It stops at six-bit intervals,
  short of the seven that bit stuffing permits (Decision 5).

## Ratification

This record is a spec-target record: it adds a graded limit to a ratified
spec row. It is ratified by the merge of PR #592, and only once both
reviewer keys — the EE key (`ratification/ee-key/SKILL.md`) and the market
key (`ratification/market-key/SKILL.md`), each applied by a session that is
not this PR's author — have approved this PR's head
(`.loom/docs/ratification-lane.md`, "The gate"). The Builder that opened
PR #592 invoked neither key and does not ratify this record. The EE key's
first check is the quoted text under "Source" against the usb.org copy of
USB 2.0 §7.1.13.1.1 and Table 7-4. A key's rejection holds the merge: the PR
stands under the Champion's ratification hold
(`.loom/docs/ratification-hold.md`) until both keys approve its current
head. After the merge the operator may veto within 24 hours of the merge
timestamp, by revert or by reopening this decision
(`.loom/docs/ratification-lane.md`, "The post-merge veto").

## Revision history

- **2026-10-27**: raised with the limits, their source quotes and Decisions
  1–5 (PR #253). Status `Proposed`.
- **2026-10-30**: operator ruling on issue #249 (attended `fleet:decide`,
  round 20261029-r3, question h47) routes the record to the two-key review
  lane; no ruling on the limit itself.
- **2026-12-26**: PR #592 (released on issue #249 the same day;
  auto-selected under `--yolo`, not an operator ruling) carries the
  ratification. The status line becomes ratified-on-merge. §8.2 (the row and
  its note), §11 and §13 are amended in the same PR to carry the limits.
  "Does not change" and Decision 5 are reworded for that state, Decision 2's
  paired-limit mapping moves from `jit_grid_max_ps` to the same-polarity
  `jit_pair_max_ps`, Decision 5 gains the seven- and fourteen-bit stimulus
  requirement, and Decision 4 gains the current record's figures. The limits, the quoted
  source text and the branch taken are unchanged.
- **2026-12-29**: EE and market key findings at the previous head of PR #592.
  The TDJ1/TDJ2 source total and the §7.1.15.1 trade are stated here and in
  the §8.2 note, and Decision 5 gains the testbench claim text. The stale
  "no limit" statements in `docs/chipalooza/challenge-5-proposal.md` (row J
  and the bench plan) and `docs/characterization-report.md` are corrected. The
  limits are unchanged.
