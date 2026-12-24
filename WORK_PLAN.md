# Work plan

<!-- guide:plan-body:start -->
_Generated: 2026-12-24T12:31:28Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#574**: feat(scripts): check DR-0003's gate 1 phase-error budget against a skew record *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#246**: T1 item 3 (DRC clean, analog partition): klt drc on the committed analog GDS with coverage disclosed *(held)*
- **#249**: T1 item 5 (Full corner verification): propose a spec 8.2 driver-jitter decision record so 5.analog's declared gap can close *(held)*
- **#339**: Merge se_receiver_dp and se_receiver_dm into one se_receiver cell: same circuit, byte-identical layout, identical PVT results *(held)*
- **#461**: Re-cite T1 item 7.digital with a content_hash once the klt pin carries the klayout-tools#5550 provenance block *(held)*
- **#462**: Finish se_receiver merge: fleet PVT/MC records, superseding LVS/ERC evidence, re-keying (part 2 of #339) *(held)*
- **#538**: Move the repository klayout-tools pin from 0.9.2 to 0.10.0 for the item 7.digital replay
- **#539**: Analog layout replay gate fails at klt 0.10.0: the plan stage routes differently *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#538**: Move the repository klayout-tools pin from 0.9.2 to 0.10.0 for the item 7.digital replay
- **#572**: Work out the receive phase-error budget that DR-0003 gate 1 asks for, as a checked script
- **#573**: Measure single-ended and differential receiver skew over USB edge rates and crossover voltages

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#463**: refactor: merge se_receiver_dp/dm into one se_receiver cell (DR-0013) *(held)*

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#574**: feat(scripts): check DR-0003's gate 1 phase-error budget against a skew record — closes #572 *(held: champion ratification hold)*

## Proposed

Issues carrying `loom:curated`.

- **#339**: Merge se_receiver_dp and se_receiver_dm into one se_receiver cell: same circuit, byte-identical layout, identical PVT results *(curated)* *(held)*
- **#538**: Move the repository klayout-tools pin from 0.9.2 to 0.10.0 for the item 7.digital replay *(curated)*
- **#572**: Work out the receive phase-error budget that DR-0003 gate 1 asks for, as a checked script *(curated)*
- **#573**: Measure single-ended and differential receiver skew over USB edge rates and crossover voltages *(curated)*

## Proposed (Architect / Hermit)

- **#320**: Fold flow/request-usb-utmi-phy-par-sdf.json into request-usb-utmi-phy-par.json: 71-line unguarded duplicate *(hermit)* *(held)*
- **#339**: Merge se_receiver_dp and se_receiver_dm into one se_receiver cell: same circuit, byte-identical layout, identical PVT results *(hermit)* *(held)*
- **#350**: Fold verification/test_usb_utmi_txoe.py into test_usb_utmi_phy.py: its stated reason (routed netlist has no txoe port) ended at #131 *(hermit)* *(held)*
- **#562**: Freeze the analog envelope-agreement tables and remove their one-off generator sim/envelope_agreement.py *(hermit)* *(held)*

## Epics

- **#3**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 0 |
| Important | 7 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 3 |
| Held, no other bucket | 3 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 1 |
| Curated | 4 |
| Architect / Hermit proposals | 4 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
