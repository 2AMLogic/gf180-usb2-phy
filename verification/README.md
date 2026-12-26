# verification/ — evidence record format

**This file is the authoritative convention.** The scripts under
`verification/` (`check_records.py`) implement it; if a script and this
document ever disagree, this document wins and the script is the thing that
gets fixed. This convention is ported, near-verbatim, from
[`sky130-modexp`](https://github.com/2AMLogic/sky130-modexp)'s
`verification/README.md` (the digital half of issue #2's harness bootstrap,
per `CLAUDE.md`) — same record schema, re-targeted from sky130 to gf180mcu.
It in turn adapts the record convention used by the analog canaries
(`2AMLogic/gf180-bandgap`'s `sim/README.md`) for a digital RTL flow: no
ngspice, no PVT corner sweep; the klt `provenance` block (klt version,
resolved PDK, deck/input content hashes) takes the place of a swept-corner
matrix.

This directory holds the cocotb testbench(es) and their results. Results
are **append-only evidence**: once a record is written, it is never edited
or deleted. A re-run — even one that corrects a mistake — mints a new
record with a new ID; a correction references the prior record it
supersedes rather than overwriting it.

This convention exists because `CLAUDE.md` commits this repo to rules that
need a concrete schema to be checkable rather than aspirational:

- **Verification is the product.** No claim without a testbench.
- **`verification/` is append-only evidence.** Re-runs get new records;
  records are never edited or deleted.

## Scope of this harness (read before adding a "real" testbench here)

The bootstrap smoke vehicle (`rtl/harness_counter.v`, a counter with zero
USB semantics) was retired by DR-0007; its evidence records remain as
frozen history. Everything here verifies real PHY digital logic: the
bit-level codec of `spec/usb2-device-phy.md` §2 (NRZI encode/decode, bit
stuffing/destuffing), SYNC/EOP framing and `LineState[1:0]` decode
(§2/§4), and the top-level UTMI wrapper (§3).

Sampling discipline for these testbenches (recorded here because it was
first written in the retired counter's testbench): drive inputs on a
`FallingEdge`, and read registered outputs on the `FallingEdge` that follows
the `RisingEdge` under test, so the sampled value is the settled one. The
docstrings of `test_usb_sync_detector.py`, `test_usb_eop_detector.py` and
`test_usb_line_state_decode.py` still say "follows `test_harness_counter.py`";
that file is gone, and those three are left unedited on purpose, since the
live `utmi-framing-functional` records pin their content hashes (a
docstring edit would stale six records for no behavioural change). Read the
sentence as pointing at this paragraph.

Do not extend a bit-level codec testbench to grow framing or
serial-interface-engine semantics: write a new testbench against the real
module instead, per `CLAUDE.md`'s scope-discipline rule.

## Contents

Each testbench entry below gives the files, the DUT, the spec section, and
anything a reader needs before running or citing it. **What a testbench
actually checks is in that file's own module docstring and its test names**
— it is not enumerated here, so there is nothing to keep in step with the
suite (issue #334; the same reasoning that removed the hand-copied request
list in issue #328).

### Bit-level codec (`spec/usb2-device-phy.md` §2)

- `usb_bit_model.py` — the golden Python reference models (NRZI
  encode/decode, bit stuff/destuff) the four codec testbenches below check
  the RTL against, bit for bit. Written straight from the prose rules in
  spec §2 and deliberately sharing no structure with the RTL (no clocks, no
  valid strobes, no pipeline latency): a model shaped like the
  implementation cannot catch the implementation's mistakes. Pure stdlib,
  no cocotb import, so it is readable and importable outside a simulator.
- `cocotb_helpers.py` — the byte-identical `CLK_PERIOD_PS` (83334 ps, 12 MHz
  per spec §3) and `start_clock(dut)` coroutine that every testbench in this
  directory needs, extracted once here rather than redefined in each file
  (issue #44); imported as
  `from cocotb_helpers import start_clock as _start_clock`. The
  `clock_name` parameter exists for the two vendored modules whose clock
  ports are named `clk_144` (the master's domain vocabulary — same 12 MHz
  clock here; see `spec/decisions/0002`). `_reset(dut)` is
  deliberately *not* consolidated alongside it -- see its own docstring.
- `test_usb_nrzi_encoder.py` / `request-usb-nrzi-encoder.json` — cocotb
  testbench for `rtl/common/usb_nrzi_encoder.v` (vendored; the canonical
  `bit_stb`/`bypass`/`sof`/`bit_in` → `level_out` interface), checked bit
  for bit against `usb_bit_model.py`.
- `test_usb_nrzi_decoder.py` / `request-usb-nrzi-decoder.json` — cocotb
  testbench for `rtl/common/usb_nrzi_decoder.v` (vendored; the canonical
  `bit_strobe`/`bit_level`/`bit_is_jk` → `data_strobe`/`data_bit`
  interface, on the `clk_144`/`rst_144_n` port names), checked against
  `usb_bit_model.py`. The `bit_is_jk` gating is the property EOP
  correctness rests on.
- `test_usb_bit_stuffer.py` / `request-usb-bit-stuffer.json` — cocotb
  testbench for `rtl/common/usb_bit_stuffer.v` (vendored; the canonical
  `bit_stb`/`bypass`/`sof`/`bit_in` → combinational `bit_out`/`consume`/
  `stuff_pending_after` interface), checked against `usb_bit_model.py`.
  `stuff_pending_after` is the lookahead the TX framer uses to discharge
  USB 2.0 §7.1.9's trailing-stuff-bit duty.
- `test_usb_bit_destuffer.py` / `request-usb-bit-destuffer.json` — cocotb
  testbench for `rtl/common/usb_bit_destuffer.v` (vendored; the canonical
  `enable`/`data_strobe`/`data_bit` → `bit_valid`/`out_bit`/`stuff_err`
  interface, on the `clk_144`/`rst_144_n` port names), checked against
  `usb_bit_model.py`. `enable` is the canonical SOP..EOP gate, and the
  replacement for this repo's former per-packet `init`.
- `tb_usb_bit_codec_loopback.v` — **testbench scaffolding, not PHY RTL**
  (which is why it lives here and not in `rtl/`): a structural harness
  wiring the whole TX path (stuffer → NRZI encoder) into the whole RX path
  (NRZI decoder → destuffer), so one Icarus elaboration can carry an
  RTL-to-RTL round-trip claim rather than an RTL-against-model one. Since
  issue #84 it is the minimal *canonical caller* of the vendored modules:
  a session is one `tx_valid` burst, it discharges the #7.1.9
  trailing-stuff-bit flush duty itself, and it derives the destuffer's
  `enable` by delaying the session strobe by the TX→RX pipeline depth. It
  is explicitly *not* the top-level digital wrapper — no SYNC, no EOP, no
  line-state decode, no UTMI ports.
- `test_usb_bit_codec_loopback.py` / `request-usb-bit-codec-loopback.json`
  — cocotb testbench for that harness. Where the four per-module
  testbenches above check RTL against a Python model, this one closes the
  loop in RTL: the claim is that the bit stream comes back out unchanged.

### SYNC/EOP framing, line-state decode, and the top-level UTMI wrapper (`spec/usb2-device-phy.md` §2/§3/§4)

- `test_usb_line_state_decode.py` / `request-usb-line-state-decode.json` —
  cocotb testbench for `rtl/usb_line_state_decode.v`: the `LineState[1:0]`
  decode of the two single-ended receiver outputs `rxdp`/`rxdm`, per spec
  §3/§4.
- `test_usb_sync_detector.py` / `request-usb-sync-detector.json` — cocotb
  testbench for `rtl/usb_sync_detector.v`: SYNC-field matching against the
  NRZI-decoded bit stream (`data_valid`/`data_bit`, matching
  `usb_nrzi_decoder`'s output ports), per spec §2. SYNC is the fixed
  pre-stuff byte 8'h80; `usb_sync_detector.v`'s own header derives the
  transmission order.
- `test_usb_eop_detector.py` / `request-usb-eop-detector.json` — cocotb
  testbench for `rtl/usb_eop_detector.v`: the SE0 hold-duration
  disambiguation spec §4 requires — SE0 for 2 bit times is EOP, SE0 for
  ≥ 2.5 µs (30 clocks at the ratified 12.000 MHz interface clock, spec §3)
  is a reset condition — with both boundaries exercised exactly at the
  edge.
- `test_usb_utmi_phy.py` / `request-usb-utmi-phy.json` — cocotb testbench
  for `rtl/usb_utmi_phy.v`, the top-level integration testbench (spec §3):
  TX bytes in → wire-level NRZI/stuffed/SYNC/EOP framed output, and
  wire-level input → `DataIn[7:0]`/`RxValid`/`RxActive` out. The RX-side
  claim uses self-loopback (the Python driver mirrors the DUT's own
  `txdp`/`txdm` onto its own `rxdp`/`rxdm` each clock) rather than a second
  structural harness file, since the module under test is already the real
  top-level wrapper. Wire-level expectations follow the vendored modules'
  stuffing scope: SYNC is framing and is never bit-stuffed, and the
  stuffer's run counter starts fresh at the first post-SYNC bit.
  The UTMI `Reset` contract its TX and RX reset regressions pin is
  `spec/decisions/0005` (the RTL fix the TX regression forced, issue #130)
  and `spec/decisions/0006` (the edge-timed RX contract, issue #132).
  Some tests read the vendored decoder's and destuffer's internal reset
  state through hierarchical names: set `USB_UTMI_PHY_TB_PORTS_ONLY=1` to
  skip those whitebox reads; gate-level netlists skip them automatically.
- `test_usb_utmi_txoe.py` / `request-usb-utmi-txoe.json` — cocotb
  testbench for the `txoe` driver-enable output of the same
  `rtl/usb_utmi_phy.v` (`spec/decisions/0004`, issue #113). It is a
  separate module from `test_usb_utmi_phy.py` on purpose, because that
  file is also replayed against the committed gate-level netlists (see the
  gate-level section below); the shared driver and RX helpers are
  imported, not copied.
- `test_usb_utmi_rx_during_tx.py` / `request-usb-utmi-rx-during-tx.json` —
  cocotb *characterization* (issue #580) of what the receive outputs of the
  same `rtl/usb_utmi_phy.v` do while the device transmits (looped back), at
  the turnaround to a host packet, and across a UTMI `Reset` abort. The
  asserted clock counts describe the present 12 MHz pipeline; a change to
  that behavior is meant to fail here. It also checks that a host packet at
  gap 0 is received whole after a device or host packet (#582). The table is
  in `spec/decisions/0003`.

- `test_usb_rx_clock_tolerance.py` / `request-usb-rx-clock-tolerance.json`
  — cocotb *characterization* (issue #108) of `rtl/usb_utmi_phy.v`'s RX
  against a host whose bit clock is independent of the device clock (spec
  §7's +/-2500 ppm, unsynchronized). An independent host model drives
  `rxdp`/`rxdm` at absolute simulator times, never waiting on DUT edges;
  a separate per-clock monitor scores the result. The docstring fixes the
  ppm, phase and pass conventions every number from this file is quoted
  in; read it before citing one.

  `npm test` asserts only the harness and that the sweep completes. The
  tolerance matrix itself is **recorded, not asserted**: measured
  failures stay failures in the artifact. The default is a reduced grid;
  run the full issue grid (~1 minute) with:

  ```bash
  USB_RXTOL_GRID=full USB_RXTOL_OUT=/path/matrix.json \
    klt functional-verification verification/request-usb-rx-clock-tolerance.json --format json
  ```

  The result and its interpretation live in
  `records/utmi-framing-functional/` (record `20261008-210900-2875d57`);
  the sampled matrix says nothing about points between grid points.

- `tb_usb_rx_sync_candidate.v` / `test_usb_rx_sync_candidate.py` /
  `request-usb-rx-sync-candidate.json` / `rx_sync_candidate_summary.py` —
  a **verification-only structural synchronization experiment** (issue
  #123). Not a production change and not a decision: `rtl/` is untouched.
  Whether the block gets an RX synchronizer, where, and in which form were
  open questions for DR-0003 (#126). That record stays `Proposed` — the
  operator selected direction A, transition-resynchronized oversampling,
  with 4x sampling at 48 MHz from an integrator-supplied clock as the
  reference case, not a selected rate, and all six gates before any RTL
  still open — and now treats the three as proposals, not decisions: one
  two-flop synchronizer per line on the fast clock, in a fast domain inside
  the block, with paired line-state qualification a candidate its gate 3
  must still show. The header of `tb_usb_rx_sync_candidate.v` and the
  docstring of `test_usb_rx_sync_candidate.py` still say "for DR-0003's
  operator ruling"; they are left unedited on purpose, since the live
  `utmi-framing-functional` records pin their content hashes — read those
  sentences as pointing at this paragraph. The wrapper puts a
  *candidate* in front of the unchanged `usb_utmi_phy`: two flops per
  input, on `rxdp` and on `rxdm` as independent chains, every stage
  resetting synchronously to J on `rst_n`=0 or UTMI `Reset`=1. `cand_en`=0
  selects the baseline (the raw ports, no added flops). `inj_dp`/`inj_dm`
  add one extra capture clock on a line. That is deterministic digital
  fault injection for unequal capture, **not** a metastability model.
  The test reuses `test_usb_rx_clock_tolerance.py`'s host model, scheduler
  and scoreboard by import, so the two cannot drift. Its docstring splits
  what is **asserted** (harness validity plus the structural, latency and
  reset controls — an experiment whose controls fail is invalid) from what
  is **recorded and never asserted** (the grids and sweeps, whose failures
  stay failures). Read it before citing a number.

  Default `npm test` runs the reduced grid for both designs (~45 s). To run
  the full grid, invoke the designs sequentially, one process each:

  ```bash
  USB_RXTOL_GRID=full USB_RXSYNC_DESIGNS=baseline  USB_RXSYNC_OUT_DIR=/tmp/a \
    klt functional-verification verification/request-usb-rx-sync-candidate.json --format json
  USB_RXTOL_GRID=full USB_RXSYNC_DESIGNS=candidate USB_RXSYNC_OUT_DIR=/tmp/b \
    klt functional-verification verification/request-usb-rx-sync-candidate.json --format json
  python3 verification/rx_sync_candidate_summary.py \
    --baseline /tmp/a/baseline-grid-matrix.json --candidate /tmp/b/candidate-grid-matrix.json \
    --skew /tmp/a/skew-injection-sweep.json
  ```

  The result and its limitations are in record
  `utmi-framing-functional/20261009-123738-05087d5`. In short, the candidate
  adds exactly 2 clocks of latency and does not change the clock-offset
  result. Two independent chains manufacture SE0/SE1 whenever the two
  lines are captured on different clocks. One clock of inter-line capture
  skew drops every packet. No USB-compliance, tolerance-envelope or
  MTBF claim is made.

### Gate-level / SDF replay of the top-level wrapper (issue #93, T1 item 7.digital)

- `request-usb-utmi-phy-gate-zero-delay.json` — the same
  `test_usb_utmi_phy.py` suite (all tests, dynamically discovered; 111 at the
  #131 regeneration, unchanged assertions) against the routed netlist
  `layout/digital/usb_utmi_phy_routed.v` plus the PDK Verilog cell models,
  **no SDF**. A diagnostic: it is not item-7 evidence (an unannotated run
  grades `not_post_layout`). Passes 111/111 on the netlist regenerated by
  issue #131 (record `post-layout-functional/20261015-011506-32db02a`).
- `request-usb-utmi-txoe-gate-zero-delay.json` — the same replay for
  `test_usb_utmi_txoe.py` (the `txoe` driver-enable output, #113; 5 tests).
  The routed netlist carries `txoe` since #131, so these tests are no longer
  RTL-only. Passes 5/5.
- `request-usb-utmi-phy-gate-sdf-ss.json` — the same suite with
  `options.sdf` set to the slow-corner (`ss_125C_1v62`, Icarus `-T max`) SDF
  exactly as exported,
  `records/post-layout-functional/artifacts/20261015-040000-963c79c/usb_utmi_phy_route_ss_125C_1v62.sdf`.
  **This is the item-7 request**: 111/111 pass under the repo-pinned klt,
  `environment.sdf.annotated: true`, `partial: true` (52 `ifnone` edge-only
  IOPATH entries and 68 TIMINGCHECK sections dropped, plus 14 zero-delay
  INTERCONNECT entries klt reports; see record
  `post-layout-functional/20261118-220000-9c307a3`). The slow-corner SDF is
  made by replaying the OpenSTA script that `klt place-and-route` generates
  for the post-route SPEF session with only `read_liberty` swapped to the ss
  library (`write-sdf-ss_125C_1v62.tcl` in the artifacts); whether the pinned
  klt can export it directly has not been tested.
- Negative control: `USB_UTMI_PHY_TB_CLK_PERIOD_PS=30000 klt
  functional-verification verification/request-usb-utmi-phy-gate-sdf-ss.json`
  fails 48/111 on functional assertions (60 ns passes, 45 ns fails 53); the
  same 30 ns on `request-usb-utmi-phy-gate-zero-delay.json` passes 111/111,
  which attributes the failure to the annotated delays. A control counts only
  if the transcript shows a built, annotated run and the failures are
  assertions; an annotation or elaboration error is not a detection.
- `request-usb-utmi-phy-gate-sdf-tt.json` — the nominal-corner request on
  the nominal SDF of the #131 layout, as exported; passes 111/111 annotated
  (record `post-layout-functional/20261118-220000-9c307a3`). The pre-#131 request
  `request-usb-utmi-phy-gate-sdf.json` (superseded layout
  `20261008-211700-2875d57`) was removed; its records are frozen history.
- Cell models are not vendored. Stage them first (gitignored dir):
  ```
  mkdir -p verification/.pdk-models
  ln -sf "$PDK_ROOT"/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu9t5v0/verilog/{primitives.v,gf180mcu_fd_sc_mcu9t5v0.v} verification/.pdk-models/
  ```
- The testbench no longer reads the RTL-internal `tx_state` (the routed
  netlist re-encodes it); packet completion is detected from the ports
  (EOP tail seen, `TxReady` high). `USB_UTMI_PHY_TB_CLK_PERIOD_PS=<ps>`
  overrides the clock the testbench starts, for the negative-control replay
  above. The one combinational-settle wait in the suite
  (`PU_EN_SETTLE_NS`, 10 ns) is sized for annotated gate delays.

### Evidence-record tooling

- `check_records.py` — the evidence-record linter (see "Enforcement"),
  originally ported unmodified from `sky130-modexp`. It also now houses the
  record-id grammar, `- **Field**: value` block parser, and git
  merge-base/diff plumbing shared with `sim/harness/evidence_lint.py` (see
  issue #16) — that module imports these names directly rather than keeping
  its own copy. This file stays strictly stdlib-only (no local imports) so
  it keeps working when copied standalone, which both `test_check_records.py`
  (below) and `sim/tests/test_evidence_lint.py` do.
- `test_check_records.py` — the linter's own self-test, likewise ported
  unmodified: one executable negative case per violation class named
  below, run against a throwaway fixture repo.
- `records/` — the append-only evidence records this convention produces.

Run the RTL klt-driven functional-verification suites in this directory with:

```bash
npm run test
```

The gate-level and SDF replays are not in it; they are run by hand (see
"Gate-level / SDF replay of the top-level wrapper" above).

`package.json`'s `test` script chains one `klt functional-verification`
invocation per request file, and each of them is runnable on its own:

```bash
klt functional-verification verification/request-usb-nrzi-encoder.json --format json
```

The full list is the `test` script in `package.json` — it is not restated
here, so there is nothing to keep in step with it.

A request needs one invocation each because `klt
functional-verification`'s request schema names a single `hdl_toplevel` —
there is no way to elaborate several independent top-levels in one run.
Adding a new module means adding a request file *and* extending the `test`
script, or CI will not exercise it.

Run the record linter (and its self-test) with:

```bash
python3 verification/check_records.py
python3 verification/test_check_records.py
```

### Why no `cross_check.py` / `cross_check_tb.py` here

`sky130-modexp` additionally ships `cross_check.py` / `cross_check_tb.py` —
a deterministic multi-`WIDTH` driver that bypasses `klt` to elaborate
`modexp.v` at several parameter values, because `klt
functional-verification`'s request schema has no field to override a
Verilog `parameter` (see that repo's own README for the friction-protocol
issue this gap is filed under,
[`2AMLogic/klayout-tools#610`](https://github.com/2AMLogic/klayout-tools/issues/610)).
No testbench here makes a swept-parameter claim, so porting that extra
driver would be machinery nothing needs. If a future testbench in this directory does
need a swept-parameter claim, port `cross_check.py`'s pattern then, against
the design that actually requires it.

## Directory / naming convention

Each distinct claim being verified gets its own experiment directory under
`verification/records/`:

```
verification/records/
  <experiment-slug>/                 # e.g. functional-smoke, synthesis-smoke
    records/
      <record-id>.md                 # append-only summary record
    artifacts/
      <record-id>/                   # frozen inputs/outputs for this run
        ...                          # e.g. the raw klt JSON envelope, the
                                      # cocotb results XML, a mapped
                                      # netlist snapshot
```

- **`<experiment-slug>`** — short, descriptive, kebab-case name for the
  claim being verified. This repo currently has sixteen:
  - `functional-smoke` — the cocotb + Icarus + `klt functional-verification`
    harness runs end-to-end (no PDK dependency). A harness claim, not a PHY
    claim. Originally carried by the bootstrap counter; retired by DR-0007
    and now carried by the real-PHY requests (see the bookkeeping record).
  - `synthesis-smoke` — a design synthesizes cleanly via `klt synthesize`
    against gf180mcu. Originally the bootstrap counter; the live heads now
    cite `usb_utmi_phy` (see DR-0007 for the counter's retirement).
  - `bit-codec-functional` — `spec/usb2-device-phy.md` §11's digital
    signoff line, for the bit-level half of §2 (NRZI encode/decode, bit
    stuffing/destuffing).
  - `utmi-framing-functional` — the rest of §11's digital signoff line:
    SYNC/EOP framing and `LineState[1:0]` decode (§2/§4), and the
    top-level UTMI wrapper (§3) that assembles the bit-level codec with
    this framing logic.
  - `place-and-route` (issue #25) — `rtl/usb_utmi_phy.v` and its submodules
    synthesize and place-and-route to a routed GDS against gf180mcu, via
    `klt synthesize` + `klt place-and-route`. A layout-production claim, not
    a DRC/LVS-clean signoff claim.
  - `digital-drc` (issue #25, closed by issue #51) — `klt drc` against that
    routed GDS. Its first record honestly reported a **non-clean** result
    (153 `Metal1` violations) with a root-cause diagnosis;
    the current record reports **clean, 0 violations** against the
    power-delivery-bearing re-run of the layout. The superseded record is
    kept, per the append-only rule, because it is still the correct account
    of what a PDN-less place-and-route produces.
  - `digital-lvs` (issue #51) — gate-level LVS of the routed GDS against
    `klt place-and-route`'s own as-built (post-CTS) netlist, via
    `scripts/digital_lvs.py` (`klt extract --abstract-cells` + `klt lvs`).
    `status: "match"`, 5 disclosed warnings / 0 errors, **with a negative
    control**: the same harness re-run against a deliberately broken
    reference must report a mismatch (on the signal half), and does. A
    record that only ever reports "match" is not evidence, so the control
    is part of the claim rather than a nicety.
  - `analog-lvs` (issues #345, #346, #361) — transistor-level LVS of the five
    committed analog streams (`layout/analog/*.gds`) against their schematic
    netlists (`design/netlist/<block>.spice`, `form: "subckt-call"`), via
    `scripts/analog_lvs.py`. That harness is **not standalone**: it imports
    `scripts/analog_common.py` (issue #380), so replaying a frozen record
    needs both files present. The first record (#345) measured **five
    mismatches** and named the cause per block — untied PMOS n-wells, an
    untied p-substrate, and a labelled port set that was not the schematic's
    — each read off the compare's own extracted netlist rather than
    inferred, with what could *not* be established marked as such. Record
    #346 (`20261113-163000-35e9b6e5ab87`) repairs all three in the layout
    generator and measures **five matches** — every device, net and pin
    pairs, with no LVS option that would hide a mismatch set, in particular
    no `ignore_mos_bulk` — on the pre-#361 streams; kept as dated history
    per the append-only rule. The current record
    (`20261115-175000-5279711`, issue #361) re-runs the same compare on the
    **regenerated** streams (every drawn body-tie pad strapped to its body
    net in metal) and still reads **five matches**, `error_count: 0`,
    `body_verification.status: "verified"`, the layout pin set equal to the
    reference port set, and nothing relaxed. Caveat: this is a structural
    compare. MOS `L`/`W`
    took part once the devices paired, but every poly-resistor parameter is
    excluded by the engine (`R` is a `subckt-call` placeholder, the rest are
    KLayout-secondary), so no resistor dimension is verified.
  - `analog-drc` (issue #368) — standalone `klt drc` of the same five
    committed analog streams against klt's curated `gf180mcu` deck, at the
    repo pin. All five report `status: "clean"`, `violation_count: 0`, with
    the deck identified by content hash and the envelope's coverage block
    quoted verbatim in the record: the deck skips 68-69 rules per stream and
    every stream carries layers with no rules (`34/10`, plus `110/11` on
    `differential_driver`). Caveat: clean is **not** a density-clean claim —
    the deck has no density rules — and it is not the foundry signoff deck,
    so this is a curated-deck claim, not a signoff claim.
  - `analog-layout` (issue #25) — what klt's netlist-driven layout-plan
    path (`klt.layout_plan.request/1` +
    `klayout_tools.layout_plan_execute`) actually produced for the five
    analog blocks during the klt-only routing attempt — **dated history,
    not current state**: two could not be ingested, three placed DRC-clean
    and routed **zero** nets. A negative result, measured rather than
    assumed, with klt's own per-net failure reasons frozen as artifacts —
    see `layout/analog/HISTORY.md` for the diagnosis and the friction
    issues filed upstream. Current state is the committed streams
    (`layout/analog/provenance.json`, all five routed), measured by the
    later `analog-layout` records (e.g. `20261115-175500-5279711`).
    **Update, issue #538 (2026-12-06, klt pin 0.9.2 -> 0.10.0).** The
    committed streams are unchanged — still the 0.9.2 delivery, whose head
    is `20261206-160504-616951b7` — but the replay gate
    `gen_analog_layout.py --check` fails at the 0.10.0 pin: 0/5 committed
    streams reproduce, and the 0.10.0 regeneration is not deliverable
    (0/5 fully routed, 0/5 DRC-clean; klt 0.10.0's own plan stage routes
    differently from 0.9.2's). The control reproduces all five at klt
    0.9.2. Every gate run **on the committed bytes** was re-measured
    green at 0.10.0 and re-minted: `analog-drc` `20261206-160510-616951b7`,
    `analog-lvs` `20261206-160500-616951b7`, `analog-erc`
    `20261206-160501-616951b7`, `analog-extraction`
    `20261206-160502-616951b7` and `20261206-160503-616951b7`; `analog-pex`
    `20261206-160509-616951b7` remains a closure pointer (7.analog stays
    `unmet`/`no_evidence`).
  - `post-layout-functional` (issue #93) — the gate-level, SDF-annotated
    regression behind T1 item `7.digital`. The early records are **negative
    results** (the then-pinned `klt` rejected the SDF annotation,
    klayout-tools#2885); `20261118-220000-9c307a3` is the current passing
    slow-corner annotated replay (111/111) on the SDF as exported, under the
    repo-pinned klt, with its negative control; the earlier records, including
    the filtered-SDF replay and the refused raw-SDF run, are frozen history. Annotation is partial (see
    that record) and the row is a functional, not a timing, claim.
  - `post-layout-pvt` (issues #51/#53) — the digital half of post-layout
    (extracted-parasitic) timing re-verification: a `klt extract
    --parasitics --def-net-names --def-net-connections` SPEF fed through
    standalone `klt sta` against the committed routed DEF, at three
    corners. The first attempt (`20260825-233200-1c84648`) reached only
    186 of 366 design nets, root-caused to a `klt sta`
    net-name-correlation defect (klayout-tools#1422) rather than to the
    extraction itself. Once this repo's `klt` pin advanced to the fix
    commit (klayout-tools#1423), a second run
    (`20260905-182000-80d4593`, superseding the first) against the
    identical recipe reached 364 of 366 — 100% of design nets that
    physically carry routed metal, the remaining 2 being unrouted
    single-pin nets with no wire to extract — and reported every
    timing/power/skew number unchanged from the first attempt. The analog
    half is still not attempted: #52 closed (PR #57) without ever
    committing a GDS/OASIS for any of the five analog blocks — dated
    history now, because the five streams have since been committed under
    `layout/analog/`, and the `analog-extraction` entry below records a
    parasitic-extraction probe on one of them (`differential_receiver`) at
    a single corner (latest probe `20261115-180500-5279711`, re-run on the
    regenerated stream; it supersedes the #369 record). What no record yet
    covers is the extracted-netlist PVT matrix across the partition: no
    analog `post-layout-pvt` record exists for any block, and #53 owns
    that re-verification.
    **Update, issue #53 (2026-12-06).** That re-verification is recorded —
    under `sim/`, not here, because the analog runs are corner-matrix `sim/`
    records rather than `klt sta` envelopes. Every analog experiment was
    re-run over the full 45-corner matrix against an extracted netlist on
    2026-11-17 (issue #51): `sim/diff-receiver-sensitivity/records/20261117-013614-7cd74e7`,
    `sim/se-receiver-dp-thresholds/records/20261117-004923-45b284d`,
    `sim/se-receiver-dm-thresholds/records/20261117-005048-45b284d`,
    `sim/dplus-pullup-tolerance/records/20261117-005250-45b284d`,
    `sim/driver-signal-quality/records/20261117-005434-45b284d`,
    `sim/driver-jitter/records/20261117-010413-45b284d`,
    `sim/driver-disabled-leakage/records/20261117-005846-45b284d` and
    `sim/shared-pad-bus/records/20261117-010802-45b284d`. The receiver rows,
    the pull-up row and rise/fall matching pass post-layout at the unchanged
    limits; the driver §6 rise, fall and crossover rows failed on the
    committed routing of the time (issue #51's records) and pass on the re-routed driver stream
    (issue #484, records `sim/driver-*/records/20261207-010219-330eed6.md`). The pinned `klt` is shown by the two
    `analog-extraction` records below to produce the as-written extracted
    netlists from the committed streams byte for byte; the DUTs they ran are
    those netlists with each `.SUBCKT` header reordered into testbench pin
    order (the shared-pad test runs the composite of all five reordered
    subcircuits).
  - `digital-erc` (issue #77) — the `klt erc` supply read against the routed
    GDS with the committed `layout/digital/erc-supply-spec.json`: the T1
    item 11 (power delivery, structural) artifact for the digital
    partition. `erc_status: "clean"`, zero `erc.unconnected_net` and zero
    `erc.supply_short` naming `VDD`/`VSS` — each declared supply resolves
    to exactly one electrical island. `erc.missing_tie` is **not
    computed** (`no_ties_declared`, machine-recorded in
    `erc_coverage.inapplicable`): the spec deliberately omits `ties[]`
    because declaring one on a routed standard-cell layout reports a
    false `erc.supply_short` (klayout-tools#2169), so the record names
    the well-tie evidence that stands in for it (the committed
    place-and-route `tapcell_master`/`global_connect`, the DEF
    `SPECIALNETS` grid, and this GDS's own 62 `VNW` + 62 `VPW` drawn
    tap labels). The item-11 LVS `power_connectivity` leg is a tracked
    gap (#79), so item 11 remains partially met at the tracker level.
  - `analog-erc` (issue #248) — the same `klt erc` supply read for the
    **analog** partition: one run per committed stream against its own
    `layout/analog/erc-supply-spec-<block>.json`, via
    `scripts/analog_erc.py` (not standalone either: it imports
    `scripts/analog_common.py`, issue #380, so a replay needs both files
    present). All five report `erc_status: "clean"`, zero
    findings, one labelled island per declared supply, and — unlike the
    digital spec above — **both** ties *checked* rather than omitted: the
    drawn n-well tap (`Comp ∩ Nplus` → the positive rail) and, because
    gf180mcu draws no tub layer for a native-substrate block, an asserted
    substrate region (`well_layer: null` + `well_boxes`, klayout-tools#2255)
    whose boxes the harness re-derives from each stream and gates against the
    committed spec. **With a negative control**: each stream is re-run
    against a deliberately-wrong twin spec that must report
    `erc.missing_tie` on every asserted polygon and `erc.unconnected_net` on
    a supply the layout never labels, and does. What the clean verdict does
    not establish is measured rather than left to prose — only 17 / 6 / 6 /
    6 / 6 of the 84 / 28 / 24 / 28 / 28 drawn body-tie pads reach ground
    through metal, the rest being tied through the substrate, which `klt
    erc` does not model.
  - `analog-extraction` (issue #369) — whether the **pinned** `klt` can turn a
    committed analog stream into a parasitic-annotated netlist that ngspice
    will load in place of the schematic DUT. It can: `klt extract --parasitics
    --pdk gf180mcuD` on `differential_receiver.gds` yields 43 R / 10 ground C /
    25 coupling C / 0 L in the current record (`20261115-180500-5279711`,
    re-run on issue #361's regenerated stream; the coupling count moved from
    the superseded #369 record's 24, as that record itself notes — the strap
    added metal-1), and the block's existing `diff-receiver-sensitivity`
    testbench runs it to `PASS` at one corner via the harness's `--dut` swap
    on the **port-order-reconciled** leg of the record's three-way probe
    (schematic-DUT baseline `PASS`, as-written `FAIL` on the same eight
    confidently-wrong checks #369 froze, reconciled `PASS`) —
    with **no edit to `tb.json`** and no verdict in `sim/spec-coverage.md`
    touched. Two caveats carry forward to #53, which still owns the extracted
    PVT matrix. First, `--pdk` is **required** for a simulatable netlist:
    without it MOS devices are written as bare `M` cards against models the
    PDK's ngspice deck does not define (which is why the `analog-lvs`
    harness's extract, correctly for LVS, is not simulatable). Second, the
    extracted `.SUBCKT` port order is alphabetical while the testbench
    instantiates positionally, and on the pin no flag reconciles them — dropped
    in as written the netlist **loads silently and returns confidently wrong
    numbers** (a ±500 mV threshold that mimics a real spec failure), so the
    record freezes that mis-wired transcript alongside the correct one as the
    evidence. Also worth reading for what the extraction *omits*: no lateral
    coupling, no distributed RC, no substrate spreading, no inductance, and —
    since the experiment's only analysis is a DC sweep — the matching
    thresholds are **not** evidence that parasitics are immaterial.
    **Update, issue #53 (2026-12-06).** This experiment now carries two
    chains and both heads are measurements again. `20261117-011552-45b284d`
    (issue #51) had extended the extraction to the other four blocks at klt
    0.9.0, finding the port-order trap on all four; the klt 0.9.2 pin move
    (issue #483) then replaced every stream and both chains were closed by
    no-run pointers. `20261206-082500-f234c33` (those four blocks,
    superseding `20261120-191509-372cca1d`) and `20261206-082501-f234c33` (`differential_receiver`, superseding `20261120-191510-372cca1d`; both since
    superseded by `20261207-005100-0c9c9ef5` and `20261207-005101-0c9c9ef5`, which re-extract the re-routed
    `differential_driver` of issue #484 and reproduce the other three blocks' committed netlists byte for byte) make
    the extraction on the committed streams at the pin: `klt extract
    --parasitics` reproduces each committed as-written extracted netlist byte
    for byte (the simulated DUTs are the reordered-header twins),
    and `klt diff` plus an independent `klayout.db` comparison (the script
    is frozen beside the records) show the committed streams are
    shape-equivalent to the 0.9.0-era streams that were measured — with
    controls proving both instruments detect a 5 nm instance shift. The
    extracted PVT matrix those caveats were holding out for is recorded (see
    `post-layout-pvt` above). What this experiment does not hold is a
    `klt pex` report; that is the `analog-pex` chain, and T1 item
    `7.analog` stays `unmet`.
  - `analog-resistor-dims` (issue #370) — the drawn resistor dimension check
    that LVS cannot do: `scripts/check_analog_resistor_dims.py` reads every
    resistor's drawn `L`/`W` off the GDS resistor-marker layer (`110/5` poly,
    `110/11` `RM1`), joins it to the netlist `r_length`/`r_width` through the
    plan's `res_array` groups, and compares exactly in whole nanometres
    across all five streams — 19 devices, 14 exact, the only 5 deviations
    being the `dplus_pullup` trim segments drawn at exactly DR-0010's
    sanctioned lengths (per-instance allow-list, each naming the decision
    record; a segment drawn at any other length fails). Fail-loud guards
    cover provenance hash drift, `num`/`dummy`/`m` deviations, missing marker
    geometry and unjoineable instances; negative controls (perturbed and
    dropped allow-list entries) are part of the record. A drawn-geometry
    claim only: no resistance, no LVS verdict change, no simulation.
  One directory per distinct claim, not per run. Future entries (e.g.
  `gate-level-sim`) follow the same pattern once
  those legs of the maturity ladder are taken up.
- **`<record-id>`** — unique and traceable:
  `<YYYYMMDD>-<HHMMSS>-<short-git-sha>` (e.g. `20260810-205021-c819c95`),
  identical grammar to the analog canaries' convention. Re-runs mint a new
  `<record-id>`; nothing under `records/` or `artifacts/` is ever edited in
  place. `<short-git-sha>` is the design's git revision at the time the
  record was minted (necessarily the parent commit, since the commit that
  adds the record cannot cite its own hash).
- **`artifacts/<record-id>/`** is not a "corner" directory in the analog
  sense (a digital run has no PVT sweep) — it holds whatever raw outputs
  substantiate that specific record: the raw `klt` JSON envelope, the
  cocotb `results_icarus.xml` for a functional-verification record, and a
  mapped-netlist snapshot plus the Yosys script for a synthesis record.

## Stored evidence (manifest in place of bytes)

From issue #366, a **new** record's artifact bytes do not have to be committed.
They go to the fleet artifact store through `klt artifact put`, and git keeps a
manifest instead — the same mechanism `sim/` has used since
`spec/decisions/0008-stored-evidence-manifest-forward.md` (DR-0008), applied to
the tree that decision named as its own follow-up.

`verification/records/*/artifacts/*` is why: 646 blobs, 76.53 MiB, **40% of the
repository** (as of `22ceb85`, 2026-11-14), of which 38.49 MiB is six
generations of the same `klt extract` DEF name map. Every digital layout
regeneration mints another `post-layout-pvt` record and adds another ~7 MiB,
so the counts above drift
upward — re-derive them with `git ls-tree -r -l` rather than citing these.

Write the record by hand as always, stage its artifact bytes **outside the
tracked tree**, then:

```bash
python3 scripts/store_verification_evidence.py \
  --experiment post-layout-pvt \
  --record-id 20261015-011505-32db02a \
  --stage-dir sim/.work/.stage/post-layout-pvt/20261015-011505-32db02a \
  --exclude sta-corners.json            # once per signoff-cited artefact
```

Git then holds, for that record:

- `manifests/artifacts/<experiment>-<record-id>.manifest.json` — one entry per
  stored file (`sha256`, `size`, `kind: evidence`, `producer`, the logical
  `artifact:<key>` `uri`, and a `name` that is **exactly** the path the bytes
  would have had under `verification/records/`);
- `records/<record-id>.md`, hand-authored as always, with a "Stored evidence"
  table (name, size, sha256) **appended** by the helper. It appends rather than
  composing the record, because these records are written by hand and `sim/`'s
  writer is not.

Order matters: author the record, store the evidence, then commit the record
and the manifest **together**. The helper appends to a file that is not
committed yet, so the commit is a pure addition and the append-only rule below
is untouched.

**Signoff-cited artefacts stay committed.** `manifests/gf180-usb2-phy.json`
cites 24 artefacts under `verification/records/` (2.34 MiB, 9 experiments,
as of `22ceb85`, 2026-11-14) as in-tree evidence, and
`scripts/check_signoff_report.py` re-renders the report through a real `klt`.
Derive the live set from the block manifest rather than from that count — a new
signoff row adds to it. Whether `klt signoff` can re-hash a manifest-backed
citation is **not yet established** (issue #375), so a cited artefact is named
with `--exclude` and committed as before. The split is **per file, not per
record**: in `post-layout-pvt/artifacts/20261015-011505-32db02a/`,
`sta-corners.json` is cited while its 12 siblings are not.

**Fail closed** (DR-0008 point 3). Storing needs `KLT_ARTIFACT_BROKER` set (no
default; the URL is never written in the repo), a `klt` with `artifact put` at
or after klayout-tools `7e3561f`, and a broker that answers a `stat`. On any
failure the helper exits 1, nothing is written under `manifests/` or
`verification/`, and the staged bytes are left where they are, so nothing is
lost. **There is no flag, env var or fallback that commits the bytes
instead** — that would undo the change.

**Forward-only.** Records already committed keep their bytes in the tree:
nothing is moved, rewritten or deleted (DR-0008 point 2, and the append-only
rule below). This removes a source of *new* committed bytes.

Check and verify:

```bash
python3 scripts/check_artifact_manifests.py check --tree HEAD   # offline, in CI
klt artifact verify manifests/artifacts/<experiment>-<record-id>.manifest.json
```

The first is offline — schema, plus the rule that no stored object's bytes are
*also* committed — and runs in `npm run lint`. The second hash-verifies against
the broker and needs a fleet worker with `$KLT_ARTIFACT_BROKER` set.

## Record format

Each record is a markdown file, `records/<record-id>.md`, with two parts:

1. A machine-readable `<!-- record-meta ... -->` HTML-comment block
   containing JSON (invisible in a rendered preview, trivially parseable
   with the stdlib `json` module — no YAML dependency). Required keys:

   - `record_id` — must equal the filename stem.
   - `experiment` — the experiment-slug this record belongs to.
   - `supersedes` — `null`, or the `record_id` of a prior record in the
     same experiment directory this one corrects/replaces.
   - `git_revision` — the full design git revision this record was
     produced against.
   - `provenance` — the klt provenance block:
     - `klt_version`
     - `pdk.name` / `pdk.version` — the resolved PDK name/version, or
       `"n/a"` when the run has no PDK dependency (e.g. the Icarus-only
       functional-verification run, which never touches a standard-cell
       library).
     - `deck.content_hash` — the liberty/PDK deck's content hash klt
       reports, or `"n/a"` when not applicable.
     - `inputs` — a non-empty list of `{"path": ..., "content_hash": ...}`
       for every source file this record's claim depends on (at minimum,
       the RTL under test). Hashes use klt's own `"sha256:<hex>"` format.

2. Human-readable prose bullets, each a **required field**:

   - **Record ID** — matches the metadata block and the filename.
   - **Claim** — which spec/doc line this record substantiates.
   - **Design provenance** — `rtl` (`rtl/<file>.v` @ `<git-sha>`) today;
     once post-synthesis/post-P&R records exist, `netlist` (post-synthesis)
     or `layout` (post-P&R, extracted) analogous to the analog convention's
     schematic/extracted distinction.
   - **Run configuration** — the exact tool invocation and settings (engine,
     request file, PDK/corner if applicable, seed, ...).
   - **Statistical convention** — sample size / seed for a randomized claim,
     or `N/A` for a single deterministic run (e.g. one synthesis pass).
   - **Result** — the measured outcome(s) and an overall pass/fail against
     the claim.
   - **klt provenance** — human-readable echo of the metadata block's
     `provenance`, including the informational case where klt did not drive
     the run.
   - **Links** — paths to the driver/testbench script(s), the design under
     test, and the raw artifacts under `artifacts/<record-id>/`.
   - **Timestamp / author** — ISO-8601 UTC timestamp and who (human or
     agent) minted the record.
   - **Supersedes** — `none`, or the prior `<record-id>` this corrects.

## Append-only rule

`records/*.md` and `artifacts/**` are never edited or deleted after
creation. A re-run or correction always mints a new record with a new
`<record-id>`; a correction references the record it supersedes via the
**Supersedes** field rather than overwriting it in place. This applies even
to typo fixes — the append-only guarantee is what makes `verification/`
usable as an evidence trail.

## Claim replay before freezing a record

Append-only means a wrong claim in a record can only be corrected by a
superseding record, so mechanically checkable claims are verified *before*
the record is committed, not inferred from the substantive conclusion.

Before committing a record (or documentation that cites one), the producing
role re-runs every mechanically checkable claim in the **Result** / **Claim**
prose from the exact command that supports it, and pastes this table into the
PR body:

| Claim text (quoted from record) | Command run now | Output | Match? |
|---|---|---|---|

Mechanically checkable claims are:

- **Byte or hash identity / inequality** — `sha256sum` or `cmp` on the named
  files.
- **Commit distance / ancestry** — `git rev-list --count A..B`, or the forge
  compare `ahead_by`.
- **Tool-output counts** — violation counts, test counts, net counts, taken
  from the tool's own output.

A claim that cannot be replayed, or does not match, is reworded to what *was*
measured (e.g. "geometry-equivalent per XOR; not byte-identical per `cmp`")
before the record is frozen. A "Match?" of no blocks the commit.

### Worked replay of the defects that motivated this section

These were found by Judge review, each after the record had been written:

- **PR #54** — a DRC record said two decks were byte-identical while
  recording different hashes. Caught by `sha256sum <deck-a> <deck-b>`:
  differing digests contradict the claim. Not replayed here (the decks are
  not retained in this checkout).
- **PR #71** — pin ancestry was claimed as one commit, but the forge compare
  showed 70. Caught by
  `gh api repos/<owner>/<repo>/compare/<old>...<new> --jq .ahead_by` (or
  `git rev-list --count <old>..<new>`), which returns 70. Not replayed here
  (the pins have since moved).
- **PR #74** — records claimed byte-identical GDS via `cmp`, but `cmp`
  differs on all four files (the geometry is equivalent). Caught by
  `cmp <old>.gds <new>.gds`, which exits non-zero. The outcome is as reported
  in PR #74; not re-run here. The correct wording is the reworded form above:
  geometry-equivalent, not byte-identical.

## Provenance staleness (the point of the klt hash block)

A record's `provenance.inputs[].content_hash` pins the exact source content
the claim was measured against. `check_records.py` recomputes those hashes
from the current working tree for every **live** record (a record no other
record's `supersedes` field names) and fails if they no longer match — the
RTL changed since the record was minted, so the record's claim can no
longer be trusted at `HEAD` and a fresh record is required. Superseded
records are exempt from this re-check: they are frozen history describing
what was true at the commit they cite, not a live claim about the current
tree.

## Enforcement

This convention is checked, not merely documented.
`verification/check_records.py` needs nothing but Python 3 and `git`, reads
tracked files only, and fails on:

- a record missing a required field (metadata key or prose bullet), or with
  a placeholder/empty value;
- a filename or metadata `record_id` that is not a well-formed
  `<record-id>`, or the two disagreeing;
- a `supersedes` value naming a record that does not exist in the same
  experiment directory;
- a live record whose `provenance.inputs[].content_hash` no longer matches
  the current working tree (see "Provenance staleness" above);
- **append-only violations**: any file under `verification/records/`
  modified, renamed, or deleted relative to the merge base with
  `origin/main` (`--base-ref` to override, `--require-append-only` to turn
  an unresolvable base ref into a failure instead of a `SKIP`).

`verification/test_check_records.py` holds one executable negative case per
bullet above — plus positive controls that a valid record passes, that
*adding* a record is allowed, and that a superseded record is exempt from
the freshness re-check. Run it directly with
`python3 verification/test_check_records.py`; it builds a throwaway fixture
repo in a temp directory and invokes the real linter as a subprocess, so it
exercises the shipped entry point rather than a stand-in.

If the checker and this document ever disagree, this document wins and the
checker is the thing that gets fixed. The evidence is never the thing that
gets fixed.

## Worked example

The records under `verification/records/` illustrate the format:

- `verification/records/functional-smoke/records/<record-id>.md` — the
  harness smoke claim; `provenance.pdk` is `"n/a"` — an Icarus/cocotb-only
  run has no PDK dependency. The first record (2026-08-10) verified the
  since-retired bootstrap counter; a later bookkeeping record supersedes it
  (DR-0007).
- `verification/records/synthesis-smoke/records/<record-id>.md` — the
  synthesis smoke claim via `klt synthesize` against
  `gf180mcu_fd_sc_mcu9t5v0` / `tt_025C_1v80`. `provenance.pdk` names the
  resolved gf180mcu variant and `deck` carries the liberty content hash klt
  reports. The first record (2026-08-10, 34 cells) covered the retired
  counter and is superseded by bookkeeping (DR-0007).
- `verification/records/bit-codec-functional/records/<record-id>.md` — the
  first record substantiating a real spec claim rather than a harness one:
  35 cocotb tests across five `klt functional-verification` invocations,
  bit-exact against `usb_bit_model.py`, covering the bit-level half of spec
  §2. Two things about it are worth copying:
  - **One record, five runs.** The convention is one experiment directory
    per distinct *claim*, not per invocation. The claim here is a single
    spec line, so the five envelopes are five artifacts under one
    `<record-id>`, and `provenance.inputs` lists the union of every source
    the claim depends on.
  - **The claim states what it does *not* cover.** Spec §2 also has
    SYNC/EOP and `LineState[1:0]` clauses; that logic does not exist yet,
    so the record says so explicitly rather than letting "verified against
    §2" imply more than was measured.

A future post-synthesis or post-P&R re-run of any of these claims, or a
record for the rest of the PHY digital logic once it exists, would live
under its own experiment directory with its own `<record-id>` following
this same convention.
