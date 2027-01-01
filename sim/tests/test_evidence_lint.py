#!/usr/bin/env python3
"""Unit tests for the evidence-record linter (``sim/harness/evidence_lint.py``).

    python3 -m unittest discover -s sim/tests -v

Companion to ``test_harness.py`` in this directory (same in-process,
no-PDK-required style) and to ``verification/test_check_records.py``
(same intent -- one executable negative case per violation class the
linter's docstring names -- applied here to the sibling ``sim/`` checker,
which previously had none). See issue that filed this: the corner-id-grammar
and log-count-vs-predecessor paths were entirely unexercised.

Most checks below build an in-memory-ish evidence tree under a plain temp
directory (no git needed -- ``list_evidence_paths`` falls back to a
filesystem walk when the root is not a git checkout) and call the linter's
functions directly. Only the append-only check is inherently git-shaped, so
that gets its own fixture with a real temp repo. A final smoke test drives
the packaged CLI end-to-end (``sim/check_records.py`` as a subprocess)
against a throwaway repo, mirroring ``verification/test_check_records.py``'s
"exercise the shipped entry point" methodology.

``EndToEndCliTests`` copies ``verification/check_records.py`` into its
throwaway fixture repo alongside ``sim/``: per issue #16,
``sim/harness/evidence_lint.py`` imports its record-id grammar, field-block
parser, and git merge-base plumbing from ``verification/check_records.py``
rather than carrying its own copies, so a standalone fixture repo needs both
directories to run the packaged CLI at all.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SIM_DIR.parent
sys.path.insert(0, str(SIM_DIR))

from harness import evidence_lint as lint  # noqa: E402

CHECK_RECORDS_PY = SIM_DIR / "check_records.py"
VERIFICATION_CHECK_RECORDS_PY = REPO_ROOT / "verification" / "check_records.py"
HARNESS_DIR = SIM_DIR / "harness"


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        [
            "git",
            "-c",
            "user.name=evidence-lint-selftest",
            "-c",
            "user.email=selftest@example.invalid",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {result.stderr.strip()}")
    return result.stdout


def make_record_text(
    record_id: str,
    *,
    supersedes: str = "(none)",
    omit_field: str | None = None,
    extra_lines: str = "",
) -> str:
    """A record body satisfying ``sim/README.md``'s nine required fields."""
    fields = [
        ("Record ID", record_id),
        ("Claim", "fixture claim, not a real spec claim"),
        ("Netlist provenance", "schematic (`sim/demo/testbench/demo.spice`)"),
        ("Corner matrix run", "fixture corner matrix"),
        ("Statistical convention", "N/A (fixture)"),
        ("Result", "**Overall: PASS** (fixture)" + extra_lines),
        ("Links", "Testbench: `sim/demo/testbench/demo.spice`"),
        ("Timestamp / author", "2026-01-01T00:00:00Z, selftest"),
        ("Supersedes", supersedes),
    ]
    bullets = "\n".join(f"- **{name}**: {value}" for name, value in fields if name != omit_field)
    return f"# Record {record_id}\n\n{bullets}\n"


def write_record(root: Path, slug: str, record_id: str, **kwargs) -> Path:
    path = root / "sim" / slug / lint.RECORDS_DIR / f"{record_id}{lint.RECORD_SUFFIX}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(make_record_text(record_id, **kwargs), encoding="utf-8")
    return path


def write_snapshot(root: Path, slug: str, record_id: str) -> Path:
    path = root / "sim" / slug / lint.SNAPSHOT_DIR / f"{record_id}{lint.SNAPSHOT_SUFFIX}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("* fixture netlist\n", encoding="utf-8")
    return path


def write_corner_log(root: Path, slug: str, record_id: str, corner_id: str) -> Path:
    path = root / "sim" / slug / lint.CORNERS_DIR / record_id / f"{corner_id}{lint.LOG_SUFFIX}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("* fixture log\n", encoding="utf-8")
    return path


