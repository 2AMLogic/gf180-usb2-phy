#!/usr/bin/env python3
"""Self-test for the per-plan process isolation in ``gen_analog_layout.py``.

Issue #335: the byte order of a generated stream depended on which other
plans had run earlier in the same interpreter, so a block's recorded
``gds_sha256`` stopped reproducing when a sibling plan started executing.
The fix runs every plan in its own process. These cases pin that contract
without needing klt or the PDK (both are stubbed), so they run in CI:

  * a run with more than one plan sends *every* plan through the isolated
    path, and a lone plan runs in-process (it already owns its interpreter);
  * a child (``--emit-block-report``) never isolates again -- no recursion;
  * a block that fails to execute still comes back as an entry and does not
    stop its siblings;
  * an isolated run that reports nothing fails the whole run (exit 1), and a
    stale entry file from an earlier run is never mistaken for a fresh one.

Issue #427: the report's ``bbox_um`` was klt's plan-stage envelope while
``gds_path`` named the post-scripted-routing stream -- for
``differential_driver`` that envelope was ~19% low in height, because the
upper-metal tracks ``_complete_routing()`` draws are absent from the plan
stream. The fixture tests below measure both streams with real ``klayout.db``.
They also exercise delivery and short detection for a newly named plan (#504).

The body-tie, body-strap, pin-anchor and on-grid geometry cases (issues
#344, #346 and #406) live in ``test_gen_analog_geometry.py``, a sibling
module picked up by the same ``unittest discover`` run.

Usage:
    python3 scripts/test_gen_analog_layout.py
Exit codes: 0 all cases behave as specified, 1 otherwise.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import gen_analog_layout as gal  # noqa: E402
import gen_analog_routing as gar  # noqa: E402


def _entry(block: str, status: str = "executed") -> dict:
    """A block entry with just the keys the report/summary path reads."""
    if status != "executed":
        return {"block": block, "status": status, "message": "stubbed failure"}
    return {
        "block": block,
        "status": status,
        "klt_exit_code": 0,
        "gds_path": f"layout/analog/out/{block}.gds",
        "device_group_count": 1,
        "net_count": 2,
        "routed_net_count": 2,
        "unrouted_nets": [],
        "unmapped_netlist_nets": [],
        "bbox_um": None,
        "warning_count": 0,
        "drc": {"status": "clean", "violation_count": 0, "by_rule": {}},
        "routing": {
            "l2n_net_count": 2,
            "shorts": [],
            "problems": [],
            "methods": {"klt-plan": 2, "scripted": 0},
        },
    }


class _Stubs:
    """Make ``main()`` reach the dispatch without klt, klayout or a PDK."""

    def __enter__(self):
        self.saved_modules = {
            name: sys.modules.get(name) for name in ("klayout_tools", "klayout", "klayout.db")
        }
        kt = types.ModuleType("klayout_tools")
        kt.__version__ = "0.0.0-stub"
        klayout = types.ModuleType("klayout")
        kdb = types.ModuleType("klayout.db")
        klayout.db = kdb
        sys.modules.update({"klayout_tools": kt, "klayout": klayout, "klayout.db": kdb})
        self.saved_env = os.environ.get("PDK_ROOT")
        os.environ["PDK_ROOT"] = "/nonexistent-stub-pdk"
        return self

    def __exit__(self, *exc):
        for name, mod in self.saved_modules.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        if self.saved_env is None:
            os.environ.pop("PDK_ROOT", None)
        else:
            os.environ["PDK_ROOT"] = self.saved_env
        return False


class IsolationDispatchTests(unittest.TestCase):
    """Which plans go through a child process, and which run in-process."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.out = self._tmp.name
        self.isolated: list[str] = []
        self.in_process: list[str] = []
        self._real = (gal._execute_plan, gal._execute_plan_isolated)

        def fake_isolated(plan_path, out_dir, keep_work):
            block = Path(plan_path).stem
            self.isolated.append(block)
            return _entry(block)

        def fake_in_process(plan_path, out_dir, keep_work):
            block = Path(plan_path).stem
            self.in_process.append(block)
            return _entry(block)

        gal._execute_plan_isolated = fake_isolated
        gal._execute_plan = fake_in_process

    def tearDown(self):
        gal._execute_plan, gal._execute_plan_isolated = self._real
        self._tmp.cleanup()

    def run_main(self, *argv):
        buf = io.StringIO()
        with _Stubs(), contextlib.redirect_stdout(buf):
            rc = gal.main(["--out-dir", self.out, "--format", "json", *argv])
        return rc, buf.getvalue()

    def test_every_plan_is_isolated_when_more_than_one_runs(self):
        rc, out = self.run_main()
        self.assertEqual(rc, 0)
        plans = sorted(p.stem for p in Path(gal.PLAN_DIR).glob("*.json"))
        self.assertGreater(len(plans), 1, "the repo should carry several plans")
        # Every plan ran in its own process; none shared this interpreter.
        self.assertEqual(sorted(self.isolated), plans)
        self.assertEqual(self.in_process, [])
        report = json.loads(out)
        self.assertEqual([b["block"] for b in report["blocks"]], plans)

    def test_two_selected_blocks_are_both_isolated(self):
        rc, _ = self.run_main("--blocks", "dplus_pullup", "differential_receiver")
        self.assertEqual(rc, 0)
        self.assertEqual(sorted(self.isolated), ["differential_receiver", "dplus_pullup"])
        self.assertEqual(self.in_process, [])

    def test_a_lone_plan_runs_in_process(self):
        # One plan already has an interpreter to itself -- spawning a child
        # would cost a process and change nothing.
        rc, _ = self.run_main("--blocks", "dplus_pullup")
        self.assertEqual(rc, 0)
        self.assertEqual(self.in_process, ["dplus_pullup"])
        self.assertEqual(self.isolated, [])

    def test_a_child_never_isolates_again(self):
        entry_path = os.path.join(self.out, "entry.json")
        rc, out = self.run_main(
            "--blocks", "dplus_pullup", "--emit-block-report", entry_path
        )
        self.assertEqual(rc, 0)
        self.assertEqual(self.isolated, [], "a child must not spawn grandchildren")
        self.assertEqual(self.in_process, ["dplus_pullup"])
        # The child writes the entry and prints no report of its own.
        self.assertEqual(out, "")
        with open(entry_path, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["block"], "dplus_pullup")

    def test_execute_failed_in_one_block_does_not_stop_the_others(self):
        def failing(plan_path, out_dir, keep_work):
            block = Path(plan_path).stem
            self.isolated.append(block)
            if block == "differential_driver":
                return _entry(block, status="execute-failed")
            return _entry(block)

        gal._execute_plan_isolated = failing
        rc, out = self.run_main()
        self.assertEqual(rc, 0, "a block that cannot execute is reported, not fatal")
        report = json.loads(out)
        by_block = {b["block"]: b for b in report["blocks"]}
        self.assertEqual(by_block["differential_driver"]["status"], "execute-failed")
        self.assertEqual(report["summary"]["executed"], len(by_block) - 1)
        for block, entry in by_block.items():
            if block != "differential_driver":
                self.assertEqual(entry["status"], "executed", block)


