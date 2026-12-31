# Work log

Merged PRs and closed issues from the Guide’s 30-day maintenance window.

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)
- [2026-09](work_log/WORK_LOG_2026-09.md)

## Entries

### 2026-12-30

- **PR #617**: Require a staging directory for simulation netlist snapshots
- **PR #616**: Use one discovered RTL request list for npm test and the signoff inventory
- **PR #615**: Use evidence_store directly in the manifest checker
- **PR #614**: Share backend settings and request writing across PVT transports
- **PR #613**: Read each verification record once per lint run
- **Issue #595** (closed): Require a staging directory for simulation netlist snapshots
- **Issue #599** (closed): Use one RTL request list for npm test and the signoff inventory
- **Issue #593** (closed): Use evidence_store directly instead of re-exporting the manifest schema from the offline checker
- **Issue #603** (closed): Share fleet settings and request writing between PVT transports
- **Issue #611** (closed): Read each verification record once per lint run
- **PR #610**: Bound RX SYNC acquisition and recovery for DR-0003 gate 1
- **Issue #609** (closed): Bound RX SYNC acquisition and sampler timing for DR-0003 gate 1

### 2026-12-29

- **PR #608**: sim: record and cite the exact-bound driver-jitter run; 5.analog met (#249)
- **PR #606**: sim: measure DR-0009 driver jitter and check for extra crossovers
- **PR #592**: spec: ratify DR-0009 on merge and put its driver-jitter limit into §8.2 (#249)
- **Issue #249** (closed): T1 item 5 (Full corner verification): grade driver jitter against ratified §8.2 limits
- **Issue #375** (closed): Prove and ratify manifest-backed verification evidence: mint the first record, klt artifact verify it, amend DR-0008

### 2026-12-28

- **PR #602**: sim(diff-receiver-mc): split the injected control offset across both input legs (#600)
- **PR #601**: sim(diff-receiver-mc): record the N=100 extracted four-variant campaign (#579)
- **PR #594**: sim(diff-receiver-mc): summarize partial extracted fleet runs (#579)
- **Issue #600** (closed): diff-receiver-mc: the +0.25 V degraded control pushes vth_cm250_mv past the sweep edge at fs/2.970V/125C (97 errored draws), so the schema-2 complete gate cannot pass
- **Issue #579** (closed): Repeat the differential receiver mismatch Monte Carlo on the extracted netlist

### 2026-12-26

- **PR #597**: Record the broker-verified first manifest-backed PVT record in DR-0008 (#375)
- **PR #591**: Regenerate the digital physical chain from the #582 RTL (#586, #320, #350)
- **Issue #320** (closed): Fold flow/request-usb-utmi-phy-par-sdf.json into request-usb-utmi-phy-par.json: 71-line unguarded duplicate
- **Issue #350** (closed): Fold verification/test_usb_utmi_txoe.py into test_usb_utmi_phy.py: its stated reason (routed netlist has no txoe port) ended at #131
- **Issue #586** (closed): Regenerate the digital physical chain: layout and gate-level evidence predate the #582 SYNC detector change

### 2026-12-25

- **PR #587**: rtl: receive a packet that starts at gap 0 after a K-ending packet (#582)
- **PR #589**: fix(layout): route every analog net with the scripted pass
- **Issue #582** (closed): RX misses a packet that starts with no idle bit after an EOP following a K-ending packet
- **Issue #539** (closed): Analog layout replay gate fails at klt 0.10.0: the plan stage routes differently
- **PR #584**: sim(diff-receiver-mc): let the MC build take an extracted-netlist DUT
- **PR #583**: test(verification): trace RX during the device's own TX and at the turnaround
- **Issue #580** (closed): Trace what the receiver reports while the device transmits, and at the turnaround
- **PR #574**: feat(scripts): check DR-0003's gate 1 phase-error budget against a skew record
- **Issue #572** (closed): Work out the receive phase-error budget that DR-0003 gate 1 asks for, as a checked script

### 2026-12-24

