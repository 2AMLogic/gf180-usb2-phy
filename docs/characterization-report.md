# Characterization report (T1 checklist item 8)

This is the aggregated artifact required by
[`klayout-tools/docs/design-evidence-tiers.md`](https://github.com/2AMLogic/klayout-tools/blob/main/docs/design-evidence-tiers.md)'s
T1 checklist, item 8 ("Characterization report" — "one aggregated, current
artifact summarizing per-spec-row performance across conditions, with the
evidence record each verdict rests on"). It is a **pre-silicon** artifact —
schematic-level PVT-corner simulation, not measured hardware — and is
distinct from `measurements/`, which this repo reserves for post-tape-out
silicon characterization (empty until tape-out; see `README.md`'s "Repo
layout").

It aggregates rather than replaces [`sim/spec-coverage.md`](../sim/spec-coverage.md),
which remains the authoritative row-by-row index from each §8.2 spec row to
its evidence record and the detailed engineering discussion of every
failure. This document adds the provenance/staleness envelope T1 item 8
asks for and states, once, why this repo did not produce it via `klt
signoff`.

## Why this is hand-assembled, not `klt signoff` output

Per issue #27's implementation guidance, `klt signoff`'s current interface
(`klayout-tools` v0.2.0, verified 2026-08-18) was checked against this
repo's evidence layout before writing this report by hand. Neither of its
two aggregation modes fits:

**1. Envelope-aggregation mode (`klt signoff <files>`)** requires each
input to be a JSON envelope matching one of `klt drc`/`klt lvs`/`klt
extract`/`klt sim`/`klt yield`/`klt pex`'s own output shapes
(`klayout_tools/signoff.py`'s `_classify()` recognizes exactly those six).
This repo's `sim/` evidence is produced by the ngspice PVT-corner harness
ported from `gf180-bandgap` (`sim/harness/`, documented in
`sim/README.md`) — a repo-owned tool, not `klt sim` — and its records are
Markdown, not JSON. Pointing `klt signoff` directly at a record fails
immediately:

```
$ klt signoff sim/driver-signal-quality/records/20260817-203552-a408cb6.md
klt signoff: envelope file 'sim/driver-signal-quality/records/20260817-203552-a408cb6.md' is not valid JSON: Expecting value: line 1 column 1 (char 0)
```

**2. Manifest tier-verdict mode (`klt signoff --manifest`)** renders the
full T1–T4 item skeleton mechanically parsed from `klayout-tools`'
`docs/design-evidence-tiers.md` and grades each item's cited evidence —
but every item (including item 8 itself) is graded by the *same* six-kind
`_classify()` check as mode 1: an item is `"met"` only when its evidence
resolves to a passing `drc`/`lvs`/`extract`/`sim`/`yield`/`pex` envelope.
There is no seventh "characterization report" kind, and the doc's own item
8 text — unlike items 3, 4, 6, and 7 — names no `klt`-verb-shaped
machine-checkable evidence for it. That is: even where this mode is
reachable, it has no way to validate item 8's own artifact — it can only
grade *other* items against `klt`'s native JSON outputs. (Reachability
itself is also environment-dependent: this mode reads
`docs/design-evidence-tiers.md` relative to the `klayout-tools` package's
own install location, so it needs a `klayout-tools` checkout with that doc
present alongside the installed package, which a bare `pip`/`uv tool`
install of `klayout-tools` does not ship.)

**Conclusion**: `klt signoff` aggregates `klt`'s own native JSON envelope
kinds; it has no ingestion path for this repo's (and `gf180-bandgap`'s)
Markdown evidence-record convention, and item 8 is not a kind it grades in
either mode. Per this issue's acceptance criteria, that is the documented
fallback rather than a blocker: this report is hand-assembled from
`sim/spec-coverage.md` and the underlying records, exactly as item 8's own
text describes. Filed as a generic tool-gap issue at
[`2AMLogic/klayout-tools`](https://github.com/2AMLogic/klayout-tools) per
this repo's friction protocol (`CLAUDE.md`):
[`klayout-tools#1152`](https://github.com/2AMLogic/klayout-tools/issues/1152).

## Provenance

- **Spec revision**: `spec/usb2-device-phy.md`, status "Ratified
  2026-08-10" (issue #1), last touched at commit
  `51d01dfa7de9f365fcaf09725143c293c09ca868`.
- **This report reflects `main` at commit**
  `b8da35a55241716abc376a0e06aa18664e79ddff` (merge of PR #43, "Run full
  45-corner PVT verification vs ratified spec", 2026-08-18) — the point at
  which every record cited below existed.
- **PDK**: `gf180mcuD` @ open_pdks `c6d73a35f524070e85faff4a6a9eef49553ebc2b`.
- **Simulator**: ngspice-47.
- **Netlist provenance**: schematic — every analog record below is against
  the generated export under `design/netlist/`, not a post-layout
  extraction (no `layout/` content exists yet — see the DRC/LVS row below).

### Staleness check

Each cited record's file is content-hashed below (`sha256`). Regenerate
this table with `shasum -a 256 <path>` for any row and compare — a mismatch
means the record was superseded (a new record ID exists in the same
experiment directory, per `sim/`'s append-only convention) and this report
must be re-aggregated against the newer record before being trusted. Per
`design-evidence-tiers.md`'s "Staleness is failure" rule, an unmatched hash
here disqualifies this report, not just the underlying record.

| Evidence record | sha256 |
|---|---|
| `sim/driver-signal-quality/records/20260817-203552-a408cb6.md` | `dbbbb0ee7ba61358b6fdc96549d774e3ff8dc841eddf4571e29dc92ed6528165` |
| `sim/driver-jitter/records/20260817-203915-5a963e7.md` | `276edcecbc3e24279e22aaf505c6f409df8042860ecf321aa3ba78af985126ed` |
| `sim/dplus-pullup-tolerance/records/20260817-203609-a408cb6.md` | `ccf677b754e18473b927b724450a829b3308c0051d9c205176c011310b9a63bb` |
| `sim/diff-receiver-sensitivity/records/20260817-203852-5a963e7.md` | `64351104194e8c58f766073c1e28a9438af811d50c7fd9294cc04ca610c0c28f` |
| `sim/se-receiver-dp-thresholds/records/20260817-203631-a408cb6.md` | `96235a7ef9181bc4e92af9bee7fa65877594ee712936c3d7399c6874f710f99e` |
| `sim/se-receiver-dm-thresholds/records/20260817-203654-a408cb6.md` | `6f6a7eb2ceacac6249a743c67401f720ad800620a55e223abb011026a88f7b29` |
| `verification/records/bit-codec-functional/records/20260816-074908-4e92fcc.md` | `4e3353e8b1ecfa443f0dfd9be0862f7d7aa623ce08d44beeda35313b75469e3f` |
| `verification/records/utmi-framing-functional/records/20260817-184228-72de176.md` | `254cd8dfee31e3f527694288818a38ddccd939921c920be0bb8ca15369257f73` |

## §8.2 aggregate — every analog spec row, no exceptions

Full corner-matrix detail (per-corner values, failure mechanisms, and the
engineering explanation for each) lives in
[`sim/spec-coverage.md`](../sim/spec-coverage.md); this table restates only
the verdict and citation for each row, so this artifact stands alone as the
one-page T1 item 8 answer.

**No spec limit was relaxed and no failing row is reclassified here.** Four
rows fail at some corners; one carries no pass/fail claim by the ratified
spec's own design (see below) — both are recorded as-is, per `CLAUDE.md`
("Agents do not relax the ratified spec to make a result pass").

| §8.2 row | Verdict | Evidence record |
|---|---|---|
| Rise/fall time | **FAIL** — 3/45 corners exceed the 20 ns bound | `sim/driver-signal-quality/records/20260817-203552-a408cb6.md` |
| Crossover voltage | **FAIL** — 2/45 corners below the 1.3 V bound | `sim/driver-signal-quality/records/20260817-203552-a408cb6.md` |
| Rise/fall matching | **FAIL** — 36/45 corners outside the ±10 % bound (dominant failure) | `sim/driver-signal-quality/records/20260817-203552-a408cb6.md` |
| Full-speed signal quality | **FAIL** on the §6 numeric rows above; monotonicity/single-zero-crossing passes 45/45 | `sim/driver-signal-quality/records/20260817-203552-a408cb6.md` |
| Driver-output timing jitter | **No pass/fail claimed** — §8.2's own note forbids a numeric bound absent from the ratified spec text; recorded as engineering data, 45/45 | `sim/driver-jitter/records/20260817-203915-5a963e7.md` |
| D+ pull-up tolerance | **PASS** 45/45 | `sim/dplus-pullup-tolerance/records/20260817-203609-a408cb6.md` |
| Receiver thresholds — differential | **FAIL** — 30/45 corners fail at the 2.5 V common-mode point; 45/45 pass at 0.8 V and 1.65 V | `sim/diff-receiver-sensitivity/records/20260817-203852-5a963e7.md` |
| Receiver thresholds — single-ended D+ | **PASS** 45/45 | `sim/se-receiver-dp-thresholds/records/20260817-203631-a408cb6.md` |
| Receiver thresholds — single-ended D− | **PASS** 45/45 | `sim/se-receiver-dm-thresholds/records/20260817-203654-a408cb6.md` |
| DRC / LVS | **Not applicable yet** — no `layout/` content to run `klt drc` / `klt lvs` against | — |

**Summary**: 3 of 9 electrical rows PASS at every one of the 45 corners; 4
FAIL at some corners (details and root-cause discussion in
`sim/spec-coverage.md`); 1 carries no spec-mandated pass/fail bound by
design; DRC/LVS await a layout. This is the honest current state of the
design against the ratified spec — the acceptance criteria for this report
explicitly forbid hiding or softening that.

## §11 digital coverage (not a PVT-row claim)

§8.2's table is entirely analog. The digital UTMI-side logic's
verification floor is set by spec §11 (bit-exact functional correctness
against NRZI/bit-stuffing/SYNC/EOP/line-state behavior via a cocotb
testbench), which is already substantiated:

| §11 clause | Verdict | Evidence record |
|---|---|---|
| NRZI encode/decode, bit stuffing/destuffing, codec loopback | **PASS** | `verification/records/bit-codec-functional/records/20260816-074908-4e92fcc.md` |
| SYNC detection, EOP detection, line-state decode, top-level UTMI wrapper | **PASS** | `verification/records/utmi-framing-functional/records/20260817-184228-72de176.md` |

Gate-level PVT timing closure of that logic (standard-cell STA across the
same §8.1 corner grid) is not covered by any record yet — it needs a
synthesized netlist with SDF, which this repo does not produce today. §8.2
does not require it; it is noted here as a known gap, not claimed.

## Reproducing this report

```bash
# Re-run any experiment (mints a new append-only record):
export KLT_SIM_BACKEND=batch
python3 sim/run_corners.py driver-signal-quality
python3 sim/run_corners.py driver-jitter
python3 sim/run_corners.py dplus-pullup-tolerance
python3 sim/run_corners.py diff-receiver-sensitivity
python3 sim/run_corners.py se-receiver-dp-thresholds
python3 sim/run_corners.py se-receiver-dm-thresholds

# Re-check the tool-fit finding above against the installed klt version:
klt --version
klt signoff sim/driver-signal-quality/records/*.md   # expected to fail: not JSON
echo '{"kind":"mixed-signal"}' | klt signoff --manifest -   # needs a klayout-tools
                                                              # checkout with docs/
                                                              # alongside the install

# Re-hash every cited record and diff against the "Staleness check" table above:
shasum -a 256 \
  sim/driver-signal-quality/records/20260817-203552-a408cb6.md \
  sim/driver-jitter/records/20260817-203915-5a963e7.md \
  sim/dplus-pullup-tolerance/records/20260817-203609-a408cb6.md \
  sim/diff-receiver-sensitivity/records/20260817-203852-5a963e7.md \
  sim/se-receiver-dp-thresholds/records/20260817-203631-a408cb6.md \
  sim/se-receiver-dm-thresholds/records/20260817-203654-a408cb6.md \
  verification/records/bit-codec-functional/records/20260816-074908-4e92fcc.md \
  verification/records/utmi-framing-functional/records/20260817-184228-72de176.md
```

This report is itself append-only in spirit: a later re-run that changes
any cited record's hash means this report is stale and must be superseded
by a new version of this file (or a dated addendum), never silently edited
to hide the drift.

## Addendum (2026-09-21): this report is now machine-graded as T1 item 8

Issue #78's T1 signoff manifest era closes the loop the "Why this is
hand-assembled" section above describes: `klt signoff --manifest` gained
a **generic evidence envelope** for exactly this shape of non-`klt`-native
artifact (klayout-tools#1152), and this report now has one —
[`manifests/item8-characterization.json`](../manifests/item8-characterization.json)
— cited, content-hash-pinned, and graded as T1 item 8 ("Characterization
report") by
[`manifests/gf180-usb2-phy.json`](../manifests/gf180-usb2-phy.json),
with the rendered verdict of record frozen beside it. The envelope asserts
this artifact's existence, currency and complete per-row coverage — **not**
a claim that every row passes; the four FAIL rows above fail as recorded.
The v0.2.0-era statements above stand as history: at that revision neither
of `klt signoff`'s two modes could ingest this report at all, and the
file-link through `klt signoff --manifest` did not exist. The staleness
table above remains the operational freshness check for this *document*;
the manifest's envelope is regenerated in the same change whenever this
file is (see `manifests/README.md`).

## Addendum (2026-10-08): current verdicts that supersede rows above

Issue #120 reconciliation. The tables above are dated history (the report
as of 2026-08-18) and are left intact; where a newer record supersedes a
row, the newer record is authoritative and `sim/spec-coverage.md` is the
index. The Staleness check table above pins the original records and still
verifies; it is not a claim those records are the newest.

| §8.2 row | Superseding verdict | Evidence record |
|---|---|---|
| Receiver thresholds — differential | **PASS** — 45/45 corners at each of the 0.8 V, 1.65 V and 2.5 V common-mode points (worst input-referred threshold −81 mV against the unchanged ±200 mV requirement). Supersedes the 30/45 failure at 2.5 V above. | `sim/diff-receiver-sensitivity/records/20261008-193113-2e9f63e.md` (issue #97) |
| D+ pull-up tolerance | **PASS** 45/45 — re-run against the flattened `dplus_pullup` netlist, same verdict | `sim/dplus-pullup-tolerance/records/20260905-185112-6bfe679.md` |
| DRC / LVS | **Digital half**: DRC-clean and LVS-matched (`verification/records/digital-drc/`, `verification/records/digital-lvs/`). The "no `layout/` content" statement above is stale for the digital half. **Analog half**: all five blocks have a committed, fully routed, DRC-clean GDS under `layout/analog/`, and all five match transistor-level LVS against their schematic netlists (issue #346). Still **not** signoff-quality: no clean-verdict ERC (the supply-structural ERC of issue #248 landed and is graded `met` as T1 item `11.analog`, but its envelopes carry `check_status: not_checked`), no extracted re-simulation, no resistor dimension verified by the compare, and no assembled analog top level (`layout/README.md` § "Analog"). | `layout/README.md`; `verification/records/analog-lvs/records/20261115-175000-5279711.md`; `verification/records/analog-layout/records/20261116-000742-8dff986.md` |

**Current tally**: of the 9 electrical rows, 4 PASS at 45/45 (D+ pull-up,
differential receiver, single-ended D+, single-ended D−), 4 **FAIL** (all
driver rows: rise/fall time, crossover, rise/fall matching, and the
full-speed signal-quality row that aggregates them), and 1 (jitter) carries
no pass/fail claim. This supersedes the "3 PASS / 4 FAIL" tally and the
differential-receiver FAIL row above; the "four FAIL rows" wording in the
2026-09-21 addendum below stays numerically correct, but the four are now
exactly the driver rows.

**Digital timing.** The "gate-level PVT timing ... not covered" note above
is refined by `verification/records/post-layout-pvt/records/20261015-011505-32db02a.md` (regenerated
after the #131 physical re-run; method first established in
`20261008-195826-74ccfac`): three liberty corners with extracted capacitance attached (not the §8.1
45-corner matrix), lumped capacitance with no wire RC delay, ideal clock,
7 unannotated and 3 partially unannotated drivers. Name-matched SPEF
annotation in earlier records was not evidence of attached parasitics.
SDF-annotated gate-level verification remains blocked (`post-layout-functional`
record `20261015-011506-32db02a`; the zero-delay gate replay of the regenerated
routed netlist passes 111/111).

## Addendum (2026-12-29) — §8.2 driver-output timing jitter

On merge of PR #592, DR-0009 amends §8.2 to limit driver-output jitter at
the D+/D− crossover into the 50 pF load to ±2.0 ns for consecutive
transitions and ±1.0 ns for paired transitions. The December extracted
driver run covered 45 corners without jitter limits. Its longest transition
interval was six bits. Issue #249 tracks the graded 45-corner run with
seven-bit intervals and fourteen-bit pairs in both polarities. Until then,
the record supplies engineering data and `5.analog` remains unmet.
[DR-0009, Decisions 1–5](../spec/decisions/0009-driver-output-jitter-limit.md) ·
[December driver-jitter record](../sim/driver-jitter/records/20261207-010219-330eed6.md)

## Addendum (2026-12-29, issue #249) — extracted driver timing jitter

The twelve-transition stimulus covers seven-bit intervals and fourteen-bit
pairs in both polarities. Across 45 corners, the largest consecutive jitter
was 16.38 ps at `fs_27c_2.97v` (limit 2000 ps), and the largest paired
jitter was 2.16 ps at `ss_125c_2.97v` (limit 1000 ps). These values cover
the ideal-stimulus driver contribution in DR-0009 Decision 3.

The recorded bound allowed up to 1 ps between the twelfth and last
crossovers. All 45 reported zero. Item `5.analog` remains unmet pending
a fleet envelope that requires exact coincidence.

| Evidence record | sha256 |
|---|---|
| `sim/driver-jitter/records/20261229-111010-57f1618.md` | `83034102d66ab18295c5a906914ad2e32d787e33d666661a2da9fd1efda60f9e` |

## Addendum (2026-12-29, issue #249) — driver-output timing jitter graded

This supersedes the closing paragraph of the addendum above. Record
`20261229-134323-735cb87` repeats the run with `xings_extra_ps` required to be
exactly zero, which all 45 corners meet. §8.2 driver-output timing jitter
**PASSES** 45/45 on the extracted driver: consecutive at most 16.38 ps
(`fs_27c_2.97v`, limit 2000 ps), paired at most 2.16 ps (`ss_125c_2.97v`,
limit 1000 ps). This is the ideal-stimulus driver contribution only (DR-0009
Decision 3). The run used the [two PDK inputs](../sim/driver-jitter/corners/20261229-134323-735cb87/pdk-provenance.md)
documented in #608. On the 0.9.2 delivery, `5.analog` rendered `met`.
The 0.10.10 extraction changed the driver DUT from `46b1247c…` to
`9d547064…`. The new delivery needs the same checks at the pinned PDK,
so the current manifest retains the jitter gap.

| Evidence record | sha256 |
|---|---|
| `sim/driver-jitter/records/20261229-134323-735cb87.md` | `f08c01c272669bb44896aea9b09504fcafe2a08400cfe8f13bb5f6b2cfb14365` |

## Addendum (2026-12-29, PR #540) — full-speed signal quality

The August table's monotonicity claim is withdrawn. The crossover check
passed at 45/45 corners, and the §6 numeric failures stand. The driver
bench checks the last differential crossover against the first falling
crossover and measures the D+ extrema. A reversal within the rails can
escape these checks. Monotonicity remains unverified for the schematic
and both extractions. The [coverage index](../sim/spec-coverage.md#the-table)
and the T1 manifest now record this gap.
