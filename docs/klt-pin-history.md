# `klt` pin-move history

Dated history: how this repo's `klayout-tools` (`klt`) pin got to where it is,
one numbered entry per move. The **current** pin is the table in
[`environment-setup.md`](environment-setup.md) § "Pinned versions" — read that
first; nothing here is an install instruction. Moves 1-8 describe a
git-revision pin scheme that move 9 superseded, so do not install a
`git+...@<sha>` revision named below. Move numbers are cited by records under
`verification/records/` and by `manifests/README.md`, so they are stable: a
future bump appends the next move here and changes the table there.

1. `af5791b5` → `b3e284fff4243cdc5ab59a684d9c0582444b485d` by issue #25,
   specifically to pick up the netlist-driven layout-plan compiler/executor
   (klayout-tools PR #1158 "Phase C", `klayout_tools.layout_plan_execute`,
   plus its follow-up fix #1161) that `scripts/gen_analog_layout.py` calls
   — see `layout/README.md`.
2. `b3e284f` → `07b1f04f29f21b3f8551d3937183b206a57a5e3a` by issue #52.
   `b3e284f` was authored 2026-08-18T08:48:51Z; the friction issues that
   same exercise filed (klayout-tools#1163/#1164/#1165) all closed
   `COMPLETED` between 12:19Z and 14:33Z **that same day**, so the pin this
   repo carried predated every fix by hours despite never having been
   re-pinned since. `07b1f04f` is klayout-tools' `main` tip as of this
   move (2026-08-26T00:25:45Z) — confirmed (`gh api
   repos/2AMLogic/klayout-tools/compare/<fix-commit>...main`) to have every
   relevant fix commit as a strict ancestor. See
   `verification/records/analog-layout/records/20260826-003645-4644a26.md`
   for what re-measuring against it did and did not change.
3. `07b1f04f` → `8bd3f0b09a87641b093d655a7282b8f730db19e8` by issue #68,
   specifically to pick up two fixes this repo's committed analog plans were
   waiting on, both closed `COMPLETED` 2026-09-06 — klayout-tools#1502
   (merge [`815d8abadf4182bd1b2543c1dee2f7d04a5ee904`](https://github.com/2AMLogic/klayout-tools/commit/815d8abadf4182bd1b2543c1dee2f7d04a5ee904),
   PR #1509: `layout_plan_execute._resolve_routing_spec()` forwards
   `routing.cross_block_layer_role` instead of silently dropping it, and
   hard-fails on unknown `routing` keys) and klayout-tools#1501 (merge
   [`8d094b70628aae2d4cdba7544989c415c1f877a4`](https://github.com/2AMLogic/klayout-tools/commit/8d094b70628aae2d4cdba7544989c415c1f877a4),
   PR #1507: routing width and the via-drop square are floored at the
   resolved deck's own DRC minimums). Both are **strict ancestors** of the
   new pin — verified with the doc's own rule, `gh api
   repos/2AMLogic/klayout-tools/compare/<fix-commit>...8bd3f0b09a87641b093d655a7282b8f730db19e8`
   returning `status: "ahead"` with `behind_by: 0` for each (`ahead_by` 83
   and 84 respectively); the old pin `07b1f04f` is likewise `behind_by: 0`,
   `ahead_by: 189`. `8bd3f0b0` was klayout-tools' `main` tip at the time of
   this move (2026-09-09T20:48:26Z). The `klt` self-reported version crosses
   a minor boundary with this move (`0.3.0+g07b1f04f29f2` →
   `0.4.0+g8bd3f0b09a87`). See
   `verification/records/analog-layout/records/20260909-213500-29c5780.md`
   for what the pin bump alone changed with byte-identical plans, and
   `…/20260909-215500-29c5780.md` for what spending
   `routing.cross_block_layer_role` on `dplus_pullup` then bought.
4. `8bd3f0b0` → `bf90e1d5e3a624ea2e098efdfe76596081508751` by issue #70,
   specifically to pick up klayout-tools#1640's fix (merge
   [`df36f4fce8c63e367c132a3335369a877acc4ebb`](https://github.com/2AMLogic/klayout-tools/commit/df36f4fce8c63e367c132a3335369a877acc4ebb),
   PR #1662: `rm1`/`rm2`/`rm3` — plus `tm6k`/`tm9k`/`tm11k`/`tm30k` —
   gf180mcu metal-resistor device classes now recognised by
   `netlist_digest`), the ingestion blocker behind `differential_driver`
   being the only one of the five analog blocks klt could not ingest at
   all. The fix commit is a **strict ancestor** of the new pin —
   `gh api repos/2AMLogic/klayout-tools/compare/df36f4fce8c63e367c132a3335369a877acc4ebb...bf90e1d5e3a624ea2e098efdfe76596081508751`
   returns `status: "ahead"`, `behind_by: 0`, `ahead_by: 39`. `bf90e1d5e3a6`
   is not klayout-tools' bare `main` tip at the time of this move (`main`
   was one commit ahead, `160073f34f74e1796b903586a2f278a0438a6462`, whose
   sole parent *is* `bf90e1d5e3a6`, with several CI legs still `queued` —
   `gh api
   repos/2AMLogic/klayout-tools/compare/bf90e1d5e3a624ea2e098efdfe76596081508751...160073f34f74e1796b903586a2f278a0438a6462`
   returns `status: "ahead"`, `behind_by: 0`, `ahead_by: 1`); it is the
   newest commit whose own CI had fully completed with every check-run
   `conclusion: "success"` at check time. The pin move itself is much larger
   than that one-commit gap to `main`: `gh api
   repos/2AMLogic/klayout-tools/compare/8bd3f0b09a87641b093d655a7282b8f730db19e8...bf90e1d5e3a624ea2e098efdfe76596081508751`
   returns `status: "ahead"`, `behind_by: 0`, `ahead_by: 70` — 70 commits
   spanning 2026-09-09T20:48:26Z → 2026-09-12T18:19:29Z (just under three
   days), with the fix commit `df36f4f` 31 commits past the old pin and 39
   short of the new one (31 + 39 = 70). `behind_by: 0` means the old pin
   is a strict ancestor, so the move is still purely forward — a
   fast-forward, but not a one-commit one. The `klt` self-reported version does
   not cross a minor boundary this time (`0.4.0+g8bd3f0b09a87` →
   `0.4.0+gbf90e1d5e3a6`). **What the move bought, and what it didn't**:
   `differential_driver`'s netlist now ingests cleanly (confirmed live), but
   a committed plan still isn't possible — `klt gen`'s `res_array` generator
   has no drawn-geometry support for a gf180mcu metal resistor at all, and
   silently draws the wrong device (a poly resistor) instead of failing
   when a plan leaves `flavor`/`metal_level` at their defaults for an `rm1`
   device, a distinct, narrower gap filed generically as
   [klayout-tools#1731](https://github.com/2AMLogic/klayout-tools/issues/1731).
   See
   `verification/records/analog-layout/records/20260912-191922-5953e89.md`
   for the full reproduction, the byte-identical re-confirmation for the
   four already-committed plans, and a throwaway probe's initial (unrouted)
   placement/DRC reading for `differential_driver`.
5. `bf90e1d5e3a6` → `61e743088f4722854d18b0cc48bd98c3dee58cf6` by issue #72,
   specifically to pick up klayout-tools#1731's fix (merge
   [`1641fa5f9617e57931debbfc2bc58fab62799348`](https://github.com/2AMLogic/klayout-tools/commit/1641fa5f9617e57931debbfc2bc58fab62799348),
   PR #1774: `res_array`'s `metal_level` mechanism gains real drawn-geometry
   support for gf180mcu's `rm1`/`rm2`/`rm3` metal-resistor device classes,
   and a new `device_groups[]`-declared-class-vs-resolved-generator-output
   mismatch check appends a `warnings[]` entry instead of silently
   substituting the wrong device), the last blocker standing between
   `differential_driver` and a committed layout plan. The fix commit is a
   **strict ancestor** of the new pin — `gh api
   repos/2AMLogic/klayout-tools/compare/1641fa5f9617e57931debbfc2bc58fab62799348...61e743088f4722854d18b0cc48bd98c3dee58cf6`
   returns `status: "ahead"`, `behind_by: 0`, `ahead_by: 1`; the old pin
   (`bf90e1d5e3a6`) is 32 commits **behind** the fix (`compare/1641fa5f...
   bf90e1d5e3a6` → `status: "behind"`, `behind_by: 32`), confirming it did
   not contain it. **The new pin is klayout-tools' bare `main` tip**
   (`61e743088f4722854d18b0cc48bd98c3dee58cf6`, 2026-09-13T18:59:37Z) — a
   deliberate deviation from the "confirm CI, don't just take `main`" habit
   the fourth move set, made because checking both candidates' CI directly
   (not assumed from either commit's filing-time snapshot) showed `main`
   tip was the *more* complete one: the fix commit itself has two
   `cancelled` check-runs alongside eleven `success` ones, while `main`
   tip's fourteen check-runs are all `conclusion: "success"`. The `klt`
   self-reported version does not cross a minor boundary
   (`0.4.0+gbf90e1d5e3a6` → `0.4.0+g61e743088f47`). **What the move bought,
   and what it didn't**: `differential_driver` now has a committed,
   correctly-drawn plan (`layout/analog/plans/differential_driver.json`) —
   its two `RM1` series-termination resistors draw real `Metal1`/`Via1`/
   `Metal2` geometry with an explicit `params.metal_level: 1`, confirmed by
   direct GDS layer inspection and a zero-length `warnings[]` array, not
   assumed. The four already-committed plans are unaffected at the
   drawn-geometry level — verified by per-layer Boolean XOR against the
   superseded record's frozen artifacts (zero area difference on every layer
   of all four blocks), **not** by byte comparison: the GDS files are
   geometrically identical but not byte-identical, differing only in the
   order the same elements are emitted. **The new mismatch-warning
   check itself found something this move did not set out to look for**:
   three of those four plans (`differential_receiver`, `se_receiver_dm`,
   `se_receiver_dp`) have their own declared-class-vs-drawn-device mismatch
   — a `PPOLYF_U_1K`-declared bias/reference resistor drawn as the
   default-flavor `ppolyf_u` body instead, present since before this pin
   moved and only now visible. That is a real finding this record does not
   fix (see the record and the follow-up issue it links) — this repo's own
   plan documents disagreeing with the netlist they were written against,
   not a further `klt` gap. See
   `verification/records/analog-layout/records/20260913-192744-b653c71.md`
   for the full reproduction, the geometric re-confirmation (per-layer XOR)
   for the four already-committed plans' drawn geometry, the layer-level
   confirmation that `differential_driver`'s `RM1` groups now draw correctly,
   the newly-surfaced `PPOLYF_U_1K` mismatch finding, and the characterization
   of the GDS byte-level ordering difference.

6. `61e743088f4722854d18b0cc48bd98c3dee58cf6` →
   `e8ca621a6961879cec1af60cc932c3b3d58ddcaa` by issue #78, driven by the
   T1 signoff block manifest rather than by one upstream fix: grading T1
   state with `klt signoff --manifest` requires (a) the **eleventh checklist
   item** "Power delivery (structural)" (klayout-tools#2025/#2057, merged
   2026-09-19 — every earlier `klt` renders a ten-item report, and by this
   repo's own recorded re-survey reads that item's absence made prior
   gap-to-T1 tables stale the day it landed), and (b) `klt lvs`'s
   `provenance.input.content_hash` recording (klayout-tools#1969) so an
   "LVS clean" citation can be freshness-pinned at all. The item-11 merge
   `428951e036935d37161732adb55915049c598cc4` is a strict ancestor of the
   new pin — `gh api repos/2AMLogic/klayout-tools/compare/428951e036935d37161732adb55915049c598cc4...e8ca621a6961879cec1af60cc932c3b3d58ddcaa`
   returns `status: "ahead"`, `behind_by: 0`, `ahead_by: 58` — and the old
   pin is likewise purely behind it (`behind_by: 0`, `ahead_by: 263`).
   `e8ca621a` is klayout-tools' `main` tip (2026-09-21T12:10:33Z) at the
   time of this move, with its own CI complete: all 18 check-runs
   `conclusion: "success"` at the time of this move. **The same move also
   repairs a drifted second pin**: `.github/workflows/ci.yml` still
   installed the *first* pin `b3e284f` (it was never moved by re-pin
   moves 2-5, and at `b3e284f` the CI could not have rendered item 11 or
   re-run the manifest at all); it now installs the same revision as
   `scripts/setup-env.sh`, restoring the "keep in sync with
   docs/environment-setup.md" invariant both files declare. The `klt`
   self-reported version crosses a minor boundary (`0.4.0+g61e743088f47` →
   `0.5.0+ge8ca621a6961`). **What the move bought, and what it didn't**:
   the digital LVS verdict reproduces (`status: "match"`, negative control
   still correctly rejected) at the new pin — and the re-run's envelope
   now records `provenance.input.content_hash`, which the superseded Aug-25
   envelope could not; re-minted as
   `verification/records/digital-lvs/records/20260921-132813-1376d98.md`.
   The five committed analog plans re-execute with no status change
   (DRC-clean everywhere, `0 warnings[]` everywhere, routed tally
   unchanged per block), but `dplus_pullup`'s drawn Metal-1 routing
   genuinely changed shape — 63,504,000 dbu² less on layer `34/0` vs the
   superseded run, produced by the upstream routing-semantics commits
   (#1931/#1936/#1945/#2098/#2144) between the pins — minted as
   `verification/records/analog-layout/records/20260921-130120-223bae5.md`
   rather than assumed identical. The four other blocks' GDS are
   `cmp`-identical to the superseded record's. **Engine note**: this venv
   explicitly holds `klayout==0.30.10` — the `klayout_version_expected`
   this pin reports as tested — so fresh envelopes carry
   `klayout_version_mismatch: false` (a venv left to resolve the newest
   `klayout` shows the flag `true`; the first extraction attempt here did,
   and was discarded, not committed).

7. `e8ca621a6961879cec1af60cc932c3b3d58ddcaa` →
   `7ee09483b74867a47a05eb353015c2cf5ca33ef3` by issue #188, to grade item
   5.analog. The move was needed for two reasons: `measurements[].expr`
   (klayout-tools#2533) and list-form item-5 evidence with `spec_rows`
   coverage (klayout-tools#2959, which lets several `klt sim` envelopes
   jointly cover one item). **`v0.7.0` (`0e2362bd`) has #2533 but not #2959**:
   `klayout_tools.signoff` there has no `_grade_multi_citation`. So the pin is
   the commit the fleet-dispatch host's `klt` was built from (`klt
   0.7.1.dev1743+g7ee09483b748`), which contains both, not a release tag.
   Re-pin to a release once one carries #2959.
   For this move only the lint half of `npm run check:ci` was run locally
   (`npm run lint`'s chain plus `scripts/check_signoff_report.py`); the cocotb
   half (`npm run test`) was left to CI. The re-pin made two live
   `analog-layout` records' `setup-env.sh` provenance hash stale; they are
   superseded by source-only records, not re-run.

8. #187 (artifact-anchored generic envelopes for T1 items 1, 2, 9 and 10,
   klayout-tools#2843, first released in 0.7.0) needs no further pin move: the
   `7ee09483` pin above descends from 0.7.0, so it already carries that grader.
   The old `e8ca621a` revision predates it and renders those items
   `unmet`/`no_evidence` whatever is cited. The unreleased `klt signoff --attest`
   (klayout-tools#2844) is not used. No evidence record was re-minted.

9. `7ee09483b74867a47a05eb353015c2cf5ca33ef3` (`0.7.1.dev1743+g7ee09483b748`) →
   release `0.8.0` by issue #257, on the operator's approval to move chip repos to
   the current klayout-tools release. It supersedes the "re-pin to a release once
   one carries #2959" note in move 7: 0.8.0 contains #2959, #3768 and #3769.

   Issue #260 (2026-10-28) then used #3768: `manifests/gf180-usb2-phy.json`
   declares its item-5 rows under `spec_rows."5.analog"`, so 5.digital is no
   longer charged with the analog rows (no `5.digital` rows are declared;
   spec §8.2 ratifies none). It then rendered `unmet`: klt 0.8.0 wants a
   `functional-verification` citation beside the `sta` one. Issue #295 added
   those citations (record `20261020-033000-4be8f5b`) and 5.digital is `met`.

10. Release `0.8.0` → release `0.9.0` by issue #263, once 0.9.0 (on PyPI; 0.9.1 is
   also out) carried klayout-tools#4666: `klt gen res_array` snaps `length_um`
   to the manufacturing grid and refuses a length below the deck's `sab.width.1`
   floor unless `params.short_length` is `lengthen`, reporting the realised
   length in `drc_hints.length_snap`. `dplus_pullup` is now regenerated from the
   netlist lengths with no `length_um` override (only `short_length: "lengthen"`
   on `r_seg0`), and the realised lengths equal those hand-set by DR-0010. The
   other three child-A blocks are geometrically identical to their 0.8.0 GDS
   (per-layer XOR, zero area difference) but not byte-identical, so their
   `gds_sha256` values in `layout/analog/provenance.json` moved. See
   `verification/records/analog-layout/` for the record.

   What the same move did to the digital LVS verdict went unnoticed for the
   whole life of the pin: `scripts/digital_lvs.py` passes
   `klt extract --abstract-cell-lef`, and 0.9.0 turned that flag from the
   per-cell-type fallback it was at 0.5.0 (and remains documented as) into a
   *union* — the LEF's well/substrate PORTs (`VNW`/`VPW`, drawn on well
   layers) were injected into every abstracted cell whose pins were already
   fully label-resolved, growing the extraction 366 → 1430 nets and landing
   the floating well pins in `klt lvs`'s power-pin universe, where they
   failed `power_connectivity` (`power.inconsistent_pin_net`) against a
   reference that correctly declares no such pin. While the flag was passed
   the power half mismatched on every run, which also silently disarmed the
   harness's negative-control gate (it can only fail when both halves
   compare clean). It was not caught by the pin-move re-checks because the
   digital-LVS harness is not wired into CI — "`npm run check:ci` was
   re-run against each new pin" never exercised `scripts/digital_lvs.py`
   (its only re-mints came from unrelated refactors staling a provenance
   hash). Fixed in issue #392 by dropping the flag (the abstraction is
   label-resolved again; the full-pass verdict and the negative control are
   re-measured in `verification/records/digital-lvs/records/20261115-200849-6416f1a.md`)
   and filed upstream as klayout-tools#5842.

   **Engine-pin follow-up (2026-11-19, issue #472)**: the pin's *engine* —
   the `klayout` wheel `klt` drives — was found unpinned (`klayout-tools`
   only floors it at `klayout>=0.30`), floating with PyPI. klt 0.9.0 reports
   `klayout_version_expected: 0.30.12`, but a fresh resolve yields 0.30.13
   (PyPI latest, 2026-11-05) and sets `klayout_version_mismatch: true` —
   the exact state the move-6 note above warns about. This matters here
   because the analog `--check` gate hashes whole GDS streams, whose bytes
   are engine-sensitive. Issue #472's reproduction gap (all five analog
   streams regenerating DRC-clean but byte-different from the committed pins
   on one worker class) prompted the measurement in
   `verification/records/analog-layout/records/20261119-054500-f290041a.md`:
   both 0.30.12 and 0.30.13 reproduce the committed pins on the reporting
   worker, so the pins are engine-robust across adjacent builds — but the
   engine is now pinned explicitly to the build klt 0.9.0 declares tested:
   `KLAYOUT_VERSION="0.30.12"` in `scripts/setup-env.sh`, mirrored in
   `.github/workflows/ci.yml` (same sync discipline as the `klt` and cocotb
   pins) and documented in `docs/environment-setup.md`. Bump
   `KLAYOUT_VERSION` together with `KLT_VERSION` at the next pin move.

11. Release `0.9.0` → release `0.9.2` by issue #483, once 0.9.2 (on PyPI
   since 2026-11-14) carried klayout-tools#5031: item 3 (DRC), item 4 (LVS)
   and the post-layout item accept a **per-member citation list**, which is
   the citation shape #246 (T1 item 3.analog) was parked waiting for — 0.9.1
   skipped, 0.9.2 is the first release after the fix. The move was gated
   before any edit: a scratch manifest with a five-entry list under
   `3.analog` renders that item `met` at 0.9.2 (5/5 members covered, report
   19/22), while the committed manifest renders all 22 rows with **zero
   verdict or reason changes** (18 `met` + 1 `not_applicable` + 3 `unmet`
   before and after). The report updates the build and checklist hashes,
   citation paths and hashes, item 4.analog's member counts (5/5), and
   checklist text for items 6 and 11. In 11.analog the cited driver's
   `power_delivery.substrate_continuity` now records `checked: true` and
   `by_assertion: false`. All five analog ERC runs checked for supply
   shorts through both metal and substrate. The engine pin
   held: 0.9.2 reports `klayout_version_expected: 0.30.12`, so
   `KLAYOUT_VERSION` is unchanged.

   What the move did to the committed analog streams: **every one of the
   five `gds_sha256` moved again** (engine identical at 0.30.12, plans and
   netlists identical — the same klt-version byte-instability class as the
   0.8.0 → 0.9.0 move above, tracked upstream as
   [klayout-tools#6943](https://github.com/2AMLogic/klayout-tools/issues/6943)),
   so `--deliver` re-delivered all five and
   `provenance.json` records `klt_version: "0.9.2"` per block
   (record `20261120-191504-372cca1d`). Everything that cited the old bytes
   was re-measured, not edited: `klt drc` 5× clean
   (`20261120-191500-372cca1d`), analog LVS **5/5 `match`** — the explicit
   re-check against klayout-tools#5311's shared-diffusion extract/LVS
   difference; no such regression shows on these five streams
   (`20261120-191501-372cca1d`) — analog ERC all-pass with controls firing
   and the 0.4–1.2 um gap plateau still clean
   (`20261120-191502-372cca1d`), resistor-dims 19/19 with 0 findings
   (`20261120-191503-372cca1d`), and `scripts/digital_lvs.py` run by hand
   (it is not wired into CI — the gap entry 10 records): **full gate-level
   pass**, signal compare `match` and `power_connectivity: match`. The
   parasitic-extraction probe records are superseded without a re-run
   (7.analog stays `unmet`/`no_evidence`; a fresh probe on the 0.9.2 bytes
   mints its own record).

   One source adaptation: `layout_plan_execute._device_owned_port_names`
   became public `device_owned_port_names` in 0.9.2 (same signature and
   semantics) and the private alias is gone, so
   `scripts/gen_analog_layout.py` imports the public name — the repo had
   been reaching for the private helper. `signoff/evidence/` was
   regenerated (`signoff/check.py --regen`) and
   `manifests/t1-signoff-report.json` re-rendered at 0.9.2 with the
   manifest's 4.analog/11.analog citations re-pointed at the fresh records.

12. The first candidate for the move from `0.9.2` in issue #538 was `0.10.0`, on the operator's
    assignment of the pin bump separately from #461 (the T1 item
    7.digital slow-corner replay, which needs the functional-verification
    source digest 0.10.0 carries; #461 owns that replay and its record).
    0.10.0 declares `klayout_version_expected: 0.30.13`
    (`klayout_tools._build_info`: `GIT_TAG v0.10.0`, `GIT_COMMIT
    9152898a2cde...`), so `KLAYOUT_VERSION` moved `0.30.12` → `0.30.13` in
    the same change — the first move since the engine-pin follow-up in
    entry 10 that exercises its "bump together" rule. The `gf180mcu`
    curated deck moved with the release: content hash `sha256:c3f2cce4...`
    → `sha256:09232d1d...`.

    **Signoff, zero verdict changes.** `signoff/check.py --regen`
    re-pinned items 9 and 10 — the pin block, and the two inventoried
    files this move edits (`ci.yml`, `environment-setup.md`) — and
    `manifests/t1-signoff-report.json` was re-rendered at 0.10.0: the 22
    T1 rows read **18 `met` + 1 `not_applicable` + 3 `unmet` before and
    after, with no `status` or `reason` change on any row**, and the three
    unsupported-tier rows (T2, T3, T4) read `unmet`/`tier_not_supported`
    before and after. What moved in the report: the build stamp (version,
    git commit and tag, and `grading_ruleset_id` `2b5ecfa0...` →
    `7da027d1...`), the checklist source hash (`d9287ec9...` →
    `6df22f04...`) and with it the checklist text of items 3, 4, 5, 6, 7
    and 11, the citation hashes of the regenerated items 9 and 10, and
    fields new in 0.10.0's renderer (`citations_graded[]`, `spec_rows[]`,
    `unmet_reason_counts`, `yield_campaign`, `geometry_source`).

    **One 0.10.0 source adaptation, in the generator.**
    `layout_plan_execute` no longer imports `compose`: the terminal
    compose goes through `layout_plan_ports.compose_with_ports()`
    (klayout-tools#8617), which resolves `compose` in its own module and
    passes the request directory positionally.
    `scripts/gen_analog_layout.py` observes that module's `compose` now
    and forwards positional arguments — the same class of adaptation
    entry 11 made for `device_owned_port_names`. Unadapted, every run died
    before writing a report (`AttributeError: module
    'klayout_tools.layout_plan_execute' has no attribute 'compose'`).

    **What the move did to the analog streams: nothing was re-delivered,
    and nothing can be at this pin.** The committed streams stay the 0.9.2
    delivery — all five `gds_sha256` unchanged, `klt_version: "0.9.2"` per
    block in `provenance.json`. The replay gate
    `gen_analog_layout.py --check` exits **3** at 0.10.0 + 0.30.13: all
    five regenerated streams differ from the committed pins (record
    `20261206-160504-616951b7`). The control passes — the unmodified
    generator at 0.9.2 + 0.30.12, same host and same pinned PDK root,
    reproduces all five (`CHECK OK`). The 0.10.0 regeneration is not
    deliverable: 0/5 fully routed, 0/5 DRC-clean, a multi-net short on
    every block, so `--deliver` would refuse all five. This is **not**
    entry 11's byte-only instability: the break is upstream of the
    scripted pass. klt 0.10.0's own plan stage differs geometrically from
    0.9.2's on every block (`klt diff`: `equivalent: false`, 41 / 12 / 25 /
    14 / 14 differing cells; written at dbu 0.001 instead of 0.0005;
    klt-plan-routed nets 12 / 3 / 11 / 4 / 4 instead of 2 / 1 / 6 / 1 / 1)
    and alone carries one `metal1.space.1` on each receiver under both
    decks. Reworking the scripted router for the 0.10.0 plan stage and
    re-delivering is not part of #538 and is not done.

    What holds **on the committed bytes** at 0.10.0, re-measured:
    standalone `klt drc` 5/5 clean under the new deck (record
    `20261206-160510-616951b7`, which also discloses the deck's coverage
    changes: one more skipped rule, `comp.width.moscap.1`, and a new
    `approximated_rules` list); analog LVS 5/5 `match` with every
    verdict-bearing field equal (`20261206-160500-616951b7`); analog ERC
    all-pass with the controls firing (`20261206-160501-616951b7`);
    `klt extract` reproducing all five committed extracted netlists byte
    for byte (`20261206-160502-616951b7`, `20261206-160503-616951b7`).
    The resistor-dimension check was run as a probe only (19 devices, 0
    findings) and not recorded.

    Ten live analog records pinned the hash of `scripts/setup-env.sh` and
    went stale with this edit (five `analog-layout`, two
    `analog-extraction`, one each `analog-erc`, `analog-lvs`,
    `analog-pex`); each is superseded by a successor under the same
    `20261206-1605xx-616951b7` stamp, not edited. `analog-drc` does not
    pin the setup script but was re-minted too, because its deck moved.

    As in entry 10, `npm run check:ci` does not exercise the analog
    generator: the replay gate had to be run by hand to find this.

`npm run check:ci` was re-run against each new pin before it was committed.


    **2026-12-26, selected release.** The operator selected 0.10.10 after
    #539 moved all routing into the scripted pass. The published wheel
    (tag `v0.10.10`, commit `a798840b`) declares KLayout 0.30.14.
    With gf180mcuD at open_pdks `c6d73a35`, the generator delivered all
    five blocks fully routed and DRC-clean. A second, unfiltered
    `--check` reproduced all five GDS hashes. The delivered streams also
    match the 0.10.10 scratch streams recorded by #539 byte for byte.

    All five parasitic netlists changed. The earlier simulation records
    describe their archived DUTs. New post-layout PVT measurements on the
    selected release need their own records.
    Regenerating the inventories and frozen report at 0.10.10 preserved
    the status and reason of all 25 rows relative to main at `de84f237`.
    Of the 22 T1 rows, 12 are met and one is not applicable. Item 2.analog
    now binds each GDS individually alongside the audited layout inventory.
    The grader verifies all six members and compares the stream hashes with
    the LVS and ERC reports in the same partition.

    After merging the #586 digital route from main at `f7cb4c42`, the
    0.10.10 replay of digital DRC, supply ERC and gate-level LVS supplied
    fresh citations for items 3.digital, 4.digital and 11.digital.
    The comparison against that main revision preserved all 25 row
    verdicts and reasons. Of the 22 T1 rows, 18 are met, three are unmet
    and one is not applicable.

    **2026-12-27.** The [coverage index](../sim/spec-coverage.md) records
    the three new 45-corner runs and identifies the six experiments still
    awaiting measurements on the new extraction. The three batch records
    disclose a PDK stamp mismatch between the submitting host and worker.

    **2026-12-28.** The remaining six experiments completed 45/45 worker corners
    on the new extraction (`20261228-174900-662bffd`, `20261228-174901-662bffd`).
    Host and workers both reported open_pdks `f6eeac7d`. The electrical
    verdicts at the repository pin `c6d73a35` remain unconfirmed.

    **2026-12-29.** The nine provenance corrections (`20261229-180628-39ca034`
    in each experiment) identify the executed PDK separately from the
    submitter. The frozen report now grades 17 of 22 T1 rows met. Item
    `6.analog` is unmet because the November schematic campaigns and the
    December mismatch runs on `d308795d…` do not establish mismatch on the
    delivered receiver `7e3e3bc5…`. The #249 repeat passed the exact
    crossover-count check on the earlier driver using worker models from
    `f6eeac7d`. The `5.analog` gap remains open on the new delivery.