class ProvenanceCheckTests(unittest.TestCase):
    def test_check_requires_provenance_for_every_selected_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plans = root / "plans"
            plans.mkdir()
            for block in ("recorded", "new_receiver", "new_driver"):
                (plans / f"{block}.json").write_text("{}", encoding="utf-8")
            netlist = root / "recorded.spice"
            netlist.write_text(".subckt recorded IN OUT\n.ends\n", encoding="utf-8")
            stream = b"fixture stream"
            recorded_gds = root / "recorded.gds"
            recorded_gds.write_bytes(stream)
            provenance = root / "provenance.json"
            provenance.write_text(json.dumps({"schema_version": 1, "blocks": [{
                "block": "recorded",
                "gds_sha256": gal._sha256(recorded_gds),
                "netlist_sha256": gal._sha256(netlist),
                "plan_sha256": gal._sha256(plans / "recorded.json"),
            }]}), encoding="utf-8")

            def regenerate(plan_path, out_dir, keep_work):
                block = Path(plan_path).stem
                gds = Path(out_dir) / f"{block}.gds"
                gds.write_bytes(stream)
                return {**_entry(block), "gds_path": os.path.relpath(gds, root)}

            cases = (
                ([], ["new_driver", "new_receiver"]),
                (["--blocks", "new_receiver"], ["new_receiver"]),
                (["--blocks", "recorded"], []),
            )
            with _Stubs(), patch.multiple(
                gal,
                REPO_ROOT=root,
                PLAN_DIR=plans,
                NETLIST_DIR=root,
                PROVENANCE_PATH=provenance,
                _execute_plan=regenerate,
                _execute_plan_isolated=regenerate,
            ):
                for args, missing in cases:
                    with self.subTest(args=args):
                        stdout, stderr = io.StringIO(), io.StringIO()
                        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                            rc = gal.main(["--check", *args])
                        self.assertEqual(rc, 3 if missing else 0)
                        self.assertEqual(stderr.getvalue().splitlines(), [
                            f"CHECK FAILED: {block}: missing from provenance" for block in missing
                        ])
                        self.assertEqual("CHECK OK:" in stdout.getvalue(), not missing)