- **PR #577**: sim: receiver-skew: 45-corner record 20261224-132401-f4194dc, and a summary that names what it leaves out (#573)
- **Issue #573** (closed): Measure single-ended and differential receiver skew over USB edge rates and crossover voltages
- **PR #575**: sim: receiver-skew bench for DR-0003 gate 1: RX SE/differential skew over USB edge rates and crossover voltages (#573)

### 2026-12-23

- **PR #567**: Bump Repo Skills 0.29.20 -> 0.29.29

### 2026-12-22

- **PR #569**: fix(layout): preserve routing counts for single-method analog blocks
- **PR #565**: fix(sim): refuse --klt-pdk-root on the klt request transport
- **Issue #488** (closed): Keep routing-method counts for single-method analog layouts
- **Issue #563** (closed): sim harness: --klt-pdk-root is silently ignored on the klt request transport

### 2026-12-21

- **PR #561**: refactor(sim): run all PVT grids through klt sim
- **PR #560**: docs: refresh the roadmap to 2026-12-21
- **PR #559**: fix: route, deliver and check every selected analog layout plan
- **Issue #195** (closed): Remove in-process ngspice grid runner from sim harness: duplicates klt sim
- **Issue #504** (closed): Remove obsolete DELIVERABLE_BLOCKS allow-list and non-scripted path from gen_analog_layout.py
- **Issue #100** (closed): Auditor guard decision: keep linked-worktree raw stash redirect
- **Issue #99** (closed): Auditor guard decision: keep unresolved worktree write variables fail-closed

### 2026-12-19

- **Issue #503** (closed): loom-daemon: quarantine reconciliation lifts dependency and human parks (loom:blocked -> loom:issue) on issues with old auto-quarantine history

### 2026-12-16

- **PR #556**: Bump Repo Skills 0.27.3 -> 0.29.20

### 2026-12-11

- **PR #554**: fix(signoff): require klayout-tools release pins in the item 9 audit
- **Issue #553** (closed): Remove legacy Git-revision pins from the T1 item 9 inventory audit

### 2026-12-10

- **PR #552**: fix: require a readable repository pin for klt verification
- **Issue #486** (closed): Remove the executable fallback when the repository klt version pin is missing

### 2026-12-08

- **PR #550**: docs: describe DR-0003 as direction-selected in its downstream references
- **PR #546**: docs(spec): record DR-0003 oversampling direction, phase budget and gates
- **Issue #547** (closed): Downstream references still describe DR-0003 as awaiting an operator ruling
- **Issue #126** (closed): Resolve DR-0003: transition-resynchronized RX oversampling for independent host clocks

### 2026-12-07

- **PR #519**: docs(chipalooza): re-point proposal citations to the klt 0.9.2 record heads and scope the post-layout verdicts to the streams they measured
- **PR #545**: fix(sim): dispatch stored-evidence manifests by entry name root in the sim/ evidence lint
- **Issue #51** (closed): [Epic #542] 3A — gf180-usb2-phy maturation + Challenge #5 brief
- **Issue #543** (closed): sim/check_records.py flags a stored-evidence manifest for a verification record as an orphan
- **Issue #484** (closed): differential_driver fails spec section 6 timing post-layout: cut the output-path Metal1 series resistance in the committed routing
- **PR #542**: fix(layout): reroute the driver output path for section 6

### 2026-12-06

- **PR #535**: docs: bind the analog post-layout records to the committed streams
- **Issue #53** (closed): Post-layout (extracted-parasitic) re-verification: digital STA now, analog PVT after #52

### 2026-12-02

- **PR #526**: Bump Repo Skills 0.26.1 -> 0.27.3
- **PR #531**: refactor: share one manifest-schema validator between the evidence writer and CI check
- **PR #530**: refactor: move geometry tests into test_gen_analog_geometry.py
- **Issue #528** (closed): Deduplicate stored-evidence manifest validation into sim/harness/evidence_store.py
- **Issue #527** (closed): Split scripts/test_gen_analog_layout.py: extract the 565-line body-tie and geometry test suite and drop dead _Stubs
- **PR #524**: refactor: share one gate_klt_version wrapper; re-mint LVS/ERC records
- **Issue #518** (closed): Deduplicate the three per-script gate_klt_version wrappers (analog_erc / analog_lvs / digital_lvs) into klt_resolve.py

