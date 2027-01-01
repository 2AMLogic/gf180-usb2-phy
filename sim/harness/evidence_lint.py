#!/usr/bin/env python3
"""Format checker for the append-only evidence records under ``sim/``.

``sim/README.md`` is the authoritative convention for evidence records; this
module is its enforcement. It is deliberately independent of the code that
*writes* records (``sim/harness/report.py``) -- a checker that shared the
producer's rendering helpers could not notice the producer drifting away from
the ratified format.

    python3 sim/check_records.py                     # check the whole repo
    python3 sim/check_records.py --require-append-only

Run via ``sim/check_records.py``, which ``package.json``'s ``lint`` script
invokes as its third step (after the ``verification/`` evidence checks), so
``npm run lint`` -- and therefore ``check:ci`` / ``check:all``, which both
chain it -- exercises this checker too. See
``sim/tests/test_evidence_lint.py`` for this module's own self-test
(the fourth ``lint`` step), which mirrors
``verification/test_check_records.py``.

What is checked, per ``sim/<slug>/records/<record-id>.md``:

- the nine required fields from ``sim/README.md`` are present and non-empty;
- the filename is a well-formed ``<YYYYMMDD>-<HHMMSS>-<short-sha>`` and the
  **Record ID** field repeats it exactly;
- ``netlist-snapshots/<record-id>.spice`` and ``corners/<record-id>/`` exist,
  the latter holding at least one log. A record whose bytes were stored through
  the artifact store (issue #237) has a committed manifest,
  ``manifests/artifacts/<slug>-<record-id>.manifest.json``, instead of those
  files: the manifest's entry ``name``s (``sim/<slug>/netlist-snapshots/...``,
  ``sim/<slug>/corners/<record-id>/...``) then satisfy this check and the
  corner-id grammar below, without the bytes being in the tree;
- every ``corners/<record-id>/<corner-id>.log`` name parses under the
  corner-id grammar documented in ``sim/README.md`` (see ``parse_corner_id``);
- a **Supersedes** value that is not a "(none)" form names a record that
  exists in the same experiment directory;
- a record that is the *current head* of its supersession chain (nothing
  else in the experiment names it in a **Supersedes** field) carries at
  least as many ``corners/<record-id>/*.log`` files as the predecessor its
  own **Supersedes** field names -- a head record with fewer raw logs than
  the evidence it supersedes is not hand-checkable on its own terms, even
  though the directory itself is non-empty. A record that has since been
  superseded by a later head is not re-checked against this rule: once a
  fresh head exists, that is where a reader is directed for current,
  self-supporting evidence, and evidence is append-only (a defect in an
  already-committed, already-superseded record is fixed by minting a new
  head, not by editing the old one);
- nothing under ``records/``, ``netlist-snapshots/`` or ``corners/`` (nor any
  ``manifests/artifacts/*.manifest.json``) has been modified or deleted
  relative to the merge base -- evidence is append-only.

What is deliberately *not* checked: the prose inside a field (a record is a
human/agent-written argument, not a form), and files under ``corners/<id>/``
that are not ``*.log`` (the layout in ``sim/README.md`` names the logs; it
does not forbid a future sidecar artefact, and a checker that guessed here
would block legitimate evidence).

--- Shared core ---------------------------------------------------------

The record-id grammar, the ``- **Field**: value`` top-level block parser, and
the git merge-base / diff-name-status plumbing are imported from
``verification/check_records.py`` rather than re-implemented here (see issue
#16 -- the two evidence-record linters used to carry independent copies of
that logic and had begun to drift). Only the pieces genuinely specific to the
``sim/`` convention -- the corner-id grammar, the netlist-snapshot/corner-log
existence checks, and the log-count-vs-predecessor check -- live in this
file.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from verification.check_records import (  # noqa: E402
    RECORD_ID_RE,
    _git,
    git_diff_name_status,
    parse_fields,
    resolve_base_sha,
)

import datetime as _dt  # noqa: E402

from harness import evidence_store, port_lint  # noqa: E402

# Layout constants -- kept in step with sim/harness/report.py, which writes
# into these directories, and with the layout diagram in sim/README.md.
RECORDS_DIR = "records"
SNAPSHOT_DIR = "netlist-snapshots"
CORNERS_DIR = "corners"

RECORD_SUFFIX = ".md"
SNAPSHOT_SUFFIX = ".spice"
LOG_SUFFIX = ".log"

#: The nine fields of the summary record format, in ``sim/README.md`` order.
REQUIRED_FIELDS: tuple[str, ...] = (
    "Record ID",
    "Claim",
    "Netlist provenance",
    "Corner matrix run",
    "Statistical convention",
    "Result",
    "Links",
    "Timestamp / author",
    "Supersedes",
)

#: The same shape as ``RECORD_ID_RE``, found inside free text (used to read a
#: Supersedes value, which is prose here rather than a clean JSON field).
RECORD_ID_IN_TEXT_RE = re.compile(r"\d{8}-\d{6}-[0-9a-f]{7,40}")

#: Values that mean "this record supersedes nothing".
_NO_SUPERSESSION_RE = re.compile(r"^\(?\s*(none|n/?a)\b", re.IGNORECASE)

# --- corner-id grammar (sim/README.md) --------------------------------------
#
# `<process>_<temp>c_<supply>`, split on the *last two* underscores so the
# process field may itself carry a device-family prefix (`bjt_ff`,
# `res_typical`). The process vocabulary is deliberately open: gf180mcu names
# a model section per device family, so a device-level testbench selects
# `typical` / `bjt_ff` / `res_ss` rather than one of the harness's five MOS
# corner names.
_PROCESS_TOKEN_RE = re.compile(r"^[a-z][a-z0-9]*$")
#: Signed junction temperature in degrees C: `-40c`, `27c`, `125c`.
_TEMP_RE = re.compile(r"^-?\d+(?:\.\d+)?c$")
#: `2.97v`, or `nwell2p97v` when the swept rail needs naming (`p` stands in
#: for the decimal point so the field stays a single underscore-free token).
_SUPPLY_RE = re.compile(r"^(?P<node>[a-z]+)?(?P<volts>\d+(?:[.p]\d+)?)v$")
#: A testbench with no supply rail to sweep (device testbenches drive the DUT
#: from an ideal source). The record's Corner matrix run field must say why.
NO_SUPPLY = "nosupply"

#: Stored-evidence manifests (issue #237): ``<slug>-<record-id>.manifest.json``.
MANIFEST_DIR = "manifests/artifacts"
MANIFEST_PATH_RE = re.compile(
    r"^manifests/artifacts/(?P<slug>[A-Za-z0-9][A-Za-z0-9._-]*)-"
    r"(?P<rid>\d{8}-\d{6}-[0-9a-f]{7,40})\.manifest\.json$"
)

#: The evidence root whose manifests this linter reads. The other
#: :data:`evidence_store.EVIDENCE_ROOTS` member (``verification/records/``) has
#: its own record tree and writer (``scripts/store_verification_evidence.py``),
#: so a manifest naming only that root backs no ``sim/`` record (issue #543).
SIM_EVIDENCE_ROOT = "sim/"
FOREIGN_EVIDENCE_ROOTS = tuple(r for r in evidence_store.EVIDENCE_ROOTS if r != SIM_EVIDENCE_ROOT)

#: ``sim/<slug>/<evidence-dir>/<rest>``.
EVIDENCE_PATH_RE = re.compile(
    r"^sim/(?P<slug>[^/]+)/(?P<kind>%s)/(?P<rest>.+)$"
    % "|".join(re.escape(d) for d in (RECORDS_DIR, SNAPSHOT_DIR, CORNERS_DIR))
)


@dataclass(frozen=True)
class Problem:
    """One failure, reported as ``<path>: <message>``."""

    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}" if self.path else self.message


@dataclass
class Experiment:
    """The evidence tree of one ``sim/<slug>/`` experiment directory."""

    slug: str
    records: dict = field(default_factory=dict)      # record-id -> repo path
    snapshots: dict = field(default_factory=dict)    # record-id -> repo path
    corner_files: dict = field(default_factory=dict)  # record-id -> [basename]
    strays: list = field(default_factory=list)       # [Problem]
    #: record-id -> manifest entry names (stored, not committed, evidence)
    stored: dict = field(default_factory=dict)


@dataclass
class RecordCheck:
    """What the one read of a record yields.

    ``check_experiments`` holds one of these per record until every record of
    the experiment has been read: only then is it known which records are
    heads, and so which ones the log-count-vs-predecessor rule applies to.
    """

    problems: list = field(default_factory=list)
    #: The record this one's **Supersedes** field validly names, if any.
    predecessor: str | None = None
    #: ``corners/<record-id>/*.log`` files, committed plus manifest-backed.
    log_count: int = 0


# --- parsing ----------------------------------------------------------------


def validate_record_id(record_id: str) -> str | None:
    """``None`` if ``record_id`` is well formed, else why it is not."""
    match = RECORD_ID_RE.match(record_id)
    if not match:
        return (
            f"{record_id!r} is not a <YYYYMMDD>-<HHMMSS>-<short-git-sha> record id"
        )
    try:
        _dt.datetime.strptime(match.group("date") + match.group("time"), "%Y%m%d%H%M%S")
    except ValueError:
        return f"{record_id!r} carries an impossible date/time"
    return None


def parse_corner_id(corner_id: str) -> str | None:
    """``None`` if ``corner_id`` parses, else why it does not.

    The grammar is the one documented in ``sim/README.md``::

        <corner-id> ::= <process> "_" <temp> "c" "_" <supply>
        <process>   ::= token ("_" token)*        # tt, ss, bjt_ff, res_typical
        <temp>      ::= "-"? digits ("." digits)? # -40c, 27c, 125c
        <supply>    ::= "nosupply" | node? volts "v"   # 2.97v, nwell2p97v

    Splitting on the *last two* underscores is what lets the process field
    carry a device-family prefix; neither temp nor supply may contain one.
    """
    parts = corner_id.split("_")
    if len(parts) < 3:
        return (
            f"{corner_id!r} does not parse as <process>_<temp>c_<supply> "
            "(see the corner-id grammar in sim/README.md)"
        )
    process, temp, supply = parts[:-2], parts[-2], parts[-1]
    if not all(_PROCESS_TOKEN_RE.match(token) for token in process):
        return (
            f"{corner_id!r}: process field {'_'.join(process)!r} is not one or more "
            "lowercase alphanumeric tokens (tt, ss, bjt_ff, res_typical, ...)"
        )
    if not _TEMP_RE.match(temp):
        return (
            f"{corner_id!r}: temperature field {temp!r} is not a signed number "
            "followed by 'c' (-40c, 27c, 125c)"
        )
    if supply != NO_SUPPLY and not _SUPPLY_RE.match(supply):
        return (
            f"{corner_id!r}: supply field {supply!r} is neither <volts>v / "
            f"<node><volts>v (2.97v, nwell2p97v) nor the literal {NO_SUPPLY!r}"
        )
    return None


# --- collection -------------------------------------------------------------


def collect_experiments(paths, stored=None) -> dict:
    """Group repo-relative paths into per-experiment evidence trees.

    ``stored`` maps ``(slug, record-id)`` to the entry names of that run's
    stored-evidence manifest (see :func:`load_stored_manifests`).
    """
    experiments: dict = {}
    for (slug, record_id), names in sorted((stored or {}).items()):
        experiments.setdefault(slug, Experiment(slug)).stored[record_id] = names
    for path in sorted(paths):
        match = EVIDENCE_PATH_RE.match(path)
        if not match:
            continue
        experiment = experiments.setdefault(
            match.group("slug"), Experiment(match.group("slug"))
        )
        kind, rest = match.group("kind"), match.group("rest")
        if kind == RECORDS_DIR:
            if "/" in rest:
                experiment.strays.append(
                    Problem(path, f"{RECORDS_DIR}/ holds one flat <record-id>.md per run")
                )
            elif rest.endswith(RECORD_SUFFIX):
                experiment.records[rest[: -len(RECORD_SUFFIX)]] = path
        elif kind == SNAPSHOT_DIR:
            if "/" in rest:
                experiment.strays.append(
                    Problem(
                        path,
                        f"{SNAPSHOT_DIR}/ holds one flat <record-id>{SNAPSHOT_SUFFIX} per run",
                    )
                )
            elif rest.endswith(SNAPSHOT_SUFFIX):
                experiment.snapshots[rest[: -len(SNAPSHOT_SUFFIX)]] = path
        else:
            parts = rest.split("/")
            if len(parts) != 2:
                experiment.strays.append(
                    Problem(
                        path,
                        f"{CORNERS_DIR}/ holds one <record-id>/ directory of logs per run",
                    )
                )
            else:
                experiment.corner_files.setdefault(parts[0], []).append(parts[1])
    return experiments


def list_evidence_paths(root: Path) -> tuple[list, str]:
    """Repo-relative evidence paths, plus a one-word description of the source.

    Tracked files only (``git ls-files``, excluding ``.loom/`` and
    ``.claude/`` worktree/agent scratch paths -- see the pathspecs below) so
    generated or ignored artefacts are never linted. Falls back to a
    filesystem walk outside a git checkout.
    """
    completed = _git(
        root,
        "ls-files",
        "-z",
        "--",
        "sim",
        ":!:.loom/**",
        ":!:.claude/**",
    )
    if completed is not None and completed.returncode == 0:
        paths = [p for p in completed.stdout.split("\0") if p]
        return paths, "tracked files"
    sim_dir = root / "sim"
    paths = [
        str(p.relative_to(root)).replace(os.sep, "/")
        for p in sorted(sim_dir.rglob("*"))
        if p.is_file()
    ]
    return paths, "filesystem walk (not a git checkout)"


def _evidence_root(name) -> str | None:
    """The :data:`evidence_store.EVIDENCE_ROOTS` member ``name`` sits under.

    ``None`` for a name under none of them (which
    ``scripts/check_artifact_manifests.py`` refuses) or not a string at all.
    """
    if not isinstance(name, str):
        return None
    return next((root for root in evidence_store.EVIDENCE_ROOTS if name.startswith(root)), None)


def load_stored_manifests(root: Path) -> tuple[dict, list]:
    """``({(slug, record-id): [entry names]}, problems)`` for every tracked
    ``manifests/artifacts/<slug>-<record-id>.manifest.json`` that backs a
    ``sim/`` record.

    Only the names are read here; schema validation is
    ``scripts/check_artifact_manifests.py``'s job. An unreadable manifest is
    reported so a record cannot lean on one. A manifest whose entries all sit
    under another evidence root (``verification/records/``) backs a record in
    that tree, not a ``sim/`` one, and is not loaded (issue #543); one that
    mixes ``sim/`` names with such entries is reported the same way as an
    unreadable one.
    """
    completed = _git(root, "ls-files", "-z", "--", MANIFEST_DIR)
    if completed is not None and completed.returncode == 0:
        paths = [p for p in completed.stdout.split("\0") if p]
    else:
        paths = [
            str(p.relative_to(root)).replace(os.sep, "/")
            for p in sorted((root / MANIFEST_DIR).glob("*.manifest.json"))
        ]
    stored: dict = {}
    problems: list = []
    for path in sorted(paths):
        match = MANIFEST_PATH_RE.match(path)
        if not match:
            continue
        try:
            data = json.loads((root / path).read_text(encoding="utf-8"))
            names = [e["name"] for e in data["entries"]]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problems.append(Problem(path, f"unreadable stored-evidence manifest: {exc}"))
            continue
        roots = {_evidence_root(name) for name in names}
        if names and roots <= set(FOREIGN_EVIDENCE_ROOTS):
            continue
        if SIM_EVIDENCE_ROOT in roots and roots & set(FOREIGN_EVIDENCE_ROOTS):
            problems.append(
                Problem(
                    path,
                    f"mixed evidence roots {sorted(roots - {None})}: a manifest backing a "
                    f"{SIM_EVIDENCE_ROOT} record names only {SIM_EVIDENCE_ROOT} entries",
                )
            )
            continue
        stored[(match.group("slug"), match.group("rid"))] = names
    return stored, problems


# --- record checks ----------------------------------------------------------


def _corner_basenames(experiment: Experiment, record_id: str) -> list:
    """Log basenames of ``corners/<record-id>/``: committed files plus the
    entries of the run's stored-evidence manifest."""
    names = list(experiment.corner_files.get(record_id, []))
    prefix = f"sim/{experiment.slug}/{CORNERS_DIR}/{record_id}/"
    for stored in experiment.stored.get(record_id, []):
        if stored.startswith(prefix) and "/" not in stored[len(prefix):]:
            names.append(stored[len(prefix):])
    return names


def check_record(root: Path, experiment: Experiment, record_id: str) -> RecordCheck:
    """Every problem with one ``records/<record-id>.md`` and its siblings,
    from a single read of the record.

    The log-count-vs-predecessor rule is not applied here: whether this record
    is a head depends on every other record of the experiment, so
    ``check_experiments`` applies it from the returned ``predecessor`` and
    ``log_count``. An unreadable record still reports its log count (it can be
    another record's predecessor) but names no predecessor of its own.
    """
    path = experiment.records[record_id]
    names = _corner_basenames(experiment, record_id)
    logs = [name for name in names if name.endswith(LOG_SUFFIX)]
    check = RecordCheck(log_count=len(logs))
    problems = check.problems

    reason = validate_record_id(record_id)
    if reason:
        problems.append(Problem(path, f"filename: {reason}"))

    try:
        text = (root / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        problems.append(Problem(path, f"unreadable: {exc}"))
        return check

    fields, duplicates = parse_fields(text)
    for name in duplicates:
        problems.append(Problem(path, f"field **{name}** appears more than once"))
    for name in REQUIRED_FIELDS:
        found = fields.get(name)
        if found is None:
            problems.append(
                Problem(path, f"missing required field **{name}** (see sim/README.md)")
            )
        elif not found.value:
            problems.append(
                Problem(path, f"required field **{name}** is empty (line {found.line})")
            )

    declared = fields.get("Record ID")
    if declared is not None and declared.value and declared.value != record_id:
        problems.append(
            Problem(
                path,
                f"**Record ID** is {declared.value!r} but the filename says {record_id!r}",
            )
        )

    supersedes = fields.get("Supersedes")
    if supersedes is not None and supersedes.value:
        supersedes_problems, check.predecessor = _check_supersedes(
            path, experiment, record_id, supersedes.value
        )
        problems += supersedes_problems

    stored_names = experiment.stored.get(record_id, [])
    snapshot_name = f"sim/{experiment.slug}/{SNAPSHOT_DIR}/{record_id}{SNAPSHOT_SUFFIX}"
    if record_id not in experiment.snapshots and snapshot_name not in stored_names:
        problems.append(
            Problem(
                path,
                f"no frozen netlist at sim/{experiment.slug}/{SNAPSHOT_DIR}/"
                f"{record_id}{SNAPSHOT_SUFFIX}",
            )
        )

    corner_dir = f"sim/{experiment.slug}/{CORNERS_DIR}/{record_id}/"
    if not names:
        problems.append(Problem(path, f"no raw per-corner logs at {corner_dir}"))
    elif not logs:
        problems.append(
            Problem(path, f"{corner_dir} holds no <corner-id>{LOG_SUFFIX} file")
        )
    for name in sorted(logs):
        reason = parse_corner_id(name[: -len(LOG_SUFFIX)])
        if reason:
            problems.append(Problem(corner_dir + name, reason))

    return check


def _check_supersedes(
    path: str, experiment: Experiment, record_id: str, value: str
) -> tuple[list, str | None]:
    """``(problems, predecessor)`` for one non-empty **Supersedes** value.

    Every reference that is not another record of this experiment is
    reported. ``predecessor`` is the first reference that is one, else
    ``None`` (a "(none)" form, prose with no record-id, or nothing but invalid
    references). This is the only reading of the field: the diagnostics and
    the head selection in ``check_experiments`` both come from it.
    """
    if _NO_SUPERSESSION_RE.match(value):
        return [], None
    referenced = RECORD_ID_IN_TEXT_RE.findall(value)
    if not referenced:
        return [
            Problem(
                path,
                "**Supersedes** names no <record-id>; say '(none)' when this "
                "record supersedes nothing",
            )
        ], None
    problems = []
    predecessor = None
    for other in referenced:
        if other == record_id:
            problems.append(Problem(path, "**Supersedes** points at this record itself"))
        elif other not in experiment.records:
            problems.append(
                Problem(
                    path,
                    f"**Supersedes** names {other}, which has no record at "
                    f"sim/{experiment.slug}/{RECORDS_DIR}/{other}{RECORD_SUFFIX}",
                )
            )
        elif predecessor is None:
            predecessor = other
    return problems, predecessor


def check_experiments(root: Path, experiments: dict) -> list:
    """Every problem across every experiment, in a stable order."""
    problems: list = []
    for slug in sorted(experiments):
        experiment = experiments[slug]
        problems += experiment.strays
        # One read per record. A record named as some other record's
        # predecessor is no longer the head of its supersession chain, so
        # the heads are only known once every record has been read.
        checks = {
            record_id: check_record(root, experiment, record_id)
            for record_id in sorted(experiment.records)
        }
        superseded_ids = {check.predecessor for check in checks.values()}
        for record_id, check in checks.items():
            problems += check.problems
            if check.predecessor is None or record_id in superseded_ids:
                continue
            predecessor_log_count = checks[check.predecessor].log_count
            if check.log_count < predecessor_log_count:
                problems.append(
                    Problem(
                        experiment.records[record_id],
                        f"sim/{experiment.slug}/{CORNERS_DIR}/{record_id}/ holds "
                        f"{check.log_count} log(s), fewer than its "
                        f"Supersedes predecessor {check.predecessor} "
                        f"({predecessor_log_count} log(s)) -- the current head "
                        "of a supersession chain must carry at least as many "
                        "raw per-corner logs as the record it supersedes, so it "
                        "stays hand-checkable on its own (sim/README.md); mint "
                        "a fresh record with the missing logs rather than "
                        "editing this one (evidence is append-only)",
                    )
                )
        # Orphans: evidence with no record is evidence nobody can cite.
        for record_id in sorted(experiment.snapshots):
            if record_id not in experiment.records:
                problems.append(
                    Problem(
                        experiment.snapshots[record_id],
                        f"orphan: no summary record at sim/{slug}/{RECORDS_DIR}/"
                        f"{record_id}{RECORD_SUFFIX}",
                    )
                )
        for record_id in sorted(experiment.stored):
            if record_id not in experiment.records:
                problems.append(
                    Problem(
                        f"{MANIFEST_DIR}/{slug}-{record_id}.manifest.json",
                        f"orphan: no summary record at sim/{slug}/{RECORDS_DIR}/"
                        f"{record_id}{RECORD_SUFFIX}",
                    )
                )
        for record_id in sorted(experiment.corner_files):
            if record_id not in experiment.records:
                problems.append(
                    Problem(
                        f"sim/{slug}/{CORNERS_DIR}/{record_id}/",
                        f"orphan: no summary record at sim/{slug}/{RECORDS_DIR}/"
                        f"{record_id}{RECORD_SUFFIX}",
                    )
                )
    return problems


# --- append-only check ------------------------------------------------------


def default_base_ref() -> str:
    """The ref a PR is diffed against: the PR base branch, else origin/main."""
    base = os.environ.get("GITHUB_BASE_REF", "").strip()
    return f"origin/{base}" if base else "origin/main"


def check_append_only(root: Path, base_ref: str) -> tuple[list, str | None]:
    """Evidence modified or deleted since the merge base with ``base_ref``.

    Returns ``(problems, skip_reason)``; ``skip_reason`` is set when the check
    could not run at all (no git, no such ref, unrelated histories) so the
    caller can decide between SKIP and failing.

    The comparison is merge-base vs the *working tree*, not vs ``base_ref``
    itself: unrelated commits landing on main after this branch's point must
    not read as this branch modifying evidence, and an uncommitted edit to a
    committed record is exactly the mistake this check exists to catch.
    """
    base_sha, skip_reason = resolve_base_sha(root, base_ref)
    if skip_reason is not None:
        return [], skip_reason

    # --no-renames so a rename surfaces as delete+add and trips the D filter;
    # git's rename detection would otherwise hide it behind an R status.
    diff_text = git_diff_name_status(
        root, base_sha, "sim", "--no-renames", "--diff-filter=MD"
    )
    if diff_text is None:
        return [], "git diff against the merge base failed"
    manifest_diff = git_diff_name_status(
        root, base_sha, MANIFEST_DIR, "--no-renames", "--diff-filter=MD"
    )
    if manifest_diff is None:
        return [], "git diff against the merge base failed"

    verb = {"M": "modified", "D": "deleted"}
    problems = []
    for line in diff_text.splitlines():
        status, _, path = line.partition("\t")
        path = path.strip()
        if not path or not EVIDENCE_PATH_RE.match(path):
            continue
        problems.append(
            Problem(
                path,
                f"{verb.get(status[:1], status)} since {base_sha[:7]} -- sim/ evidence "
                "is append-only: mint a new <record-id> and reference the old one "
                "via **Supersedes** (sim/README.md)",
            )
        )
    for line in manifest_diff.splitlines():
        status, _, path = line.partition("\t")
        path = path.strip()
        if not MANIFEST_PATH_RE.match(path):
            continue
        problems.append(
            Problem(
                path,
                f"{verb.get(status[:1], status)} since {base_sha[:7]} -- stored-evidence "
                "manifests are append-only: mint a new run and point back via "
                "**Supersedes** (sim/README.md)",
            )
        )
    return problems, None


# --- CLI --------------------------------------------------------------------


def default_root() -> Path:
    return Path(__file__).resolve().parents[2]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="check_records.py",
        description="Check sim/ evidence records against sim/README.md.",
    )
    parser.add_argument(
        "--root", default=None, help="repo root to check (default: this checkout)"
    )
    parser.add_argument(
        "--base-ref",
        default=None,
        help="ref the append-only check diffs against (default: $GITHUB_BASE_REF, "
        "else origin/main)",
    )
    parser.add_argument(
        "--require-append-only",
        action="store_true",
        help="fail, instead of skipping, when the append-only check cannot run",
    )
    parser.add_argument(
        "--quiet", action="store_true", help="do not list the records that were checked"
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve() if args.root else default_root()
    paths, source = list_evidence_paths(root)
    stored, manifest_problems = load_stored_manifests(root)
    experiments = collect_experiments(paths, stored)
    record_count = sum(len(e.records) for e in experiments.values())
    print(
        f"{record_count} record(s) across {len(experiments)} experiment(s) "
        f"[{source}]"
    )
    if not args.quiet:
        for slug in sorted(experiments):
            for record_id in sorted(experiments[slug].records):
                print(f"  {experiments[slug].records[record_id]}")

    problems = manifest_problems + check_experiments(root, experiments)
    problems += [Problem("", m) for m in port_lint.check_repo(root)]

    base_ref = args.base_ref or default_base_ref()
    append_only_problems, skip_reason = check_append_only(root, base_ref)
    if skip_reason is None:
        if not append_only_problems:
            print(f"append-only: clean against the merge base with {base_ref}")
    elif args.require_append_only:
        problems.append(
            Problem("", f"append-only check could not run: {skip_reason}")
        )
    else:
        print(f"SKIP: append-only check -- {skip_reason}")
    problems += append_only_problems

    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