def full_fixture(root: Path, slug: str, record_id: str, n_logs: int = 1, **kwargs) -> Path:
    """A complete, passing evidence tree for one record: record + snapshot +
    ``n_logs`` corner logs (default corner ids, always valid grammar)."""
    path = write_record(root, slug, record_id, **kwargs)
    write_snapshot(root, slug, record_id)
    corner_ids = ["tt_27c_3.30v", "ff_-40c_2.97v", "ss_125c_3.63v", "fs_27c_nosupply"][:n_logs]
    for corner_id in corner_ids:
        write_corner_log(root, slug, record_id, corner_id)
    return path


def check(root: Path) -> list:
    """Run the non-git checks (record/experiment validation) and return the
    problem list -- what ``main()`` prints, minus the append-only stage."""
    paths, _source = lint.list_evidence_paths(root)
    stored, manifest_problems = lint.load_stored_manifests(root)
    experiments = lint.collect_experiments(paths, stored)
    return manifest_problems + lint.check_experiments(root, experiments)


def problem_paths(problems) -> list[str]:
    return [str(problem) for problem in problems]


class RecordIdGrammarTests(unittest.TestCase):
    def test_valid_id(self):
        self.assertIsNone(lint.validate_record_id("20260315-093000-abc1234"))

    def test_malformed_id(self):
        reason = lint.validate_record_id("not-a-record-id")
        self.assertIsNotNone(reason)
        self.assertIn("not a <YYYYMMDD>-<HHMMSS>-<short-git-sha>", reason)

    def test_impossible_date_rejected(self):
        # Regex-shaped but not a real calendar date/time -- only the sim-side
        # checker validates this (verification/check_records.py's grammar
        # check is a bare regex match with no strptime step), so this
        # exercises a code path that had zero coverage before this file.
        reason = lint.validate_record_id("20260230-250000-abc1234")
        self.assertIsNotNone(reason)
        self.assertIn("impossible date/time", reason)


class CornerIdGrammarTests(unittest.TestCase):
    def test_simple_valid(self):
        self.assertIsNone(lint.parse_corner_id("tt_27c_3.30v"))

    def test_negative_temperature_valid(self):
        self.assertIsNone(lint.parse_corner_id("ff_-40c_2.97v"))

    def test_multi_token_process_valid(self):
        self.assertIsNone(lint.parse_corner_id("bjt_ff_27c_nosupply"))
        self.assertIsNone(lint.parse_corner_id("res_typical_-40c_2.97v"))

    def test_node_prefixed_supply_valid(self):
        self.assertIsNone(lint.parse_corner_id("tt_27c_nwell2p97v"))

    def test_nosupply_literal_valid(self):
        self.assertIsNone(lint.parse_corner_id("tt_27c_nosupply"))

    def test_too_few_parts_invalid(self):
        reason = lint.parse_corner_id("tt_27c")
        self.assertIsNotNone(reason)
        self.assertIn("does not parse", reason)

    def test_uppercase_process_invalid(self):
        reason = lint.parse_corner_id("TT_27c_3.30v")
        self.assertIsNotNone(reason)
        self.assertIn("process field", reason)

    def test_non_numeric_temperature_invalid(self):
        reason = lint.parse_corner_id("tt_room_3.30v")
        self.assertIsNotNone(reason)
        self.assertIn("temperature field", reason)

    def test_malformed_supply_invalid(self):
        reason = lint.parse_corner_id("tt_27c_threevolts")
        self.assertIsNotNone(reason)
        self.assertIn("supply field", reason)


class ParseFieldsTests(unittest.TestCase):
    def test_continuation_lines_join_into_value(self):
        text = "- **Result**: line one\n  line two\n  line three\n- **Links**: x\n"
        fields, duplicates = lint.parse_fields(text)
        self.assertEqual([], duplicates)
        self.assertEqual("line one\nline two\nline three", fields["Result"].value)

    def test_duplicate_field_detected(self):
        text = "- **Claim**: first\n- **Claim**: second\n"
        fields, duplicates = lint.parse_fields(text)
        self.assertEqual(["Claim"], duplicates)
        # First occurrence wins in the map -- consistent with check_record's
        # "field appears more than once" problem being reported alongside
        # (not instead of) the normal required-field presence check.
        self.assertEqual("first", fields["Claim"].value)