### 2026-12-01

- **PR #521**: docs: re-point analog citations to klt 0.9.2 heads; scope extracted verdicts
- **Issue #520** (closed): docs: re-point layout/README.md and sim/spec-coverage.md analog citations to the klt 0.9.2 record heads and scope the extracted-netlist claims to the 0.9.0-era streams

### 2026-11-29

- **PR #516**: refactor: move klt backend tests into sim/tests/test_klt_backend.py
- **Issue #515** (closed): Split sim/tests/test_harness.py: extract the 994-line klt_backend test suite and drop dead locals
- **PR #511**: chore: drop retired one-time deletion bypass from the append-only check
- **Issue #510** (closed): Remove spent ONE_TIME_CARVE_OUTS deletion bypass in sim/harness/evidence_lint.py
- **PR #506**: chore: resync installed Loom surfaces

### 2026-11-28

- **PR #509**: chore: drop dead worktree:return script and duplicate lint step
- **Issue #508** (closed): Remove dead worktree:return script and duplicate test_check_signoff_report.py lint step from package.json

### 2026-11-23

- **PR #499**: re-point 4/11.analog citations at the analog-LVS chain head 20261123-033612-661ffac1
- **PR #496**: fix: mint analog_lvs.py's default scratch dir per run
- **PR #494**: fix: move analog_lvs.py scratch default out of the repo, re-mint LVS envelopes
- **PR #490**: chore: pin klayout-tools 0.9.2 and re-measure analog evidence at the new pin
- **Issue #497** (closed): docs: manifests still cite 20261123-022949-eaa62070 as the live analog-LVS record after #496 supersedes it
- **Issue #495** (closed): analog_lvs.py: the new out-of-repo scratch default is a fixed shared path, so concurrent runs on one host share a work dir
- **Issue #493** (closed): analog_lvs.py's default --out-dir inside the repo makes the signoff render environment-dependent
- **Issue #483** (closed): Move the klayout-tools pin 0.9.0 -> 0.9.2 and re-render the signoff report (pin precondition of #246, T1 item 3.analog)

### 2026-11-21

- **PR #491**: Record the differential_receiver pin-order refusal and 45-corner run with reordered pins at klt 0.9.0
- **Issue #485** (closed): T1 item 7.analog: probe klt pex on differential_receiver and record whether it yields a citable report

### 2026-11-19

- **PR #479**: signoff: sync-check the klayout engine pin across setup-env, CI and docs
- **Issue #477** (closed): signoff pin audit does not sync-check the new klayout engine pin
- **PR #475**: fix(env): pin the klayout engine wheel (0.30.12) for the analog flow
- **Issue #472** (closed): gen_analog_layout --check does not reproduce committed gds_sha256 pins
- **Issue #372** (closed): Split scripts/gen_analog_layout.py: extract the scripted-routing layer
- **PR #473**: refactor(analog): extract scripted-routing layer into gen_analog_routing.py, drop dead BULK_TERMINAL
- **Issue #474** (closed): Repair the mid-sentence docstring split left by the gen_analog_routing extraction
- **PR #468**: refactor(sim): remove the klt uri-scheme preflight probe
- **Issue #319** (closed): Remove klt uri-scheme preflight probe from sim/harness/evidence_store.py: release pin makes it always pass

### 2026-11-18

