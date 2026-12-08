# Roadmap

`gf180-usb2-phy` is a full-speed, device-only USB 2.0 PHY on the open gf180mcu
PDK, ending at the UTMI boundary, built to be finished and verified with the
open flow and to surface klayout-tools (`klt`) gaps along the way.

Status as of 2026-11-15, `main` @ `c973e30`.

The verdict of record stays the machine-graded manifest
(`manifests/gf180-usb2-phy.json`, frozen report
`manifests/t1-signoff-report.json`, explained in `manifests/README.md`) and the
per-row index `sim/spec-coverage.md`. Tracker state is as read on 2026-11-15.

## Where it stands

Spec ratified 2026-08-10 (`spec/usb2-device-phy.md`). Nothing has been taped
out; `measurements/` stays empty until then.

The frozen report, graded by `klt` 0.9.0, reads **18 of 22 T1 item rows `met`,
one `not_applicable`, three `unmet`, tier `null`**. Tracking issue: #3.

Items 1, 2, 4, 8, 9, 10 and 11 are `met` in both partitions (analog layout:
five committed GDS, `layout/analog/provenance.json`, #251, #252; analog LVS:
five matches, #346, cited by #247; power delivery: ERC supply records, #248,
merged as PR #363). Item 6 is `met` for analog and not applicable to digital.
The digital partition is `met` on every other row. The three unmet rows are
all analog:

| T1 item (analog) | Report says | Issue |
|---|---|---|
| 3 DRC clean | `unmet`, `no_evidence` | #246 |
| 5 Full corner verification | `unmet`, `partial_coverage` | #249 |
| 7 Post-layout verification | `unmet`, `no_evidence` | #53 |

What the `met` rows do and do not say, in the repo's own words:

- Every electrical row in `sim/spec-coverage.md` is measured on the
  **schematic** netlist over the 45-corner grid. No analog row has been re-run
  against an extracted netlist.
- The analog LVS match (`verification/records/analog-lvs/`) compared MOS
  `L`/`W` and **no resistor dimension** (`layout/README.md`).
- The analog streams were DRC-clean in their generation runs, but no `klt drc`
  report with its coverage block is cited for them.

## Now

Completed since the 2026-11-13 snapshot: power-delivery ERC for the five
analog streams (#248, merged as PR #363, `11.analog` now renders `met`); the
Challenge #5 proposal rework (#355, PR #358 merged); standalone `klt drc`
records for the five streams (#368, `verification/records/analog-drc/`); and
the parasitic-extraction probe (#369,
`verification/records/analog-extraction/records/20261114-094500-22ceb8575799.md`).

1. **Check drawn resistor dimensions against the netlists (#370).** Closes the
   gap the LVS match declares. Done when a committed check and record list
   every poly resistor in the five blocks with drawn versus netlist `L`/`W`,
   with the DR-0010 pull-up deviation shown explicitly.
2. **Correct statements that still say there is no analog layout (#371).**
   The item 7.analog bullet of `manifests/README.md` and the
   `post-layout-pvt` entry of `verification/README.md`. Done when both
   describe the committed streams and `npm run check:ci` passes.

## Next

- **Cite `3.analog` (#246).** Startable: `klt signoff` at 0.9.0 and 0.9.1
  rejects a list of reports under one item (klayout-tools#5031), but
  klayout-tools 0.9.2 -- on PyPI since 2026-11-14 -- carries the fix
  (klayout-tools#5032, merged `3876fff`, in `v0.9.2`). Move the pin in
  `.github/workflows/ci.yml` and `scripts/setup-env.sh` from 0.9.0 to 0.9.2
  and re-render the frozen report. Whether `3.analog` renders `met` at 0.9.2
  is unmeasured -- the pin move finds out, and is not waited on. Done when
  the re-rendered report is committed and `3.analog`'s verdict is recorded,
  with its coverage block quoted in `manifests/README.md` if it renders
  `met`. The per-stream reports are committed
  (`verification/records/analog-drc/`). #246 itself stays `loom:blocked`;
  its park reason (no release carrying the fix) now looks discharged, and
  re-stating or releasing the park is the Guide/Curator lane, not this doc.
- **Analog post-layout PVT (#53, analog half).** The extraction path is shown
  (probe record `20261114-094500-22ceb8575799`: `klt extract --parasitics`
  produces a netlist ngspice loads — 43 R, 10 ground C, 24 coupling C, 0 L —
  with one non-optional `.SUBCKT` port-order adaptation). Re-run the
  `sim/spec-coverage.md` rows on extracted netlists for all five blocks over
  the 45 corners, record per-row verdicts beside the schematic ones, cite as
  `7.analog`. #53's park stays formally on klayout-tools#1962 until it is
  re-stated, narrowed or released against this record.
- **Hermit simplifications awaiting an operator decision** (#319, #320, #331,
  #339, #344, #350, #360, #364, #380, #385; #359 of this set is closed,
  merged as PR #377). Each is a self-contained removal or fold with its
  evidence in the issue; #339 (one cell for the two identical single-ended
  receivers) changes artifacts the manifest cites.

## Later

- **Close `5.analog` (#249).** The only declared gap is
  `driver-output-timing-jitter`: spec 8.2 has no numeric limit. DR-0009
  (`spec/decisions/0009-driver-output-jitter-limit.md`) is `Proposed`.
  Question first: is the proposed limit, and its quoted USB 2.0 source,
  ratified through the review lane in `ratification/`?
- **RX sampling against independent host clocks (DR-0003; #126 closed by PR
  #546).** DR-0003 is `Proposed` — direction selected, not ratified: the
  operator selected transition-resynchronized oversampling (option A), and PR
  #546 (merged 2026-12-08) landed the decision-record update carrying the
  phase-error budget, the proposed clock-source, interface and budget choices
  and six gates before any RTL. 4x sampling at 48 MHz from an
  integrator-supplied clock is the reference case, not a selected rate.
  Question first: which sampling rate and clock source close gates 1 and 2 —
  the primary-source USB limits and updated phase budget, then the
  operator's clock-source choice? No RTL follows until all six gates close.
- **`VPU_REG` rail.** Row G of `docs/chipalooza/challenge-5-proposal.md` is
  recorded unmet at the 2.97 V supply corner. Question first: does the block regulate the
  pull-up rail itself or does the spec take a narrower supply guarantee? That
  is a spec decision record, not a design tweak.

## Blocked and waiting

| Item | Waiting on |
|---|---|
| #3 tracker | every T1 row `met`; stays parked by design |
| #246 (`3.analog` citation) | klayout-tools 0.9.2 (with klayout-tools#5031) is on PyPI; the pin move is startable, and the park itself awaits a Guide/Curator re-statement |
| #249 (`5.analog`) | ratification of DR-0009 |
| #53 (`7.analog`) | park stays on klayout-tools#1962; the extraction record is what re-states, narrows or releases it |
| #51 (Challenge #5 maturation) | #53 |
| #319, #320, #331, #339, #344, #350, #360, #364, #380, #385 | an operator decision (options in each issue) |
| #98, #99, #100, #195 | parked; see each issue |

Dispatchable today: #370 (points 5) sits on `loom:issue`, unclaimed; #382
(points 2) is now claimed (`loom:building`). Now item 1 is #370; item 2's
issue #371 is curated (`points:2`), awaiting promotion.

## Not planned

- High-speed (480 Mbps), host or OTG operation.
- A serial interface engine above UTMI (endpoints, CRC, enumeration).
- USB-IF compliance certification.
- Relaxing a ratified spec row to make a result pass.