class CheckRecordTests(unittest.TestCase):
    def test_complete_record_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            full_fixture(root, "demo", "20260101-000000-abc1234")
            self.assertEqual([], check(root))

    def test_missing_required_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            full_fixture(root, "demo", "20260101-000000-abc1234", omit_field="Claim")
            problems = problem_paths(check(root))
            self.assertTrue(any("missing required field **Claim**" in p for p in problems), problems)

    def test_record_id_disagrees_with_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = write_record(root, "demo", "20260101-000000-abc1234")
            # Overwrite with a body whose Record ID field names a different id.
            path.write_text(make_record_text("20260102-000000-abc1234"), encoding="utf-8")
            write_snapshot(root, "demo", "20260101-000000-abc1234")
            write_corner_log(root, "demo", "20260101-000000-abc1234", "tt_27c_3.30v")
            problems = problem_paths(check(root))
            self.assertTrue(any("filename says" in p for p in problems), problems)

    def test_missing_netlist_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_record(root, "demo", "20260101-000000-abc1234")
            write_corner_log(root, "demo", "20260101-000000-abc1234", "tt_27c_3.30v")
            problems = problem_paths(check(root))
            self.assertTrue(any("no frozen netlist" in p for p in problems), problems)

    def test_missing_corner_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_record(root, "demo", "20260101-000000-abc1234")
            write_snapshot(root, "demo", "20260101-000000-abc1234")
            problems = problem_paths(check(root))
            self.assertTrue(any("no raw per-corner logs" in p for p in problems), problems)

    def test_bad_corner_id_grammar_in_log_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_record(root, "demo", "20260101-000000-abc1234")
            write_snapshot(root, "demo", "20260101-000000-abc1234")
            # Fewer than the three underscore-separated parts the grammar
            # requires (<process>_<temp>c_<supply>).
            write_corner_log(root, "demo", "20260101-000000-abc1234", "bad_corner")
            problems = problem_paths(check(root))
            self.assertTrue(any("does not parse" in p for p in problems), problems)

    def test_dangling_supersedes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            full_fixture(
                root,
                "demo",
                "20260102-000000-abc1234",
                supersedes="20260101-000000-deadbee",
            )
            problems = problem_paths(check(root))
            self.assertTrue(any("which has no record at" in p for p in problems), problems)

    def test_self_referencing_supersedes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            full_fixture(
                root,
                "demo",
                "20260101-000000-abc1234",
                supersedes="20260101-000000-abc1234",
            )
            problems = problem_paths(check(root))
            self.assertTrue(any("points at this record itself" in p for p in problems), problems)

    def test_orphan_snapshot_with_no_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_snapshot(root, "demo", "20260101-000000-abc1234")
            problems = problem_paths(check(root))
            self.assertTrue(any("orphan: no summary record" in p for p in problems), problems)

    def test_orphan_corner_dir_with_no_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_corner_log(root, "demo", "20260101-000000-abc1234", "tt_27c_3.30v")
            problems = problem_paths(check(root))
            self.assertTrue(any("orphan: no summary record" in p for p in problems), problems)


def write_manifest(root: Path, slug: str, record_id: str, names: list[str]) -> Path:
    """A stored-evidence manifest naming ``names`` (schema is not this
    linter's job -- only the entry names are read)."""
    path = root / lint.MANIFEST_DIR / f"{slug}-{record_id}.manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = [{"name": name} for name in names]
    path.write_text(json.dumps({"schema_version": 1, "entries": entries}), encoding="utf-8")
    return path