- **PR #466**: evidence: move driver-jitter 20260817 raw logs to artifact store (DR-0008 A1)
- **PR #465**: layout: check array repetitions in origin on-grid assertion; add rotated/mirrored/array tests
- **PR #460**: docs: renumber analog-statistical-rows record to DR-0011 and drop the DR-0007 exemption
- **Issue #458** (closed): Origin on-grid check: no coverage for mirrored/rotated or array instances
- **Issue #381** (closed): Operator ruling: resolve the duplicate DR-0007 allocation in spec/decisions/ (renumber the analog record to DR-0011, or keep the documented exemption)
- **Issue #364** (closed): Migrate the 84.7 MB pre-#347 driver-jitter corner logs out of git: 95% blank table rows, 45% of the repo
- **PR #459**: verification: retire filtered slow-corner SDF, cite as-exported SDF for item 7.digital
- **PR #454**: refactor: replace analog-layout origin snap with a fail-on-off-grid check
- **Issue #344** (closed): Remove origin-snap workaround from scripts/gen_analog_layout.py: pinned klt 0.9.0 places group origins on-grid (0 instances snapped in every 0.9.0 run)
- **Issue #331** (closed): Remove filtered-SDF workaround request from verification/: pinned klt 0.9.0 annotates the exported SDF (111/111)
- **PR #456**: test: pin full key set of the analog-LVS request
- **PR #455**: fix: bind-mount out-of-tree PDK symlink target in openroad-docker.sh
- **Issue #453** (closed): Prove the analog-LVS anti-relaxation guard goes red on a relaxing option
- **Issue #385** (closed): Wire scripts/test_analog_lvs.py into npm run lint: the only self-test in the repo CI never runs
- **Issue #360** (closed): Repair the ciel-symlink mount block in scripts/openroad-docker.sh: mount REAL_TARGET and fix the comment
- **PR #450**: refactor: share the analog harness helpers in scripts/analog_common.py
- **Issue #380** (closed): Deduplicate the byte-identical sh/sha256/discover_blocks helpers shared by scripts/analog_erc.py and scripts/analog_lvs.py
- **Issue #392** (closed): Frozen digital-lvs record no longer reproduces on main under repo-pin klt 0.9.0 (power_connectivity VNW/VPW well-pin derivation)

### 2026-11-17

- **PR #445**: fix: partition signoff-report divergences by build stamp vs graded content
- **Issue #419** (closed): check_signoff_report.py's 5-diff cap hides graded-content divergences behind klt build-stamp drift
- **PR #443**: fix(signoff): bind item 8's envelope to the report by path and live hash
- **Issue #420** (closed): T1 item 8's envelope pins a content hash that matches no revision of docs/characterization-report.md, and nothing checks it
- **PR #440**: fix: version-gate lvs/extract reports and the npm klt path
- **Issue #438** (closed): Close the rest of the klt-pin class: version-gate analog_lvs/digital_lvs reports and the bare-klt npm scripts
- **PR #433**: fix(harness): resolve klt from the interpreter and gate report versions against the pin
- **Issue #431** (closed): Harden harnesses that resolve klt from $PATH: pin the interpreter's klt and gate the report's embedded version
- **PR #436**: fix: correct rise-crossover failing-corner count in spec-coverage provenance summary
- **Issue #434** (closed): sim/spec-coverage.md: rise-crossover failing-corner count is 16 in the provenance summary, 15 in the row and the record
- **PR #432**: feat(analog): extracted-netlist 45-corner PVT re-verification of all five analog blocks
- **PR #430**: fix(layout): measure bbox_um from the stream gds_path names
- **Issue #427** (closed): analog-layout-report.json bbox_um does not describe the committed stream it is paired with (y-extent only; x matches)

### 2026-11-16

