# Statistical claims (T1 item 6) — digital partition: not applicable

<!-- statistical-na: spec_sha256=9f78fcc86e9f778f00508d1af863eeaa3814a7ca79d6e966eaf5587eed305a22 -->

## Current statement (2026-12-29, merged spec) — supersedes the statements of record below

Merging `main` (PR #592, DR-0009 jitter limit) with the DR-0013 entry in §12.1 changes the spec's SHA-256 again. Neither change adds a digital row or a row whose pass/fail depends on a random device parameter. The digital partition still has no statistical row.

## Superseded statement (2026-12-29, DR-0009) — superseded the statements of record below

**Why superseded.** PR #592 (issue #249) ratifies DR-0009 and carries its
limit into `spec/usb2-device-phy.md`: the §8.2 driver-output timing-jitter
row and the note under the §8.2 table now state the limit (±2.0 ns
consecutive, ±1.0 ns paired), the §11 signoff bullet and the §13 reference
note say so, the DR-0009 row of the §12.1 index reads accepted, and the
title's status line records the amendment. That changed the spec's SHA-256
from `2eaa91de…` to `a9a90c1f…`. (2026-12-29: the §8.2 note
also gained the specification's looser whole-source total, TDJ1/TDJ2, as
context; it adds no row and changes no limit.) The binding check
(`verification/check_statistical_na.py`) refuses a pin that no longer
matches, so the statement is re-read and re-pinned here.

**Re-read result.** The statement below still holds. The amended row is the
analog driver-output timing-jitter row of §8.2: an edge-timing quantity of
the driver into a 50 pF load, not an accuracy, offset or matching claim, and
its limit is the USB 2.0 source-jitter value, not a figure derived from
device statistics. Its pass/fail is decided by the deterministic §8.1
corners. No digital row was added and no row whose pass/fail depends on a
random device parameter. The digital partition still has no statistical row.
(The analog statistical rows remain classified by
`spec/decisions/0011-analog-statistical-rows.md`; its classification is
unchanged.)

**Binding (superseded).** The marker then pinned the SHA-256 of the spec as changed by
PR #592. If the spec changes again, this statement must be re-read and
superseded the same way.

## Superseded statement (2026-12-21, pinned to spec_sha256 b2098d51…) — kept as history

DR-0013 adds a proposed decision about the analog single-ended receiver cells
to §12.1. All electrical and digital spec rows are unchanged. The digital
partition still has no statistical row. Its marker is shown as plain text
(`spec_sha256=b2098d51625cc7b8d7d51644b2376abe187036e12a867767bb5cc80cafe8d27a`).

## Superseded statement (2026-12-08, pinned to spec_sha256 2eaa91de…) — kept as history

Its marker is shown as plain text (`spec_sha256=2eaa91de9f1664bc51691144cb713e507fc1ec07dc436d8ea2f1e06d905a300c`) so the checker sees exactly one live marker. Its body follows unchanged.

**Why superseded.** Issue #547 (PR #550) reworded the DR-0003 row of §12.1 of
`spec/usb2-device-phy.md` to the post-ruling state (`PROPOSED — direction
selected, not ratified`; Affects column mirroring the record). That changed the
spec's SHA-256 from `c35a12ba…` to `2eaa91de…`. The binding check
(`verification/check_statistical_na.py`) refuses a pin that no longer matches,
so the statement is re-read and re-pinned here.

**Re-read result.** The statement below still holds. Only the one DR-0003 row
of the §12.1 index changed; §4, §5, §7 and §8.2 are byte-identical. No digital
row was added and no row whose pass/fail depends on a random device parameter.
The digital partition still has no statistical row.

**Binding.** The marker on line 3 pinned the SHA-256 of the spec as changed by
issue #547. If the spec changes again, this statement must be re-read and
superseded the same way.

## Superseded statement (2026-11-18, pinned to spec_sha256 c35a12ba…) — kept as history

Its marker is shown as plain text (`spec_sha256=c35a12ba9f5a83c3b7c7ca0a648395d64a1b4ae66371f4c050206c61f15e1d08`) so the checker sees exactly one live marker. Its body follows unchanged.

**Why superseded.** Issue #381 renumbered the analog-statistical-rows record
from DR-0007 to DR-0011 and added DR-0012 (`spec/decisions/0012-renumber-analog-statistical-rows-record.md`).
That edited §12.1 of `spec/usb2-device-phy.md` (the analog row, a new DR-0012
row, the harness-counter row's cross-reference, and the paragraph under the
table), changing the spec's SHA-256 from `b3477b06…` to `c35a12ba…`. The binding
check (`verification/check_statistical_na.py`) refuses a pin that no longer
matches, so the statement is re-read and re-pinned here.

**Re-read result.** The statement below still holds. Only §12.1 changed (the
index rows above and the prose under the table); §4, §5, §7 and §8.2 are
byte-identical. No digital row was added and no row whose pass/fail depends on
a random device parameter. The digital partition still has no statistical row.
(Analog statistical rows remain classified by
`spec/decisions/0011-analog-statistical-rows.md`, renumbered from DR-0007;
its classification is unchanged.)

**Binding.** The marker on line 3 pinned the SHA-256 of the spec as changed by
issue #381. If the spec changes again, this statement must be re-read and
superseded the same way.

## Superseded statement (2026-11-14, pinned to spec_sha256 b3477b06…) — kept as history

Its marker is shown as plain text (`spec_sha256=b3477b0669fb2d3d802d9a9594baf7f9974055ab35b770b40b4a98dd9cb5f4d9`) so the checker sees exactly one live marker. Its body follows unchanged.

**Why superseded.** Issue #378 completed the §12.1 decision-record index of
`spec/usb2-device-phy.md` from 3 rows to all 11 records on disk, and added a
note below that table recording the DR-0007 double allocation (open as issue
#381) and the new `scripts/check_decision_records.py` gate. That changed the
spec's SHA-256 from `a7f5fd1c…` to `b3477b06…`. The binding check
(`verification/check_statistical_na.py`) correctly refuses a pin that no
longer matches, so the statement is re-read and re-pinned here rather than
the old pin being edited in place.

**Re-read result.** The statement below still holds against the changed spec.
The differences are confined to the §12.1 index and the prose note directly
under it: eight new index rows (DR-0002 … DR-0008, including both records
numbered DR-0007) and that note. No row elsewhere in the spec changed — §4,
§5, §7 and §8.2 are byte-identical — and the eight new rows are pointers to
decision records that already existed in `spec/decisions/`, several of them
explicitly "Proposed" and not in force. They add no digital row, and no row
whose pass/fail depends on a random device parameter. The digital partition
therefore still has no statistical row. (Analog statistical rows remain
classified by `spec/decisions/0007-analog-statistical-rows.md`, which is now
one of the indexed records; its classification is unchanged by being indexed.)

**Binding.** The marker on line 3 now pins the SHA-256 of the spec as changed
by issue #378. If the spec changes again, this statement must be re-read and
superseded the same way.

## Superseded statement (2026-10-30, pinned to spec_sha256 a7f5fd1c…) — kept as history

Its marker is shown as plain text (`spec_sha256=a7f5fd1c62fc17dcc008d45580eea7440b74b58e8fa8d2717c3bee052f2a19e9`) so the checker sees exactly one live marker. Its body follows unchanged.

### (2026-10-30 statement body)

**Why superseded.** DR-0010 (issue #251) added one row to the §12.1
decision-record index of `spec/usb2-device-phy.md`, which changed the spec's
SHA-256 from `2ef22302…` to `a7f5fd1c…`. The binding check
(`verification/check_statistical_na.py`) correctly refuses a pin that no
longer matches, so the statement is re-read and re-pinned here rather than
the old pin being edited in place.

**Re-read result.** The statement below still holds against the changed spec.
The only difference is the new §12.1 index row for DR-0010. That row records
a layout-only grid-snap of the `dplus_pullup` trim resistors; §5's
1.5 kΩ ±5 % value is unchanged and no spec section other than the §12.1 index
changed. It adds no digital row and no row whose pass/fail depends on a
random device parameter. The digital partition therefore still has no
statistical row. (Analog statistical rows remain classified by
`spec/decisions/0007-analog-statistical-rows.md`.)

**Binding.** The marker on line 3 now pins the SHA-256 of the spec as
changed by DR-0010. If the spec changes again, this statement must be re-read
and superseded the same way.

## Superseded statement (2026-10-27, pinned to spec_sha256 2ef22302…) — kept as history

Its marker is shown as plain text (`spec_sha256=2ef223023a76972c5afa853104a7a280521c966cf8c37dd8a3f5d3f390472555`) so the checker sees exactly one live marker. Its body follows unchanged.

### (2026-10-27 statement body)

**Why superseded.** The proposal of DR-0009 (issue #249) added one row to the
§12.1 decision-record index of `spec/usb2-device-phy.md`, which changed the
spec's SHA-256 from `dbe8aac4…` to `2ef22302…`. The binding check
(`verification/check_statistical_na.py`) correctly refuses a pin that no
longer matches, so the statement is re-read and re-pinned here rather than
the old pin being edited in place.

**Re-read result.** The statement below still holds against the changed spec.
The only difference is the new §12.1 index row for DR-0009. That row is a
pointer to a decision record, marked "PROPOSED, not in force"; §8.2 text is
unchanged, and it adds no digital row and no row whose pass/fail depends on a
random device parameter. The digital partition therefore still has no
statistical row. (DR-0009 itself concerns the analog driver-output jitter
row; analog statistical rows remain classified by
`spec/decisions/0007-analog-statistical-rows.md`.)

**Binding.** The marker on line 3 now pins the SHA-256 of the spec as
changed by DR-0009's proposal. If DR-0009 is ratified or the spec otherwise
changes again, this statement must be re-read and superseded the same way.

## Superseded statement (original, pinned to spec_sha256 dbe8aac4…)

The text below is the original statement, kept unchanged apart from its
marker, which is shown as plain text (`spec_sha256=dbe8aac42457097138c4d11d7d6ef21f2f7488d205525a1f021cb738e533e6fd`)
so the checker sees exactly one live marker.

T1 item 6 requires Monte Carlo evidence for "any accuracy, offset, or
matching spec row" and says a block whose spec has no statistical row must
say so explicitly. This file is that statement for the **digital partition**
(`usb_utmi_phy`, `rtl/*.v`; partition boundary in `manifests/README.md`).

**Statement.** The ratified spec (`spec/usb2-device-phy.md`) contains no
digital row whose pass/fail depends on a random device parameter. The digital
rows are functional correctness (cocotb against `rtl/`, 111 tests; see
`verification/records/`), receive bit-sampling versus clock tolerance (a
deterministic parametric sweep, DR-0003), and timing closure (STA over the
§8.1 corners, `verification/records/post-layout-pvt/`). Each is decided by a
deterministic corner or sweep, not a distribution. The statistical rows of
this block are all analog and are classified in
`spec/decisions/0007-analog-statistical-rows.md`.

**Binding.** The marker on line 3 pins the SHA-256 of the spec this statement
was written against. `verification/check_statistical_na.py` recomputes it and
fails when the spec changes, so a spec change that adds a digital statistical
row cannot leave this statement silently stale: whoever changes the spec must
re-read this file and re-pin it (a new record that says why; this file is not
edited to hide history — supersede it by a new dated statement).

**Grader form.** `klt signoff` grades this outcome from two hash-bound JSON
documents in `verification/statistical-na/`: `spec-rows.json` (the digital
rows of the ratified spec) and `na-statement.json` (one entry per row saying
why it is not statistical). They are the machine-readable form of the
statement above. As of 2026-11-05 `manifests/gf180-usb2-phy.json` cites them
as `6.digital` and `klt` 0.8.0 (the CI pin) renders `not_applicable`
(issue #189; the earlier `invalid_evidence` rendering was under the
pre-0.8.0 pin `e8ca621`, and the citation was held until the pin moved).

```json
"6.digital": {"not_applicable": {
  "spec":      {"file": "verification/statistical-na/spec-rows.json",
                "content_hash": "sha256:d91aac2a449eeaf6cba822e63931a5a409b7839734c8b61ce15f117622ce7388"},
  "statement": {"file": "verification/statistical-na/na-statement.json",
                "content_hash": "sha256:f4caf405678cb28a39ef0b828216c49a78adedca39d4edd0fc0800ea2b495ebc"}}}
```