class StoredEvidenceTests(unittest.TestCase):
    """Issue #237: a store-format record has a manifest, not committed bytes."""

    RID = "20261023-120000-abc1234"

    def names(self, *corner_ids):
        base = f"sim/demo/{lint.CORNERS_DIR}/{self.RID}"
        return [f"sim/demo/{lint.SNAPSHOT_DIR}/{self.RID}.spice"] + [
            f"{base}/{c}.log" for c in corner_ids
        ]

    def test_manifest_backed_record_lints_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_record(root, "demo", self.RID)
            write_manifest(root, "demo", self.RID, self.names("tt_27c_3.30v"))
            self.assertEqual([], problem_paths(check(root)))

    def test_manifest_without_snapshot_name_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_record(root, "demo", self.RID)
            write_manifest(root, "demo", self.RID, self.names("tt_27c_3.30v")[1:])
            self.assertTrue(any("no frozen netlist" in p for p in problem_paths(check(root))))

    def test_manifest_without_logs_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_record(root, "demo", self.RID)
            write_manifest(root, "demo", self.RID, self.names())
            self.assertTrue(any("no raw per-corner logs" in p for p in problem_paths(check(root))))

    def test_bad_corner_id_in_manifest_name_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_record(root, "demo", self.RID)
            write_manifest(root, "demo", self.RID, self.names("not_a_corner"))
            self.assertTrue(any("temperature field" in p for p in problem_paths(check(root))))

    def test_record_without_manifest_or_files_still_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_record(root, "demo", self.RID)
            problems = problem_paths(check(root))
            self.assertTrue(any("no frozen netlist" in p for p in problems))
            self.assertTrue(any("no raw per-corner logs" in p for p in problems))

    def test_manifest_with_no_record_is_an_orphan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_manifest(root, "demo", self.RID, self.names("tt_27c_3.30v"))
            self.assertTrue(any("orphan" in p for p in problem_paths(check(root))))

    def test_manifest_for_a_verification_record_is_no_sim_orphan(self):
        # Issue #543: scripts/store_verification_evidence.py writes the same
        # <slug>-<record-id>.manifest.json filename with names under
        # verification/records/, a tree with its own record convention.
        rid = "20261207-000000-0c9c9ef5"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            name = (
                f"verification/records/analog-lvs/artifacts/{rid}/"
                "differential_driver-lvs-request.json"
            )
            write_manifest(root, "analog-lvs", rid, [name])
            self.assertEqual([], check(root))
            self.assertEqual(({}, []), lint.load_stored_manifests(root))

    def test_manifest_mixing_sim_and_verification_roots_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_record(root, "demo", self.RID)
            write_manifest(root, "demo", self.RID, self.names("tt_27c_3.30v") + [
                f"verification/records/demo/artifacts/{self.RID}/request.json"
            ])
            problems = problem_paths(check(root))
            self.assertTrue(any("mixed evidence roots" in p for p in problems), problems)
            # Like an unreadable manifest: reported, and not leaned on.
            self.assertTrue(any("no frozen netlist" in p for p in problems), problems)
            self.assertTrue(any("no raw per-corner logs" in p for p in problems), problems)

    def test_empty_manifest_is_not_mistaken_for_another_trees(self):
        # No entries means no evidence root to dispatch on: an empty manifest
        # must not read as "every entry under verification/records/" and be
        # skipped -- it is still this linter's to report.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_manifest(root, "demo", self.RID, [])
            self.assertTrue(any("orphan" in p for p in problem_paths(check(root))))

    def test_unreadable_manifest_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = write_manifest(root, "demo", self.RID, [])
            path.write_text("{not json", encoding="utf-8")
            self.assertTrue(any("unreadable" in p for p in problem_paths(check(root))))

    def test_head_with_fewer_stored_logs_than_predecessor_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = "20261022-120000-abc1234"
            full_fixture(root, "demo", old, n_logs=3)
            write_record(root, "demo", self.RID, supersedes=old)
            write_manifest(root, "demo", self.RID, self.names("tt_27c_3.30v"))
            self.assertTrue(any("fewer than its" in p for p in problem_paths(check(root))))