- **PR #418**: docs: re-point superseded analog-erc/analog-lvs record citations to the live head records
- **Issue #415** (closed): docs: six passages still cite the superseded analog-erc record 20261114-003000-db05b5e as current (item 11.analog + four files)
- **PR #426**: docs: correct differential_driver stream extent and ERC wording
- **Issue #422** (closed): docs: layout/README.md states an unsupported differential_driver bbox height (83.88 vs 103.205 measured); one residual "no ERC" clause in challenge-5-proposal.md
- **PR #424**: fix: drop dead __main__ block left by unittest conversion and rebind evidence
- **Issue #407** (closed): verification/test_check_records.py carries a dead `if __name__ == "__main__": sys.exit(main())` block after the unittest conversion
- **PR #421**: docs: re-point analog-layout citations to the 8dff986 head and retire the stale no-ERC clauses
- **Issue #417** (closed): docs: analog-layout prose cites the superseded 162700 record; adjacent prose still says "no ERC result"
- **PR #416**: docs: settle the stored-evidence signoff deferral with the measured klt signoff determination
- **PR #414**: docs: re-point analog LVS/extraction prose and item 4.analog citation to the superseding records
- **PR #413**: check: assert GDS marker-cell count equals measured resistor count
- **Issue #412** (closed): Establish at runtime whether klt signoff can re-hash a manifest-backed (artifact:) citation, and file the gap upstream
- **Issue #411** (closed): docs: five more files still cite the pre-#361 analog-lvs record as current state (layout/README, README, characterization-report, spec-coverage, challenge-5 proposal)
- **PR #410**: fix: measure the analog body strap's inputs instead of asserting them
- **PR #409**: docs: state the live 7.analog gap; date the klt-only analog-layout claims
- **Issue #408** (closed): docs: analog-lvs / analog-extraction entries and item 4.analog citation still describe the pre-#361 records
- **Issue #406** (closed): Analog body strap: the collision model is a per-block snapshot and the pad size is a hand-measured constant
- **Issue #402** (closed): check_analog_resistor_dims: assert GDS marker-cell count equals the measured device count, so a resistor outside the plan/netlist join cannot go unmeasured
- **PR #400**: fix: replace unusable layout/digital evidence recipe, parameterise stored-evidence citation
- **PR #398**: test: convert hand-rolled case-table self-test runners to unittest
- **Issue #395** (closed): sim/README.md's manual klt artifact put recipe is unusable for the one tree it now addresses
- **Issue #382** (closed): Make a zero-test scripts/test_*.py module loud: unittest discover hides a hand-rolled runner it collects nothing from
- **Issue #371** (closed): docs: manifests/README.md and verification/README.md still say no analog layout exists

### 2026-11-15

- **PR #404**: feat(analog): strap every drawn body-tie pad to its body net; ERC partition to pad granularity
- **PR #403**: fix(lvs): resolve the digital abstraction from in-cell labels only, restore the full-pass LVS verdict
- **PR #367**: docs: roadmap as of 2026-11-13
- **Issue #361** (closed): Analog body-tie pads: only one pad per device group is wired to the rail; the rest are tied through the substrate alone
- **PR #399**: check: compare drawn analog resistor L/W against the netlists outside LVS
- **Issue #370** (closed): Check drawn poly-resistor dimensions in the five analog streams against design/netlist, since LVS compares none
- **PR #383**: refactor: drop unused klt_version() probe and two unused imports in sim/harness
- **Issue #373** (closed): Remove three dead symbols in sim/harness: klt_version() and two unused imports
- **Issue #397** (closed): digital_lvs.py picks the abstract-cell LEF by filesystem walk order, not by the declared PDK variant
- **PR #393**: refactor: drop the unused instance-parsing half of digital_lvs parse_verilog
- **Issue #389** (closed): Remove the unused instance-parsing half of digital_lvs.py's parse_verilog()
- **PR #377**: ci: drop two workflow steps that repeat commands check:ci already ran
- **Issue #359** (closed): Remove two CI steps that re-run commands npm run check:ci already ran: neither can ever fail
- **PR #394**: refactor: one record per T1 item in signoff/inventories.py
- **Issue #384** (closed): Collapse the five parallel T1-item tables in signoff/inventories.py into one record per item: a missing ITEM_ENVELOPES entry is written but never verified
- **PR #391**: evidence: standalone klt drc records for the five analog streams, coverage quoted verbatim
- **Issue #368** (closed): Record standalone klt drc reports for the five committed analog streams, with the coverage block quoted
- **PR #388**: feat: store verification-record artifacts by manifest instead of in git
- **Issue #366** (closed): Stop committing verification/records artifact bytes: 629 blobs, 40% of the repo, DR-0008's own named follow-up
- **PR #387**: feat: check spec §12.1's decision-record index against spec/decisions/
- **Issue #378** (closed): Remove the hand-maintained DR index in spec §12.1: drifted to 3 of 11 and let DR-0007 be allocated twice

