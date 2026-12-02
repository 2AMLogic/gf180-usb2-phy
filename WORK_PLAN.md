# Work plan

<!-- guide:plan-body:start -->
_Generated: 2026-12-02T13:23:41Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#526**: Bump Repo Skills 0.26.1 -> 0.27.3 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#484**: differential_driver fails spec section 6 timing post-layout: cut the output-path Metal1 series resistance in the committed routing *(held)*

## Important

`loom:important`; taken before unlabelled work.

- **#53**: Post-layout (extracted-parasitic) re-verification: digital STA now, analog PVT after #52 *(held)*
- **#246**: T1 item 3 (DRC clean, analog partition): klt drc on the committed analog GDS with coverage disclosed *(held)*
- **#249**: T1 item 5 (Full corner verification): propose a spec 8.2 driver-jitter decision record so 5.analog's declared gap can close *(held)*
- **#339**: Merge se_receiver_dp and se_receiver_dm into one se_receiver cell: same circuit, byte-identical layout, identical PVT results *(held)*
- **#462**: Finish se_receiver merge: fleet PVT/MC records, superseding LVS/ERC evidence, re-keying (part 2 of #339) *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#527**: Split scripts/test_gen_analog_layout.py: extract the 565-line body-tie and geometry test suite and drop dead _Stubs

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#51**: [Epic #542] 3A — gf180-usb2-phy maturation + Challenge #5 brief

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#519**: docs(chipalooza): re-point proposal citations to the klt 0.9.2 record heads and scope the post-layout verdicts to the streams they measured *(held)*

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#526**: Bump Repo Skills 0.26.1 -> 0.27.3 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#51**: [Epic #542] 3A — gf180-usb2-phy maturation + Challenge #5 brief *(curated)*
- **#53**: Post-layout (extracted-parasitic) re-verification: digital STA now, analog PVT after #52 *(curated)* *(held)*
- **#126**: Resolve DR-0003: transition-resynchronized RX oversampling for independent host clocks *(curated)* *(held)*
- **#339**: Merge se_receiver_dp and se_receiver_dm into one se_receiver cell: same circuit, byte-identical layout, identical PVT results *(curated)* *(held)*
- **#484**: differential_driver fails spec section 6 timing post-layout: cut the output-path Metal1 series resistance in the committed routing *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#126**: Resolve DR-0003: transition-resynchronized RX oversampling for independent host clocks *(architect)* *(held)*
- **#320**: Fold flow/request-usb-utmi-phy-par-sdf.json into request-usb-utmi-phy-par.json: 71-line unguarded duplicate *(hermit)* *(held)*
- **#339**: Merge se_receiver_dp and se_receiver_dm into one se_receiver cell: same circuit, byte-identical layout, identical PVT results *(hermit)* *(held)*
- **#350**: Fold verification/test_usb_utmi_txoe.py into test_usb_utmi_phy.py: its stated reason (routed netlist has no txoe port) ended at #131 *(hermit)* *(held)*
- **#486**: Remove the executable fallback when the repository klt version pin is missing *(hermit)* *(held)*
- **#488**: Keep routing-method counts for single-method analog layouts *(hermit)* *(held)*
- **#504**: Remove obsolete DELIVERABLE_BLOCKS allow-list and non-scripted path from gen_analog_layout.py *(hermit)* *(held)*
- **#528**: Deduplicate stored-evidence manifest validation into sim/harness/evidence_store.py *(hermit)*

## Epics

- **#3**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers) *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 1 |
| Important | 5 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 1 |
| Held, no other bucket | 7 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 1 |
| Curated | 5 |
| Architect / Hermit proposals | 8 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
