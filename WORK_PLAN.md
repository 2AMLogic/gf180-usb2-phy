# Work plan

<!-- guide:plan-body:start -->
_Generated: 2026-12-25T15:46:14Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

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
- **#539**: Analog layout replay gate fails at klt 0.10.0: the plan stage routes differently
- **#586**: Regenerate the digital physical chain: layout and gate-level evidence predate the #582 SYNC detector change *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#539**: Analog layout replay gate fails at klt 0.10.0: the plan stage routes differently

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#538**: Move the repository klayout-tools pin from 0.9.2 to 0.10.0 for the item 7.digital replay
- **#582**: RX misses a packet that starts with no idle bit after an EOP following a K-ending packet

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#463**: refactor: merge se_receiver_dp/dm into one se_receiver cell (DR-0013) *(held)*
- **#587**: rtl: receive a packet that starts at gap 0 after a K-ending packet (#582)

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

_None._

## Proposed

Issues carrying `loom:curated`.

- **#339**: Merge se_receiver_dp and se_receiver_dm into one se_receiver cell: same circuit, byte-identical layout, identical PVT results *(curated)* *(held)*
- **#538**: Move the repository klayout-tools pin from 0.9.2 to 0.10.0 for the item 7.digital replay *(curated)*
- **#539**: Analog layout replay gate fails at klt 0.10.0: the plan stage routes differently *(curated)*
- **#579**: Repeat the differential receiver mismatch Monte Carlo on the extracted netlist *(curated)* *(held)*
- **#582**: RX misses a packet that starts with no idle bit after an EOP following a K-ending packet *(curated)*
- **#586**: Regenerate the digital physical chain: layout and gate-level evidence predate the #582 SYNC detector change *(curated)* *(held)*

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
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 8 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 2 |
| Held, no other bucket | 3 |
| PRs awaiting review | 2 |
| Approved PRs awaiting merge | 0 |
| Curated | 6 |
| Architect / Hermit proposals | 4 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