### 2026-11-14

- **PR #390**: evidence: probe klt --parasitics extraction of differential_receiver.gds for an ngspice re-run
- **Issue #369** (closed): Probe parasitic extraction of differential_receiver.gds for an ngspice re-run and record what the pinned klt can do
- **PR #379**: refactor: move the shared Monte Carlo request code into sim/harness/mc_requests.py
- **Issue #376** (closed): Remove the importlib path-load between the two Monte Carlo builders: move the shared request code into sim/harness/
- **PR #374**: build: discover scripts/ unittest modules in lint instead of listing them
- **Issue #365** (closed): Collapse four hand-enumerated scripts/ test steps in npm run lint into one unittest discover (scripts/test_analog_lvs.py has been silently never-run)
- **PR #363**: feat(analog): add per-stream klt erc supply specs and cite 11.analog
- **Issue #248** (closed): T1 item 11 (Power delivery, analog partition): analog klt erc supply spec plus LVS supply pairing
- **PR #358**: docs: state the five analog LVS matches and the committed driver layout
- **Issue #355** (closed): docs: challenge-5 proposal still says no analog block has an LVS match or a committed driver layout
- **PR #356**: chore(sim): print driver-jitter dev/cons element-wise instead of tabulating them
- **Issue #347** (closed): Stop tabulating 8-element vectors against the time scale in sim/driver-jitter/testbench/tb.json: 98% of each corner log is blank rows (~89 MB per run)

### 2026-11-13

- **PR #354**: feat(signoff): cite the five analog LVS matches as T1 item 4.analog
- **Issue #247** (closed): T1 item 4 (LVS clean, analog partition): klt lvs of each analog block against its schematic netlist
- **PR #351**: fix(layout): tie every device body and label the schematic's ports
- **Issue #346** (closed): Analog LVS: all five committed streams mismatch — untied n-wells, untied substrate, and a wrong labelled port set
- **PR #348**: feat(verification): add analog LVS harness and record the five-block mismatch
- **Issue #345** (closed): Analog LVS harness and first record: scripts/analog_lvs.py over the five committed streams (all five mismatch today)
- **PR #340**: refactor(sim): build Monte Carlo measurements with the harness's own mapper
- **Issue #333** (closed): Reuse harness klt_measure limits logic in sim/diff-receiver-mc/build_requests.py: second copy already drifted once
- **PR #342**: docs(verification): replace per-test case lists in README Contents with file/DUT/caveat entries
- **Issue #334** (closed): Trim per-test prose in verification/README.md Contents: restates testbench docstrings, omits 9 of 23 usb_utmi_phy tests
- **PR #341**: chore(sim): drop the hand-written klt sim decks from both driver benches
- **Issue #337** (closed): Remove hand-written klt sim decks from the two driver benches: superseded by the harness decks transport, no live consumer
- **PR #338**: fix(layout): run each analog layout plan in its own process
- **Issue #335** (closed): bug(layout): dplus_pullup.gds does not reproduce from its recorded regeneration command (geometrically identical, byte order differs)
- **PR #336**: feat(layout): route and commit differential_driver GDS, cite T1 item 2.analog
- **Issue #252** (closed): T1 item 2 (analog) B: route differential_driver GDS and attest 2.analog
- **Issue #245** (closed): T1 item 2 (Layout, analog partition): route the five analog front-end blocks and commit their GDS
- **PR #330**: docs(env): move the klt pin-move history to docs/klt-pin-history.md
- **Issue #327** (closed): Split docs/environment-setup.md: move 220 lines of klt pin-move history into a sibling history file
- **PR #329**: docs(verification): replace per-request command list with one example
- **Issue #328** (closed): Remove hand-copied request list from verification/README.md: drifted from package.json test script (10 of 12)
- **PR #325**: docs(layout): move the dated klt-only analog narrative to analog/HISTORY.md
- **Issue #323** (closed): Split layout/README.md: move 615 lines of dated analog-routing history into a sibling history file
- **PR #326**: refactor(sim): share one deck assembler between both receiver MC builders
- **Issue #322** (closed): Remove copied build_deck() and dead DEGRADED_OFFSET_V from sim/se-receiver-mc/build_requests.py
- **PR #316**: refactor(sim): drop unused write_record, test append-only on the live writer
- **Issue #312** (closed): Remove dead write_record() from sim/harness/report.py: superseded by evidence_store.store_files
- **PR #324**: docs(layout): date the klt pin in the two pin-relative README sentences
- **Issue #321** (closed): docs(layout): README line 125 says the repo pins klt 0.8.0; the pin is 0.9.0
- **PR #318**: docs(layout): state the committed analog streams in the current-state paragraph
- **Issue #315** (closed): layout/README.md "Current state in one paragraph" contradicts the committed analog layout
- **PR #317**: chore(lint): discover sim/tests self-tests instead of listing them by name
- **Issue #313** (closed): Replace hand-listed sim/tests entries in npm run lint with unittest discovery
- **PR #314**: docs(chipalooza): correct analog layout status in the Challenge #5 proposal
- **PR #311**: fix(layout): regenerate driver layout plan against current netlist
- **Issue #166** (closed): Re-check driver layout plan and regenerate netlist after #96 re-size
- **Issue #167** (closed): driver layout plan cannot ingest m=4 netlist: decide how output-stage multiplicity reaches layout

