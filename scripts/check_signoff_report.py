#!/usr/bin/env python3
"""Fresh-render parity check for the T1 signoff manifest.

`manifests/gf180-usb2-phy.json` is this block's `klt signoff --manifest`
block manifest, and `manifests/t1-signoff-report.json` is the rendered
report frozen at the repo's pinned `klt` (see `manifests/README.md`). This
script re-renders the report from the manifest right now and refuses to
let the frozen one rot:

  exit 0   fresh render succeeded (exit 0 or 3 -- both are clean runs,
           see below), equals the committed report semantically, and
           passes the layout-stream and digital LVS input checks.
  exit 1   the render failed, the reports differ, or an evidence check failed.

Exit 3 from `klt signoff --manifest` means "report rendered fine, the
block is not yet at tier T1" -- that is this repo's *expected* state and
NOT a failure of this check. A change in any cited artifact's input
(hash-pin mismatch) flips the affected item to `unmet`/`stale_evidence`
in the fresh render, which then no longer equals the committed report --
exactly the failure this check exists to catch, per issue #78's "CI
re-runs it, so a manifest citing an artifact that has since changed fails
rather than rotting" acceptance criterion. A stale committed report (old
`klt` pin, moved checklist, regenerated evidence) fails the same way:
regenerating the report and updating the manifest move in one change.

Zero dependencies beyond the Python 3 standard library and a working
`klt`: by default the interpreter's own (`python -m klayout_tools.cli`,
see `scripts/klt_resolve.py`), a `klt` on `$PATH` only when klayout_tools
is not importable, or an explicit `--klt <path>`. The fresh render is
additionally version-gated against the repo's klt pin
(`KLT_VERSION` in `scripts/setup-env.sh`): a report rendered by any
other klt fails loudly (issue #431), instead of silently grading with
whatever klt came first on `$PATH`.

Usage:
    python3 scripts/check_signoff_report.py
    python3 scripts/check_signoff_report.py --klt .venv/bin/klt
Exit codes: 0 parity holds, 1 it does not (or the render failed).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from klt_resolve import (
    KltVersionError,
    klt_argv,
    pinned_klt_version,
    require_pinned_klt_version,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = REPO_ROOT / "manifests" / "gf180-usb2-phy.json"
DEFAULT_REPORT = REPO_ROOT / "manifests" / "t1-signoff-report.json"

#: `klt signoff --manifest` uses 3 for "rendered, tier not reached"
#: (docs/cli/signoff.md -- "the command exits 3, and that is the point")
#: and 0 for every T1 item met. 1 is an error.
_ACCEPTED_EXITS = (0, 3)


def _flatten(obj, prefix=""):
    """Yield (path, value) for every scalar leaf, for a readable diff."""
    if isinstance(obj, dict):
        for key in sorted(obj):
            yield from _flatten(obj[key], f"{prefix}.{key}")
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            yield from _flatten(item, f"{prefix}[{i}]")
    else:
        yield prefix, obj


#: Per-section cap on printed divergences: build-stamp drift and graded
#: content are capped *independently* (issue #419), so the `.build.*` leaf
#: paths that sort first can never crowd a graded-content divergence out
#: of the failure output.
_DIFF_LIMIT = 5


def _first_differences(fresh, committed):
    """Return *every* (path, committed, fresh) leaf divergence, sorted by
    path. The caller splits and caps the result per section."""
    fresh_map = dict(_flatten(fresh))
    committed_map = dict(_flatten(committed))
    out = []
    for key in sorted(set(fresh_map) | set(committed_map)):
        f = fresh_map.get(key, "<absent in fresh>")
        c = committed_map.get(key, "<absent in committed>")
        if f != c:
            out.append((key, c, f))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Re-render the T1 signoff manifest and require parity "
        "with the committed report (see manifests/README.md)."
    )
    ap.add_argument(
        "--manifest",
        default=str(DEFAULT_MANIFEST),
        help="block manifest to grade (default: manifests/gf180-usb2-phy.json)",
    )
    ap.add_argument(
        "--report",
        default=str(DEFAULT_REPORT),
        help="committed report to compare against "
        "(default: manifests/t1-signoff-report.json)",
    )
    ap.add_argument(
        "--klt",
        default=None,
        help="klt executable path (default: this interpreter's klt via "
        "`python -m klayout_tools.cli`, falling back to `klt` on $PATH only "
        "if klayout_tools is not importable -- see scripts/klt_resolve.py)",
    )
    args = ap.parse_args()

    manifest_path = Path(args.manifest)
    report_path = Path(args.report)
    if not manifest_path.is_file():
        print(f"FAIL: manifest {manifest_path} does not exist", file=sys.stderr)
        return 1
    if not report_path.is_file():
        print(f"FAIL: committed report {report_path} does not exist", file=sys.stderr)
        return 1

    klt = [args.klt] if args.klt else klt_argv()
    try:
        pinned = pinned_klt_version()
    except KltVersionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    proc = subprocess.run(
        klt + ["signoff", "--manifest", str(manifest_path), "--format", "json"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )

    if proc.returncode not in _ACCEPTED_EXITS:
        # `klt signoff` exit 1 is an error envelope (unreadable evidence,
        # bad manifest, unknown flag), never a graded verdict -- surface it
        # verbatim rather than guessing.
        print(
            f"FAIL: klt signoff exited {proc.returncode} (accepted: "
            f"{list(_ACCEPTED_EXITS)}; exit 3 = 'rendered, tier not "
            "reached' and is NOT a failure of this check):",
            file=sys.stderr,
        )
        for stream_name, stream in (("stdout", proc.stdout), ("stderr", proc.stderr)):
            text = (stream or "").strip()
            if text:
                print(f"  {stream_name}: {text[:2000]}", file=sys.stderr)
        return 1

    try:
        fresh = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        print(
            f"FAIL: klt signoff exited {proc.returncode} but its stdout is "
            f"not valid JSON ({exc}): {proc.stdout[:500]!r}",
            file=sys.stderr,
        )
        return 1

    committed = json.loads(report_path.read_text(encoding="utf-8"))

    # Version gate (issue #431): the fresh render must come from the pinned
    # klt, whatever klt resolved. A dev build on $PATH renders a report that
    # may still parse -- and must fail here, loudly, naming both versions.
    try:
        require_pinned_klt_version(fresh, pinned, "fresh signoff report")
    except KltVersionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    for item in fresh["items"]:
        if item.get("reason") == "layout_stream_mismatch":
            print(
                f"FAIL: {item['tier']} {item['id']}.{item['partition']}: layout_stream_mismatch. "
                "See detail.layout_stream_mismatch.conflicts for the physical citations "
                "that refer to a different layout.",
                file=sys.stderr,
            )
            return 1
        if item["tier"] != "T1" or item["partition"] != "digital":
            continue
        citation = item.get("citation") or {}
        for part in citation.get("parts", [citation]):
            if part.get("kind") == "lvs" and part.get("input_verified") is not True:
                print(
                    f"FAIL: T1 {item['id']}.digital LVS input could not be rehashed: "
                    f"{part['file']}",
                    file=sys.stderr,
                )
                return 1

    diffs = _first_differences(fresh, committed)
    if diffs:
        build_diffs = [d for d in diffs if d[0].startswith(".build.")]
        content_diffs = [d for d in diffs if not d[0].startswith(".build.")]
        print(
            "FAIL: fresh render of the T1 signoff manifest diverges from the "
            "committed report -- regenerate the report in the same change "
            "that moved the manifest/evidence (see manifests/README.md):",
            file=sys.stderr,
        )
        # Issue #419: build-stamp drift and graded content are printed under
        # separate headings, each capped independently, so build-stamp drift
        # (which sorts first) can never hide a graded-content divergence.
        for heading, group in (
            (
                "build stamp differs from the pin (expected when this klt "
                "is not the CI-pinned release; not by itself a content "
                "finding)",
                build_diffs,
            ),
            (
                "graded content diverges (manifest/evidence moved without "
                "regenerating the report)",
                content_diffs,
            ),
        ):
            if not group:
                continue
            shown = group[:_DIFF_LIMIT]
            note = (
                f" -- showing first {len(shown)} of {len(group)}"
                if len(group) > len(shown)
                else f" ({len(group)})"
            )
            print(f"  {heading}{note}:", file=sys.stderr)
            for key, committed_value, fresh_value in shown:
                print(
                    f"    {key}: committed {json.dumps(committed_value)[:160]} "
                    f"-> fresh {json.dumps(fresh_value)[:160]}",
                    file=sys.stderr,
                )
        return 1

    print(
        f"OK: fresh render matches the committed T1 signoff report "
        f"(klt signoff exit {proc.returncode}; "
        f"tier={fresh.get('tier')!r}, "
        f"t1_met={fresh.get('t1_met_count')}/{fresh.get('t1_item_count')} "
        f"item rows, build={fresh.get('build', {}).get('version')})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