class LogCountVsPredecessorTests(unittest.TestCase):
    """The 'current head must carry >= its predecessor's logs' rule, and the
    exemption for a record that is itself superseded -- entirely uncovered
    before this file existed."""

    def test_head_with_fewer_logs_than_predecessor_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            full_fixture(root, "demo", "20260101-000000-abc1234", n_logs=3)
            full_fixture(
                root,
                "demo",
                "20260102-000000-abc1234",
                n_logs=1,
                supersedes="20260101-000000-abc1234",
            )
            problems = problem_paths(check(root))
            self.assertTrue(any("fewer than its" in p for p in problems), problems)

    def test_head_with_at_least_as_many_logs_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            full_fixture(root, "demo", "20260101-000000-abc1234", n_logs=1)
            full_fixture(
                root,
                "demo",
                "20260102-000000-abc1234",
                n_logs=3,
                supersedes="20260101-000000-abc1234",
            )
            self.assertEqual([], check(root))

    def test_superseded_record_exempt_from_the_rule(self):
        # Chain: A (3 logs) <- B (1 log, supersedes A) <- C (1 log, supersedes B).
        # B carries fewer logs than A, so only the exemption keeps it quiet:
        # log counts that never shrink along the chain would pass without it.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            full_fixture(root, "demo", "20260101-000000-abc1234", n_logs=3)
            full_fixture(
                root,
                "demo",
                "20260102-000000-abc1234",
                n_logs=1,
                supersedes="20260101-000000-abc1234",
            )
            # While B is the head, the rule applies to it.
            self.assertTrue(any("fewer than its" in p for p in problem_paths(check(root))))
            full_fixture(
                root,
                "demo",
                "20260103-000000-abc1234",
                n_logs=1,
                supersedes="20260102-000000-abc1234",
            )
            # C now names B: B is no longer the head and is not re-checked
            # against A, and C carries as many logs as B.
            self.assertEqual([], check(root))

    def test_record_with_other_errors_still_supersedes(self):
        # Same chain, but the head C is itself defective. Its own problems are
        # reported, and it still takes B out of the head position.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            full_fixture(root, "demo", "20260101-000000-abc1234", n_logs=3)
            full_fixture(
                root,
                "demo",
                "20260102-000000-abc1234",
                n_logs=1,
                supersedes="20260101-000000-abc1234",
            )
            write_record(
                root,
                "demo",
                "20260103-000000-abc1234",
                supersedes="20260102-000000-abc1234",
                omit_field="Claim",
            )
            write_corner_log(root, "demo", "20260103-000000-abc1234", "tt_27c_3.30v")
            problems = problem_paths(check(root))
            self.assertTrue(any("missing required field **Claim**" in p for p in problems), problems)
            self.assertTrue(any("no frozen netlist" in p for p in problems), problems)
            self.assertFalse(any("fewer than its" in p for p in problems), problems)

    def test_first_valid_reference_is_the_predecessor(self):
        # B names itself, a missing record, then A (3 logs), then X (1 log).
        # Every invalid reference is reported, and the comparison is against
        # A -- the first reference to another record of this experiment.
        a, x, b = (f"2026010{day}-000000-abc1234" for day in (1, 2, 3))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            full_fixture(root, "demo", a, n_logs=3)
            full_fixture(root, "demo", x, n_logs=1)
            full_fixture(
                root,
                "demo",
                b,
                n_logs=1,
                supersedes=f"{b}, 20251231-000000-deadbee, {a} and {x}",
            )
            problems = problem_paths(check(root))
            self.assertEqual(3, len(problems), problems)
            self.assertIn("points at this record itself", problems[0])
            self.assertIn("names 20251231-000000-deadbee, which has no record at", problems[1])
            self.assertIn(f"fewer than its Supersedes predecessor {a} (3 log(s))", problems[2])

    def test_unreadable_predecessor_still_counts_its_logs(self):
        # The predecessor's record cannot be read, but its logs are in the
        # tree all the same: the head is still held to their count.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = full_fixture(root, "demo", "20260101-000000-abc1234", n_logs=3)
            path.write_bytes(b"\xff\xfe not utf-8")
            full_fixture(
                root,
                "demo",
                "20260102-000000-abc1234",
                n_logs=1,
                supersedes="20260101-000000-abc1234",
            )
            problems = problem_paths(check(root))
            self.assertEqual(2, len(problems), problems)
            self.assertIn("20260101-000000-abc1234.md: unreadable", problems[0])
            self.assertIn("fewer than its", problems[1])