### 2026-11-12

- **PR #308**: Bump Repo Skills 0.25.10 -> 0.26.1

### 2026-11-07

- **PR #306**: ci: check analog provenance sidecar hashes offline
- **Issue #305** (closed): CI: check layout/analog/provenance.json hashes against committed GDS, netlists and plans
- **PR #301**: Bump Repo Skills 0.25.1 -> 0.25.10

### 2026-11-06

- **PR #297**: feat(sim): shared-pad-bus experiment for host/device ownership on shared DP/DM
- **Issue #119** (closed): Verify shared-pad analog bus ownership and receiver transients
- **PR #298**: docs: require claim replay before freezing evidence records
- **Issue #101** (closed): Auditor proposal: pre-verify factual claims in append-only evidence records
- **PR #296**: feat(signoff): cite functional-verification suites for T1 item 5.digital
- **Issue #295** (closed): T1 item 5.digital: cite the RTL klt functional-verification suite beside the STA envelope
- **PR #293**: feat(layout): draw dplus_pullup resistors from netlist lengths via klt 0.9.0
- **Issue #263** (closed): Revisit dplus_pullup resistor lengths when klt res_array snaps to grid (klayout-tools#4666)

### 2026-11-05

- **PR #291**: feat(sim): single-ended receiver MC campaign graded on the fleet, cited in 6.analog
- **Issue #212** (closed): T1 item 6: single-ended receiver Monte Carlo request (klt_measure hooks + MC builder)
- **PR #289**: feat(manifests): cite 6.digital not-applicable outcome under klt 0.8.0
- **Issue #189** (closed): T1 item 6: the analog partition needs Monte Carlo evidence; record "not applicable" only for the digital partition
- **PR #288**: feat(sim): regrade differential-receiver MC with known-bad controls, cite 6.analog
- **PR #286**: docs(sim): record complete N=100 diff-receiver MC campaign, graded unmet

### 2026-11-04

- **PR #282**: ci: run port_lint self-test in the lint script
- **Issue #279** (closed): Wire orphaned sim/tests/test_port_lint.py into npm run lint
- **PR #281**: design: lengthen TXOE NMOS-path slew resistor to fix fs rise/fall matching
- **Issue #277** (closed): Analog: driver rise/fall matching fails 1.1 limit at fs/-40C/2.97V with TXOE cell
- **PR #278**: sim: mint 45-corner TXOE leakage, signal-quality and jitter records
- **Issue #114** (closed): Analog: add TXOE high-Z enable to differential_driver (pin contract, #109)

### 2026-11-02

- **PR #274**: docs(sim): record incomplete 2026-11-02 differential-receiver MC fleet attempt

### 2026-11-01

- **PR #269**: Bump Repo Skills 0.24.7 -> 0.25.1

