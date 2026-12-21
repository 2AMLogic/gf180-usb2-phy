#!/usr/bin/env python3
"""Stored-evidence manifests: offline schema guard (issue #237).

New corner-run evidence no longer lands in git. Its bytes go to the fleet
artifact store through ``klt artifact put`` (``sim/harness/evidence_store.py``)
and git keeps a **manifest** per run under
``manifests/artifacts/<bench>-<run-id>.manifest.json`` plus the run's Markdown
record under ``sim/<bench>/records/``. Evidence bytes are private; manifests
are public (operator decision 1.1, 2026-10-22).

    check_artifact_manifests.py check --tree REV

Reads every manifest committed in ``REV`` (blob contents via git, so a sparse
working tree does not matter) and fails if one is malformed: wrong schema, an
unknown or missing field, a ``uri`` that is not the logical ``artifact:<key>``
(an ``s3`` bucket uri or any other scheme is refused), a key that does not end
in the entry's sha256, a ``name`` that is not a canonical path under one of
this repo's evidence roots (:data:`EVIDENCE_ROOTS`), or a duplicate name. It
also fails if any entry's ``name`` is a tracked path in ``REV``: the point of a
manifest is that the bytes are *not* committed, so a blob beside its own
manifest is the fallback this repo forbids.

The schema rules themselves (:func:`manifest_problems` and the constants it
reads) live in ``sim/harness/evidence_store.py``, which applies them to what
``klt artifact put`` wrote; this script imports them so the lint and the writer
can never disagree (issue #528). Only the git-tree inspection and the
no-committed-blob check live here.

``check`` is offline: it never contacts the broker, so CI needs none, and it
says so. Schema-valid is not hash-verified; hash verification is
``klt artifact verify <manifest>`` from a fleet worker with
``$KLT_ARTIFACT_BROKER`` set.

Exit codes: 0 ok; 1 a manifest is invalid or names a committed blob; 2 usage
or git error.

Stdlib only; needs ``git`` on PATH.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "sim" / "harness"))

from evidence_store import (  # noqa: E402  (needs the path insert above)
    ENV_BROKER,
    EVIDENCE_ROOTS,
    KIND,
    OPTIONAL,
    PRODUCER_FIELDS,
    REQUIRED,
    SCHEMA_VERSION,
    SHA256_RE,
    URI_RE,
    canonical_name,
    entry_problems,
    manifest_problems,
    repo_from_key,
    uri_key,
)

MANIFEST_DIR = "manifests/artifacts/"
MANIFEST_RE = re.compile(r"^manifests/artifacts/[A-Za-z0-9][A-Za-z0-9._-]*\.manifest\.json$")
DIR_FILES_ALLOWED = {"manifests/artifacts/README.md"}

EXIT_OK, EXIT_INVALID, EXIT_ERROR = 0, 1, 2


class ToolError(Exception):
    """Git failure: exit 2, fail closed."""


# --------------------------------------------------------------------------
# check: committed manifests in a tree
# --------------------------------------------------------------------------


def git(repo: str, *args: str) -> bytes:
    try:
        p = subprocess.run(["git", "-C", repo, *args], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, check=False,
                           env={**os.environ, "GIT_NO_LAZY_FETCH": "1"})
    except OSError as exc:
        raise ToolError(f"cannot run git: {exc}") from exc
    if p.returncode != 0:
        raise ToolError(f"git {' '.join(args)} failed: "
                        f"{p.stderr.decode('utf-8', 'replace').strip()}")
    return p.stdout


def tracked_paths(repo: str, tree: str) -> dict[str, tuple[str, str]]:
    """``{path: (mode, type)}`` of every entry in ``tree`` (recursive)."""
    out = {}
    for rec in git(repo, "ls-tree", "-r", "-z", tree).split(b"\0"):
        if not rec:
            continue
        meta, _, name = rec.partition(b"\t")
        mode, typ, _ = meta.decode().split(" ")
        out[name.decode("utf-8", "surrogateescape")] = (mode, typ)
    return out


def check(repo: str, rev: str) -> int:
    if rev.startswith("-"):
        raise ToolError(f"invalid revision {rev!r}")
    tree = git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options",
               f"{rev}^{{tree}}").decode().strip()
    if not tree:
        raise ToolError(f"revision {rev!r} is unavailable")
    paths = tracked_paths(repo, tree)
    errors: list[str] = []
    manifests = 0
    entries = 0
    for path in sorted(p for p in paths if p.startswith(MANIFEST_DIR)):
        mode, typ = paths[path]
        if path in DIR_FILES_ALLOWED:
            continue
        if not MANIFEST_RE.match(path) or typ != "blob" or mode == "120000":
            errors.append(f"{path}: only <bench>-<run-id>.manifest.json files (and "
                          "README.md) belong in manifests/artifacts/")
            continue
        try:
            manifest = json.loads(git(repo, "show", f"{tree}:{path}").decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            errors.append(f"{path}: not valid JSON: {exc}")
            continue
        problems = manifest_problems(manifest)
        errors += [f"{path}: {p}" for p in problems]
        if problems:
            continue
        manifests += 1
        for entry in manifest["entries"]:
            entries += 1
            if entry["name"] in paths:
                errors.append(
                    f"{path}: {entry['name']} is committed in the tree; stored "
                    "evidence bytes must not also be committed (no blob fallback)")
    if errors:
        print(f"FAIL: {len(errors)} stored-evidence manifest problem(s) in {rev}:",
              file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        return EXIT_INVALID
    print(f"OK: {manifests} manifest(s), {entries} entr{'y' if entries == 1 else 'ies'} "
          f"in {MANIFEST_DIR} of {rev}: schema valid, no stored bytes committed. "
          "Bytes NOT hash-verified here (no broker contact); run "
          f"`klt artifact verify <manifest>` with ${ENV_BROKER} set.")
    return EXIT_OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="schema + no-committed-blob guard for a tree")
    c.add_argument("--tree", required=True, help="commit or tree (e.g. HEAD)")
    c.add_argument("--repo", default=".", help="repository path (default .)")
    args = ap.parse_args(argv)
    try:
        return check(args.repo, args.tree)
    except ToolError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