class SingleReadTests(unittest.TestCase):
    """Issue #622: which records are heads and what each record's fields say
    come from one read of the record, so the two cannot disagree."""

    def test_each_record_is_read_and_parsed_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # A supersession chain (head selection needs every record's
            # Supersedes) and a second experiment.
            full_fixture(root, "demo", "20260101-000000-abc1234", n_logs=3)
            full_fixture(
                root,
                "demo",
                "20260102-000000-abc1234",
                n_logs=1,
                supersedes="20260101-000000-abc1234",
            )
            full_fixture(
                root,
                "demo",
                "20260103-000000-abc1234",
                n_logs=1,
                supersedes="20260102-000000-abc1234",
            )
            full_fixture(root, "other", "20260101-000000-abc1234")
            records = sorted(root.glob(f"sim/*/{lint.RECORDS_DIR}/*{lint.RECORD_SUFFIX}"))
            self.assertEqual(4, len(records))

            reads = []
            real_read_text = Path.read_text

            def read_text(self, *args, **kwargs):
                reads.append(self)
                return real_read_text(self, *args, **kwargs)

            with mock.patch.object(Path, "read_text", read_text), mock.patch.object(
                lint, "parse_fields", wraps=lint.parse_fields
            ) as parse_fields:
                self.assertEqual([], check(root))
            record_reads = sorted(p for p in reads if p.suffix == lint.RECORD_SUFFIX)
            self.assertEqual(records, record_reads)
            self.assertEqual(len(records), parse_fields.call_count)


class AppendOnlyTests(unittest.TestCase):
    """Git-shaped, unlike the rest of this file -- needs a real repo."""

    def _base_repo(
        self, root: Path, slug: str = "demo", record_id: str = "20260101-000000-abc1234"
    ) -> None:
        full_fixture(root, slug, record_id)
        _git(root, "init", "--quiet")
        _git(root, "add", "-A")
        _git(root, "commit", "--quiet", "-m", "fixture: initial record")
        _git(root, "update-ref", "refs/heads/fixture-base", "HEAD")

    def test_editing_a_committed_record_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._base_repo(root)
            path = root / "sim" / "demo" / lint.RECORDS_DIR / "20260101-000000-abc1234.md"
            path.write_text(path.read_text() + "\nedited after commit\n", encoding="utf-8")
            problems, skip_reason = lint.check_append_only(root, "refs/heads/fixture-base")
            self.assertIsNone(skip_reason)
            self.assertTrue(any("modified" in str(p) for p in problems), problems)

    def test_deleting_a_committed_record_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._base_repo(root)
            (root / "sim" / "demo" / lint.RECORDS_DIR / "20260101-000000-abc1234.md").unlink()
            problems, skip_reason = lint.check_append_only(root, "refs/heads/fixture-base")
            self.assertIsNone(skip_reason)
            self.assertTrue(any("deleted" in str(p) for p in problems), problems)

    def test_manifest_does_not_authorize_deleting_a_committed_corner_log(self):
        rid = "20260817-203915-5a963e7"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._base_repo(root, "driver-jitter", rid)
            prefix = f"sim/driver-jitter/{lint.CORNERS_DIR}/{rid}/"
            decision = root / "spec/decisions/0008-stored-evidence-manifest-forward.md"
            decision.parent.mkdir(parents=True)
            decision.write_text(f"Amendment: {rid}\n", encoding="utf-8")
            write_manifest(root, "driver-jitter", rid, [prefix + "tt_27c_3.30v.log"])
            (root / prefix / "tt_27c_3.30v.log").unlink()
            problems, skip_reason = lint.check_append_only(root, "refs/heads/fixture-base")
            self.assertIsNone(skip_reason)
            self.assertEqual([prefix + "tt_27c_3.30v.log"], [p.path for p in problems])

    def test_editing_a_committed_manifest_fails(self):
        rid = "20261023-120000-abc1234"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_manifest(root, "demo", rid, ["sim/demo/corners/x"])
            _git(root, "init", "--quiet")
            _git(root, "add", "-A")
            _git(root, "commit", "--quiet", "-m", "fixture: manifest")
            _git(root, "update-ref", "refs/heads/fixture-base", "HEAD")
            write_manifest(root, "demo", rid, ["sim/demo/corners/y"])
            problems, skip_reason = lint.check_append_only(root, "refs/heads/fixture-base")
            self.assertIsNone(skip_reason)
            self.assertTrue(any("modified" in str(p) and "manifest" in str(p) for p in problems), problems)

    def test_adding_a_new_record_is_not_a_violation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._base_repo(root)
            full_fixture(root, "demo", "20260102-000000-abc1234")
            problems, skip_reason = lint.check_append_only(root, "refs/heads/fixture-base")
            self.assertIsNone(skip_reason)
            self.assertEqual([], problems)

    def test_unresolvable_base_ref_is_skipped_not_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._base_repo(root)
            problems, skip_reason = lint.check_append_only(root, "refs/heads/no-such-branch")
            self.assertEqual([], problems)
            self.assertIsNotNone(skip_reason)