class IsolatedRunContractTests(unittest.TestCase):
    """What ``_execute_plan_isolated`` asks of the child, and how it fails."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.out = self._tmp.name
        self.plan = os.path.join(self.out, "dplus_pullup.json")
        Path(self.plan).write_text("{}", encoding="utf-8")
        self.entry_path = os.path.join(self.out, "dplus_pullup-block-report.json")
        self._real_run = subprocess.run
        self.calls: list[list[str]] = []

    def tearDown(self):
        subprocess.run = self._real_run
        self._tmp.cleanup()

    def fake_child(self, *, rc=0, payload=None, stderr=""):
        def runner(argv, **kwargs):
            self.calls.append(list(argv))
            if payload is not None:
                with open(self.entry_path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle)
            return subprocess.CompletedProcess(argv, rc, "", stderr)

        subprocess.run = runner

    def test_child_argv_restricts_the_run_to_one_block(self):
        self.fake_child(payload=_entry("dplus_pullup"))
        entry = gal._execute_plan_isolated(self.plan, self.out, False)
        self.assertEqual(entry["block"], "dplus_pullup")
        argv = self.calls[0]
        self.assertEqual(argv[0], sys.executable)
        self.assertEqual(os.path.basename(argv[1]), "gen_analog_layout.py")
        self.assertEqual(argv[argv.index("--blocks") + 1], "dplus_pullup")
        self.assertEqual(argv[argv.index("--out-dir") + 1], self.out)
        self.assertEqual(argv[argv.index("--emit-block-report") + 1], self.entry_path)
        # Only one block is ever named, so the child cannot see a sibling.
        self.assertEqual(argv.count("--blocks"), 1)
        self.assertNotIn("--keep-work", argv)
        self.assertNotIn("--deliver", argv)
        self.assertNotIn("--check", argv)

    def test_keep_work_is_forwarded_only_when_asked(self):
        self.fake_child(payload=_entry("dplus_pullup"))
        gal._execute_plan_isolated(self.plan, self.out, True)
        self.assertIn("--keep-work", self.calls[0])

    def test_execute_failed_entry_is_returned_verbatim(self):
        payload = _entry("dplus_pullup", status="execute-failed")
        self.fake_child(payload=payload)
        self.assertEqual(gal._execute_plan_isolated(self.plan, self.out, False), payload)

    def test_a_child_that_fails_without_a_report_fails_the_run(self):
        self.fake_child(rc=1, stderr="boom")
        with self.assertRaises(SystemExit) as caught:
            with contextlib.redirect_stderr(io.StringIO()):
                gal._execute_plan_isolated(self.plan, self.out, False)
        self.assertEqual(caught.exception.code, 1)

    def test_a_child_that_exits_zero_without_a_report_fails_the_run(self):
        self.fake_child(rc=0)  # no payload written
        with self.assertRaises(SystemExit) as caught:
            with contextlib.redirect_stderr(io.StringIO()):
                gal._execute_plan_isolated(self.plan, self.out, False)
        self.assertEqual(caught.exception.code, 1)

    def test_a_stale_entry_is_never_mistaken_for_a_fresh_one(self):
        # An entry left by an earlier run must be removed before the child
        # starts, or a silent child would hand back last run's hash.
        with open(self.entry_path, "w", encoding="utf-8") as handle:
            json.dump(_entry("dplus_pullup"), handle)
        self.fake_child(rc=0)  # child writes nothing this time
        with self.assertRaises(SystemExit) as caught:
            with contextlib.redirect_stderr(io.StringIO()):
                gal._execute_plan_isolated(self.plan, self.out, False)
        self.assertEqual(caught.exception.code, 1)
        self.assertFalse(os.path.exists(self.entry_path))

    def test_child_stderr_is_forwarded_not_swallowed(self):
        self.fake_child(payload=_entry("dplus_pullup"), stderr="klt warning: hi\n")
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            gal._execute_plan_isolated(self.plan, self.out, False)
        self.assertIn("klt warning: hi", buf.getvalue())


class ChildFlagUsageTests(unittest.TestCase):
    """``--emit-block-report`` is an internal flag; misuse is a usage error."""

    def usage_error(self, *argv):
        with self.assertRaises(SystemExit) as caught:
            with contextlib.redirect_stderr(io.StringIO()):
                gal.main(list(argv))
        return caught.exception.code

    def test_needs_exactly_one_block(self):
        self.assertEqual(self.usage_error("--emit-block-report", "/tmp/x"), 2)
        self.assertEqual(
            self.usage_error(
                "--emit-block-report", "/tmp/x", "--blocks", "dplus_pullup",
                "se_receiver_dp",
            ),
            2,
        )

    def test_incompatible_with_deliver_and_check(self):
        for flag in ("--deliver", "--check"):
            self.assertEqual(
                self.usage_error(
                    "--emit-block-report", "/tmp/x", "--blocks", "dplus_pullup", flag
                ),
                2,
            )

    def test_hidden_from_help(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit):
            gal.main(["--help"])
        self.assertNotIn("--emit-block-report", buf.getvalue())


def _klayout_available() -> bool:
    try:
        import klayout.db  # noqa: F401
    except ImportError:
        return False
    return True


class _PlanExecutorStub:
    """Stand in for ``klayout_tools.layout_plan_execute`` (and
    ``klayout_tools.layout_plan``) during ``_execute_plan``: a fake executor
    that writes the plan-stage stream itself -- at ``options.output``, where
    the real one writes -- and reports the envelope matching it, plus the
    error names and ``exit_code_for`` the caller imports at call time.
    """

    def __init__(self, block, extent_um):
        self.block = block
        self.extent_um = extent_um  # (x0, y0, x1, y1) of the fake klt stream
        self.composed = []  # every request that reached klt's compose()

    def __enter__(self):
        import klayout.db as kdb

        executor = self

        module = types.ModuleType("klayout_tools.layout_plan_execute")

        def fake_execute(request, request_dir=None, work_dir=None):
            module.compose(
                {
                    "routing": {"width_um": 0.23},
                    "connectivity": [
                        {"net": "IN", "pins": []},
                        {"net": "OUT", "pins": []},
                    ],
                }
            )
            layout = kdb.Layout()
            layout.dbu = 0.001
            top = layout.create_cell(executor.block)
            x0, y0, x1, y1 = executor.extent_um
            top.shapes(layout.layer(*gal.M1)).insert(
                kdb.Box(int(x0 * 1000), int(y0 * 1000), int(x1 * 1000), int(y1 * 1000))
            )
            layout.write(request["options"]["output"])
            return {
                "bbox_um": dict(zip(("x0", "y0", "x1", "y1"), executor.extent_um)),
                "nets": [],
            }

        module.LayoutPlanExecuteError = type("LayoutPlanExecuteError", (Exception,), {})
        module.execute_layout_plan_document = fake_execute
        module.exit_code_for = lambda response: 0
        module.compose = lambda request, *args, **kwargs: executor.composed.append(
            request
        )
        plan_module = types.ModuleType("klayout_tools.layout_plan")
        plan_module.LayoutPlanError = type("LayoutPlanError", (Exception,), {})
        package = types.ModuleType("klayout_tools")
        package.__version__ = "0.0.0-stub"
        package.layout_plan_execute = module
        self.modules = patch.dict(sys.modules, {
            "klayout_tools": package,
            "klayout_tools.layout_plan": plan_module,
            "klayout_tools.layout_plan_execute": module,
        })
        self.modules.start()
        return self

    def __exit__(self, *exc):
        self.modules.stop()


@unittest.skipUnless(_klayout_available(), "needs the real klayout.db")
class KltPlacesOnlyTests(unittest.TestCase):
    """klt draws no wire (issue #539): its ``compose()`` call loses the
    netlist connectivity, and the scripted router receives it instead."""

    def test_compose_gets_no_nets_and_the_router_gets_all_of_them(self):
        handed = {}

        def fake_routing(klt_gds, out_gds, response, compose_request, digest, hints=None):
            handed["nets"] = response["nets"]
            handed["request"] = compose_request
            return {
                "routed": {"IN": True, "OUT": True},
                "l2n_net_count": 2,
                "shorts": [],
                "problems": [],
                "methods": {"klt-plan": 0, "scripted": 2},
                "body_ties": {},
                "pin_labels": {},
            }

        with tempfile.TemporaryDirectory() as tmp:
            plan_path = os.path.join(tmp, "blk.json")
            with open(plan_path, "w", encoding="utf-8") as handle:
                json.dump({}, handle)
            with (
                patch.object(gal, "_complete_routing", fake_routing),
                patch.object(gal, "_run_drc", return_value={"status": "clean"}),
                patch.object(gal, "_netlist_digest", return_value={}),
                _PlanExecutorStub("blk", (0.0, 0.0, 4.0, 3.0)) as stub,
            ):
                result = gal._execute_plan(plan_path, tmp, keep_work=False)

        self.assertEqual(stub.composed, [{"connectivity": []}])
        self.assertEqual([net["net"] for net in handed["nets"]], ["IN", "OUT"])
        # The observed request keeps what klt derived.
        self.assertEqual(len(handed["request"]["connectivity"]), 2)
        self.assertEqual(result["routed_net_count"], 2)

    def test_a_tie_pin_klt_already_bound_is_not_doubled(self):
        pad = {"block": "mn", "port": "TAP_PAD0"}
        other = {"block": "mn", "port": "TAP_PAD1"}
        nets = gal._augmented_nets(
            {"nets": [{"net": "VSS", "pins": [pad]}]}, {"VSS": [pad, other]}
        )
        self.assertEqual(nets[0]["pins"], [pad, other])


@unittest.skipUnless(
    _klayout_available(),
    "needs the real klayout.db (it writes the fixture streams; installed by "
    "CI's klayout-tools step, same as the geometry suite in "
    "test_gen_analog_geometry.py)",
)
class PlanDeliveryTests(unittest.TestCase):
    """Drive the CLI from plan discovery through delivery using real fixture GDS."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.deliver = self.root / "layout" / "analog"
        self.plans = self.deliver / "plans"
        self.plans.mkdir(parents=True)
        self.netlists = self.root / "design" / "netlist"
        self.netlists.mkdir(parents=True)
        self.out = self.root / "out"
        self.provenance = self.deliver / "provenance.json"
        self.block = "new_receiver"
        plan = {"netlist": {"path": f"../../../design/netlist/{self.block}.spice"}}
        (self.plans / f"{self.block}.json").write_text(json.dumps(plan))
        (self.netlists / f"{self.block}.spice").write_text(
            f".subckt {self.block} IN OUT\nR1 IN OUT 1k\n.ends\n"
        )

    def _generate(self, *args, shorts=(), drc_status="clean"):
        import klayout.db as kdb

        def fake_routing(klt_gds, out_gds, response, compose_request,
                         digest, hints=None):
            layout = kdb.Layout()
            layout.read(klt_gds)
            top = layout.top_cell()
            top.shapes(layout.layer(*gar.M2)).insert(kdb.Box(-2000, -3500, 5000, 6250))
            layout.write(out_gds)
            return {
                "routed": {"IN": True, "OUT": True},
                "l2n_net_count": 1 if shorts else 2,
                "shorts": shorts,
                "problems": [],
                "methods": {"klt-plan": 0, "scripted": 2},
                "body_ties": {"nets": {}},
                "pin_labels": {"written": ["IN", "OUT"]},
            }

        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.multiple(
                gal,
                REPO_ROOT=self.root,
                PLAN_DIR=self.plans,
                DELIVER_DIR=self.deliver,
                NETLIST_DIR=self.netlists,
                PROVENANCE_PATH=self.provenance,
            ),
            patch.object(gal, "_netlist_digest", return_value={}),
            patch.object(gal, "_complete_routing", fake_routing),
            patch.object(gal, "_run_drc", return_value={"status": drc_status}),
            _PlanExecutorStub(self.block, (0.0, 0.0, 4.0, 3.0)),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            self.assertEqual(gal.main(["--out-dir", str(self.out), "--deliver", *args]), 0)
        self.stdout = stdout.getvalue()
        self.stderr = stderr.getvalue()
        return json.loads((self.out / "analog-layout-report.json").read_text())

    def test_a_scripted_block_reports_its_own_streams_extent(self):
        import klayout.db as kdb

        report = self._generate()
        [entry] = report["blocks"]
        self.assertEqual(entry["plan_bbox_um"], {"x0": 0.0, "y0": 0.0, "x1": 4.0, "y1": 3.0})
        layout = kdb.Layout()
        layout.read(str(self.root / entry["gds_path"]))
        box = layout.top_cell().dbbox()
        self.assertEqual((box.left, box.bottom, box.right, box.top), (-2.0, -3.5, 5.0, 6.25))
        self.assertEqual(
            entry["bbox_um"],
            {"x0": box.left, "y0": box.bottom, "x1": box.right, "y1": box.top},
        )
        self.assertEqual(report["summary"], {
            "total": 1, "executed": 1, "fully_routed": 1, "drc_clean": 1,
            "verdict": "analog layout DELIVERED",
        })
        self.assertIn("SUMMARY: 1/1 blocks executed, 1 fully routed, 1 DRC-clean",
                      self.stdout.splitlines())

    def test_partial_delivery_copies_final_stream_and_preserves_other_entry(self):
        other = {"block": "other", "gds_sha256": "previous"}
        (self.plans / "other.json").write_text("{}")
        self.provenance.write_text(json.dumps({"schema_version": 1, "blocks": [other]}))
        report = self._generate("--blocks", self.block)
        [entry] = report["blocks"]
        self.assertEqual(entry["routing"]["methods"]["scripted"], 2)
        self.assertEqual(entry["body_ties"], {"nets": {}})
        self.assertEqual(entry["pin_labels"]["written"], ["IN", "OUT"])
        copied = self.deliver / f"{self.block}.gds"
        self.assertEqual(copied.read_bytes(), (self.root / entry["gds_path"]).read_bytes())
        self.assertNotEqual(copied.read_bytes(), (self.out / f"{self.block}.klt.gds").read_bytes())
        records = {r["block"]: r for r in json.loads(self.provenance.read_text())["blocks"]}
        self.assertEqual(records["other"], other)
        self.assertEqual(records[self.block]["gds_sha256"], gal._sha256(copied))
        self.assertIn("NOT delivered", report["summary"]["verdict"])

    def test_shorted_plan_is_refused_even_when_every_net_is_routed(self):
        report = self._generate(shorts=[["IN", "OUT"]])
        [entry] = report["blocks"]
        self.assertEqual(entry["net_count"], 2)
        self.assertEqual(entry["routed_net_count"], 2)
        self.assertEqual(report["summary"]["fully_routed"], 0)
        self.assertIn("NOT delivered", report["summary"]["verdict"])
        self.assertIn(f"NOT delivered: {self.block}", self.stderr)
        self.assertFalse((self.deliver / f"{self.block}.gds").exists())
        self.assertFalse(self.provenance.exists())

    def test_drc_violations_are_recorded_on_copy_and_prevent_a_delivered_verdict(self):
        report = self._generate(drc_status="violations")
        [record] = json.loads(self.provenance.read_text())["blocks"]
        self.assertEqual(record["drc"]["status"], "violations")
        self.assertTrue((self.deliver / f"{self.block}.gds").exists())
        self.assertEqual(report["summary"]["fully_routed"], 1)
        self.assertEqual(report["summary"]["drc_clean"], 0)
        self.assertIn("NOT delivered", report["summary"]["verdict"])


@unittest.skipUnless(
    _klayout_available(),
    "needs the real klayout.db (the fake executor writes a stream)",
)
class RoutingHintPlumbingTests(unittest.TestCase):
    """A plan's ``routing.nets`` reaches the scripted pass, split (issue #484).

    klt 0.9.2 reads ``routing.nets`` for its own router; the scripted pass
    that completes what klt left unrouted reads the same block, and must be
    told about it: ``_execute_plan`` hands ``_complete_routing`` the
    ``(widths, unsupported)`` pair, so a declared ``width_um`` widens the
    scripted track and any other field is reported rather than silently
    dropped.
    """

    def test_declared_widths_and_the_rest_are_split_before_the_scripted_pass(self):
        with tempfile.TemporaryDirectory(prefix="gal-hints-") as tmp:
            out_dir = os.path.join(tmp, "out")
            os.makedirs(out_dir, exist_ok=True)
            plan_path = os.path.join(tmp, "differential_driver.json")
            with open(plan_path, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "options": {},
                        "routing": {
                            "layer_role": "metal",
                            "width_um": 0.23,
                            "nets": {
                                "DP_OUTINT": {"width_um": 3.0},
                                "VDD": {"layer_role": "metal3"},
                            },
                        },
                    },
                    handle,
                )
            seen = {}

            def fake_routing(
                klt_gds, out_gds, response, compose_request, digest,
                hints=None,
            ):
                seen["hints"] = hints
                shutil.copyfile(klt_gds, out_gds)
                return {
                    "routed": {},
                    "l2n_net_count": 0,
                    "shorts": [],
                    "problems": [],
                    "methods": {"klt-plan": 0, "scripted": 0},
                    "body_ties": {"nets": {}},
                    "pin_labels": {},
                }

            saved = (gal._complete_routing, gal._run_drc, gal._netlist_digest)
            gal._complete_routing = fake_routing
            gal._run_drc = lambda gds_path: {
                "status": "clean",
                "violation_count": 0,
                "by_rule": {},
            }
            gal._netlist_digest = lambda plan_path, request: {}
            try:
                with _PlanExecutorStub("differential_driver", (0.0, 0.0, 4.0, 3.0)):
                    result = gal._execute_plan(plan_path, out_dir, keep_work=False)
            finally:
                gal._complete_routing, gal._run_drc, gal._netlist_digest = saved
            self.assertEqual(result["status"], "executed")
            self.assertEqual(
                seen["hints"], ({"DP_OUTINT": 3.0}, {"VDD": ["layer_role"]})
            )

    def test_a_plan_without_routing_nets_hands_over_two_empty_maps(self):
        with tempfile.TemporaryDirectory(prefix="gal-hints-") as tmp:
            out_dir = os.path.join(tmp, "out")
            os.makedirs(out_dir, exist_ok=True)
            plan_path = os.path.join(tmp, "differential_driver.json")
            with open(plan_path, "w", encoding="utf-8") as handle:
                json.dump({"options": {}, "routing": {"width_um": 0.23}}, handle)
            seen = {}

            def fake_routing(
                klt_gds, out_gds, response, compose_request, digest,
                hints=None,
            ):
                seen["hints"] = hints
                shutil.copyfile(klt_gds, out_gds)
                return {
                    "routed": {},
                    "l2n_net_count": 0,
                    "shorts": [],
                    "problems": [],
                    "methods": {"klt-plan": 0, "scripted": 0},
                    "body_ties": {"nets": {}},
                    "pin_labels": {},
                }

            saved = (gal._complete_routing, gal._run_drc, gal._netlist_digest)
            gal._complete_routing = fake_routing
            gal._run_drc = lambda gds_path: {
                "status": "clean",
                "violation_count": 0,
                "by_rule": {},
            }
            gal._netlist_digest = lambda plan_path, request: {}
            try:
                with _PlanExecutorStub("differential_driver", (0.0, 0.0, 4.0, 3.0)):
                    result = gal._execute_plan(plan_path, out_dir, keep_work=False)
            finally:
                gal._complete_routing, gal._run_drc, gal._netlist_digest = saved
            self.assertEqual(result["status"], "executed")
            self.assertEqual(seen["hints"], ({}, {}))


if __name__ == "__main__":
    unittest.main()
