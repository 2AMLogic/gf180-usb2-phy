# Work plan

<!-- guide:plan-body:start -->
_Generated: 2026-12-27T22:08:19Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#540**: chore: move the klayout-tools pin from 0.9.2 to 0.10.10 *(held: champion merge-risk hold)*
- **#592**: spec: ratify DR-0009 on merge and put its driver-jitter limit into §8.2 (#249) *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#246**: T1 item 3 (DRC clean, analog partition): klt drc on the committed analog GDS with coverage disclosed *(held)*
- **#249**: T1 item 5 (Full corner verification): propose a spec 8.2 driver-jitter decision record so 5.analog's declared gap can close
- **#339**: Merge se_receiver_dp and se_receiver_dm into one se_receiver cell: same circuit, byte-identical layout, identical PVT results *(held)*
- **#461**: Re-cite T1 item 7.digital with a content_hash once the klt pin carries the klayout-tools#5550 provenance block *(held)*
- **#462**: Finish se_receiver merge: fleet PVT/MC records, superseding LVS/ERC evidence, re-keying (part 2 of #339) *(held)*
- **#538**: Move the repository klayout-tools pin from 0.9.2 to 0.10.0 for the item 7.digital replay

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#249**: T1 item 5 (Full corner verification): propose a spec 8.2 driver-jitter decision record so 5.analog's declared gap can close
- **#538**: Move the repository klayout-tools pin from 0.9.2 to 0.10.0 for the item 7.digital replay
- **#579**: Repeat the differential receiver mismatch Monte Carlo on the extracted netlist

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#463**: refactor: merge se_receiver_dp/dm into one se_receiver cell (DR-0013) *(held)*

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#540**: chore: move the klayout-tools pin from 0.9.2 to 0.10.10 — closes #538 *(held: champion merge-risk hold)*
- **#592**: spec: ratify DR-0009 on merge and put its driver-jitter limit into §8.2 (#249) *(held: champion ratification hold)*

## Proposed

Issues carrying `loom:curated`.

- **#249**: T1 item 5 (Full corner verification): propose a spec 8.2 driver-jitter decision record so 5.analog's declared gap can close *(curated)*
- **#339**: Merge se_receiver_dp and se_receiver_dm into one se_receiver cell: same circuit, byte-identical layout, identical PVT results *(curated)* *(held)*
- **#375**: Prove and ratify manifest-backed verification evidence: mint the first record, klt artifact verify it, amend DR-0008 *(curated)* *(held)*
- **#538**: Move the repository klayout-tools pin from 0.9.2 to 0.10.0 for the item 7.digital replay *(curated)*
- **#579**: Repeat the differential receiver mismatch Monte Carlo on the extracted netlist *(curated)*

## Proposed (Architect / Hermit)

- **#339**: Merge se_receiver_dp and se_receiver_dm into one se_receiver cell: same circuit, byte-identical layout, identical PVT results *(hermit)* *(held)*
- **#562**: Freeze the analog envelope-agreement tables and remove their one-off generator sim/envelope_agreement.py *(hermit)* *(held)*
- **#590**: Drop the unreachable klt-already-routed path (force / routed filter) from _route_scripted *(hermit)* *(held)*
- **#593**: Use evidence_store directly instead of re-exporting the manifest schema from the offline checker *(hermit)* *(held)*
- **#595**: Require a staging directory for simulation netlist snapshots *(hermit)* *(held)*

## Epics

- **#3**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 0 |
| Important | 6 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 3 |
| Held, no other bucket | 2 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 2 |
| Curated | 5 |
| Architect / Hermit proposals | 5 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