class EndToEndCliTests(unittest.TestCase):
    """Drive the packaged CLI (sim/check_records.py) as a subprocess against
    a throwaway fixture repo -- the 'shipped entry point' check, mirroring
    verification/test_check_records.py's methodology."""

    def _fixture_repo(self, root: Path, *, git_init: bool = True) -> None:
        (root / "sim").mkdir()
        (root / "verification").mkdir()
        import shutil

        shutil.copyfile(CHECK_RECORDS_PY, root / "sim" / "check_records.py")
        shutil.copytree(HARNESS_DIR, root / "sim" / "harness")
        shutil.copyfile(
            VERIFICATION_CHECK_RECORDS_PY, root / "verification" / "check_records.py"
        )
        full_fixture(root, "demo", "20260101-000000-abc1234")
        if git_init:
            _git(root, "init", "--quiet")
            _git(root, "add", "-A")
            _git(root, "commit", "--quiet", "-m", "fixture: initial record")

    def _run(self, root: Path, *extra_args: str) -> tuple[int, str]:
        result = subprocess.run(
            [sys.executable, str(root / "sim" / "check_records.py"), *extra_args],
            cwd=root,
            capture_output=True,
            text=True,
        )
        return result.returncode, result.stdout + result.stderr

    def test_valid_fixture_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture_repo(root)
            exit_code, output = self._run(root)
            self.assertEqual(0, exit_code, output)

    def test_tracked_manifest_for_a_verification_record_passes(self):
        # The issue #543 reproduction: a staged manifest whose names sit under
        # verification/records/ is seen by `git ls-files` and must not fail.
        rid = "20261207-000000-0c9c9ef5"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture_repo(root)
            name = (
                f"verification/records/analog-lvs/artifacts/{rid}/"
                "differential_driver-lvs-request.json"
            )
            write_manifest(root, "analog-lvs", rid, [name])
            _git(root, "add", "-A")
            exit_code, output = self._run(root)
            self.assertEqual(0, exit_code, output)
            self.assertIn("1 record(s) across 1 experiment(s)", output)

    def test_broken_fixture_fails_with_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # No git init here: list_evidence_paths falls back to a plain
            # filesystem walk, so a log removed from disk is actually absent
            # from what the CLI sees (a git-tracked fixture would keep
            # reporting the pre-deletion `git ls-files` entry until the
            # deletion itself is staged, which isn't what this case tests).
            self._fixture_repo(root, git_init=False)
            corners_dir = root / "sim" / "demo" / lint.CORNERS_DIR / "20260101-000000-abc1234"
            for log in corners_dir.glob("*.log"):
                log.unlink()
            exit_code, output = self._run(root)
            self.assertEqual(1, exit_code, output)
            self.assertIn("no raw per-corner logs", output)


if __name__ == "__main__":
    unittest.main()
