# DR-0008 — New corner-run evidence is stored out of tree; git keeps manifests

- **Status**: Accepted (evidence-storage policy only; no spec row, bound or tolerance changes)
- **Date**: 2026-10-23
- **Raised by**: Builder agent, issue #237
- **Does not change**: the ratified spec, any bound, the full-speed-only,
  device-only, UTMI-boundary scope, or the append-only evidence rule.

## Context

`sim/` carries about 92 MB of tracked run output (raw per-corner logs and
netlist snapshots), and every new campaign adds more. The fleet now has an
artifact store with a broker; operator decision 1.1 (2026-10-22) is that
evidence bytes are private and manifests are public.

## Decision

1. Records minted by `sim/run_corners.py` from this change on store their
   netlist snapshot and per-corner logs through `klt artifact put`. Git gets
   `manifests/artifacts/<experiment>-<record-id>.manifest.json` and the
   Markdown record, which lists each object's name, size and sha256.
2. **Manifest-forward only.** Already-committed evidence is not moved,
   rewritten or deleted; `CLAUDE.md` makes records append-only and this
   decision does not relax that. Manifests are themselves append-only.
3. **Fail closed.** No broker, no `klt artifact put`, a `klt` that writes
   non-`artifact:` uris, or a failed put exits 10 and commits nothing. There is
   no flag to commit the bytes when the broker is down (rejected: it would
   reintroduce the repository growth this decision removes and make the
   evidence location depend on the day's outage).
4. CI checks manifests offline (`scripts/check_artifact_manifests.py check`:
   schema, `artifact:` uris only, no stored object also committed). Hash
   verification against the broker (`klt artifact verify`) runs from a fleet
   worker, not CI.
5. The CI `klt` pin is **not** bumped. It is the signoff/layout build, and
   moving it would re-freeze `manifests/t1-signoff-report.json`. The artifact
   client is a separate install; the writer detects a `klt` that is too old.

## Consequences

- `sim/check_records.py` accepts a manifest in place of committed
  `netlist-snapshots/` and `corners/` files, and treats manifests as
  append-only.
- `verification/records/` and `layout/digital/` are out of this change; they
  can use a documented `klt artifact put` recipe plus the same CI check. A
  follow-up would automate them.
- Live behaviour against a real broker has not been exercised in this change;
  the first real campaign should be confirmed with `klt artifact verify`.

## Amendment A1 — one-time carve-out for one pre-DR-0008 run (2026-11-18)

- **Status**: **Proposed — awaiting ratification.** The operator authorised
  *proposing* this amendment (issue #364 comment, `/fleet:decide` round
  20261118-r16, q103, option (b)); that comment does not ratify it, and the
  Builder agent does not self-ratify. Section 2 above is not edited.
- **Raised by**: Builder agent, issue #364.

**Carve-out.** Decision 2 ("already-committed evidence is not moved, rewritten
or deleted") is relaxed **once, for named runs only**: a run committed before
this decision whose single `corners/<record-id>/` directory exceeds 10 MB may
have its raw logs moved out of the git tree into the artifact store. The only
current beneficiary is `driver-jitter` run `20260817-203915-5a963e7`
(45 logs, 88,786,939 bytes; 95% of the lines are empty ngspice vector-table
rows, defect fixed forward by #347).

**Conditions, all required:**

1. The bytes are stored with `klt artifact put` and
   `manifests/artifacts/driver-jitter-20260817-203915-5a963e7.manifest.json`
   lists each object's name, size and sha256.
2. `klt artifact verify` against the broker succeeds **before** any log leaves
   git (fail closed, per Decision 3). Recorded in the PR for #364: 45 of 45 ok;
   `--local` re-hash of the in-tree logs also 45 of 45 ok; sizes sum to
   88,786,939.
3. The frozen record `sim/driver-jitter/records/20260817-203915-5a963e7.md`
   and its netlist snapshot are **not** edited; the manifest alone satisfies
   `sim/harness/evidence_lint.py`, and the record's sha256 pin in
   `docs/characterization-report.md` is unchanged.
4. `sim/harness/evidence_lint.py` exempts only the *deletion* of exactly those
   45 manifest-named log paths (`ONE_TIME_CARVE_OUTS`); every other
   modification or deletion still fails.

**Not changed:** git history is not rewritten and nothing is force-pushed, so
clone size is unchanged (the blobs remain in history); the saving is about
85 MB per checkout and worktree. Not a general size exemption: adding a run to
`ONE_TIME_CARVE_OUTS` requires a further amendment. The ratified spec, every
bound and the scope are untouched. Disjoint from any forward-only amendment
for `verification/records/`; each uses its own dated section.

## Update 2026-12-26 (issue #375) — the `verification/records/` follow-up, landed and broker-verified

- **Status**: Recorded. Nothing above changes: Decisions 1–5, the
  Consequences and A1 (**Proposed — awaiting ratification**) stand as written.
- **Raised by**: Builder agent, issue #375.

The Consequences deferred `verification/records/` to "a documented
`klt artifact put` recipe plus the same CI check", with a follow-up to
automate it. That has landed (#366) and is now proven on a real record: the
first `post-layout-pvt` record of the #586 regenerated digital layout.

- [**Record**](../../verification/records/post-layout-pvt/records/20261226-045005-830975cc.md)
  (PR #591, commit `e80f0e34`). Minted **forward-only** with the #366
  verification writer, `scripts/store_verification_evidence.py`: the record
  was authored by hand, its staged bytes went to the store through
  `klt artifact put`, and the record and manifest were committed together.
  Its "Stored evidence" section cites this decision and #366. It supersedes
  `20261015-011505-32db02a`, which is kept as written.
- [**Manifest**](../../manifests/artifacts/post-layout-pvt-20261226-045005-830975cc.manifest.json)
  lists seven entries totaling 9,315,772 logical bytes. They reference six
  distinct broker objects because `sta-single.emitted.json` and
  `sta-single.json` share an `artifact:` URI. All seven manifest paths are
  absent from the Git tree at `f7cb4c42`. CI enforces this path boundary
  with `scripts/check_artifact_manifests.py check --tree HEAD`.
- [**Broker result**](https://github.com/2AMLogic/gf180-usb2-phy/issues/375#issuecomment-8102798724)
  from fleet worker `loom-crew-12` on 2026-12-26. With `KLT_ARTIFACT_BROKER`
  set, the worker checked the metadata, fetched the content and verified
  the digest for each entry. The transcript includes all seven digests and
  the reviewed PR head.

  ```
  $ klt artifact verify manifests/artifacts/post-layout-pvt-20261226-045005-830975cc.manifest.json
  manifests/artifacts/post-layout-pvt-20261226-045005-830975cc.manifest.json: ok (0 of 7 failed)
  exit 0
  ```

  Twice, with the same result: host klt `0.10.14.dev14+g05cb9a93fdbc`
  (above; each of the seven entries `ok`) and the repo pin klt `0.9.2`
  (`--format json`: `status: ok`, `entry_count: 7`, `failed_count: 0`). One
  object was also fetched back with `klt artifact get` and matched by a
  local `sha256sum`, so the bytes round-trip rather than only
  self-describe: `usb_utmi_phy_route.spef`, `verified 37b42b6a… 511875 bytes`.
- **Signoff-cited evidence stays in Git.** The writer's `--exclude`
  omitted the `sta-corners.json` path from the manifest. Git retained the
  envelope at the path `manifests/gf180-usb2-phy.json` cited for T1 item
  `5.digital` at minting. The tracked file matches the size and SHA-256 of
  the `sta-corners.emitted.json` broker object (20,201 bytes). Commit
  `ed7246ac` moved the citation to the `20261226-054917-a284deb5` envelope
  the same day. The original file is now uncited and remains tracked under
  Decision 2. At `f7cb4c42`, the cited set under `verification/records/`
  comprised 24 artefacts across nine experiments, all tracked in Git and
  absent by path from the manifests. The cited set stays in Git because
  `klt signoff` at the repo pin (`0.9.2`) cannot resolve or re-hash a
  manifest-backed citation (#412). The upstream fix, `--artifact-manifest`
  (`2AMLogic/klayout-tools#5976`), is newer than the pin; moving the set
  is a separate step, not part of this update. `python3 signoff/check.py`
  and `python3 scripts/check_signoff_report.py` pass with the manifest
  present (fresh render at klt `0.9.2`: 18 of 22 item rows `met`).

**Not changed.** Decisions 1–5 and the append-only rule; no committed
record, artefact, manifest or signoff citation was edited, moved or
deleted, and no earlier record was migrated. `layout/digital/`, the other
deferred tree, still has no writer and is still not admitted by
`scripts/check_artifact_manifests.py`. A1 keeps its status.
