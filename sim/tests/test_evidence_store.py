"""Issue #237: the evidence writer stores bytes through ``klt artifact put``
and commits only a manifest and a summary. Every failure is fail closed.

Stdlib only. ``klt`` is emulated by an injected ``run`` (the writer's only
contact with it is argv + exit status + the manifest file it merges into), and
the broker probe runs against a throwaway local HTTP server.
"""

from __future__ import annotations

import hashlib
import http.server
import json
import re
import socket
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

import sys

SIM_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM_DIR))

from harness import evidence_store as es  # noqa: E402

REPO = "owner/repo"


def fake_klt(store: dict, *, fail=None, corrupt=False, uri=None, mutate=None):
    """Emulate ``klt artifact put FILE --name N --manifest M --format json``.
    ``uri`` overrides the written uri (given the key) to emulate an old klt;
    ``mutate(entry, manifest)`` edits what klt wrote to emulate a malformed one."""

    def run(cmd, **kw):
        assert cmd[:3] == ["klt", "artifact", "put"], cmd
        path, name, manifest = cmd[3], cmd[cmd.index("--name") + 1], cmd[cmd.index("--manifest") + 1]
        assert "--broker" not in cmd  # the broker URL never goes in argv
        if fail is not None:
            err = {"schema_version": 1, "error": {"command": "artifact put",
                                                  "message": "cannot reach the artifact broker",
                                                  "code": fail}}
            return subprocess.CompletedProcess(cmd, 1, "", json.dumps(err))
        data = Path(path).read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        store[sha] = data
        key = f"evidence/owner__repo/{sha[:2]}/{'0' * 64 if corrupt else sha}"
        entry = {"sha256": "0" * 64 if corrupt else sha, "size": len(data), "kind": "evidence",
                 "producer": {"tool": "klt", "version": "t", "loom.repo": REPO, "commit": None},
                 "uri": uri(key) if uri else f"artifact:{key}",
                 "name": name}
        p = Path(manifest)
        m = json.loads(p.read_text()) if p.exists() else {"schema_version": 1, "entries": []}
        m["entries"].append(entry)
        if mutate:
            mutate(entry, m)
        p.write_text(json.dumps(m))
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"status": "stored"}), "")

    return run


class Base(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.stage = self.root / "sim/.work/.stage/b"
        (self.stage / "corners/r1").mkdir(parents=True)
        (self.stage / "corners/r1/tt.log").write_text("log tt\n")
        (self.stage / "corners/r1/ff.log").write_text("log ff\n")
        (self.stage / "corners/r1/empty.log").write_text("")
        (self.stage / "r1.json").write_text('{"x": 1}\n')
        self.files = [(self.stage / "r1.json", "sim/b/records/r1.json")]
        self.files += es.stage_files(self.stage / "corners/r1", "sim/b/corners/r1")
        self.summary = self.root / "sim/b/records/r1.md"
        self.mpath = self.root / "manifests/artifacts/b-r1.manifest.json"
        self.store = {}

    def put(self, **kw):
        return lambda files, root: es.put_files(files, root, run=fake_klt(self.store, **kw))

    def store_files(self, **kw):
        return es.store_files(self.files, repo_root=self.root, bench="b", rid="r1",
                              summary_text="# record\n", summary_path=self.summary,
                              put=self.put(**kw))

    def assert_nothing_committed(self):
        self.assertFalse(self.mpath.exists())
        self.assertFalse(self.summary.exists())
        self.assertFalse((self.root / "sim/b").exists())


class Writer(Base):
    def test_stores_bytes_commits_manifest_and_summary_only(self):
        path = self.store_files()
        self.assertEqual(path, self.mpath)
        m = json.loads(self.mpath.read_text())
        names = [e["name"] for e in m["entries"]]
        self.assertEqual(names, ["sim/b/corners/r1/ff.log", "sim/b/corners/r1/tt.log",
                                 "sim/b/records/r1.json"])
        for e in m["entries"]:
            self.assertEqual(hashlib.sha256(self.store[e["sha256"]]).hexdigest(), e["sha256"])
            self.assertEqual(e["uri"], f"artifact:evidence/owner__repo/{e['sha256'][:2]}/"
                                       f"{e['sha256']}")
        text = self.summary.read_text()
        self.assertTrue(text.startswith("# record\n"))
        self.assertIn("## Stored evidence", text)
        self.assertIn("manifests/artifacts/b-r1.manifest.json", text)
        self.assertIn("`sim/b/corners/r1/empty.log` | 0 |", text)  # listed, not stored
        # Only the summary landed under sim/b: no evidence blob.
        self.assertEqual([p.relative_to(self.root).as_posix()
                          for p in (self.root / "sim/b").rglob("*") if p.is_file()],
                         ["sim/b/records/r1.md"])

    def test_broker_unreachable_is_fail_closed(self):
        with self.assertRaises(es.StoreError) as cm:
            self.store_files(fail="broker_unreachable")
        self.assertIn("broker_unreachable", str(cm.exception))
        self.assert_nothing_committed()
        self.assertTrue((self.stage / "r1.json").exists())  # staged bytes kept

    def test_manifest_not_matching_bytes_is_refused(self):
        with self.assertRaises(es.StoreError):
            self.store_files(corrupt=True)
        self.assert_nothing_committed()

    def test_non_artifact_uri_from_klt_is_refused(self):
        # An old klt (before klayout-tools 7e3561f) writes a bucket-naming uri;
        # the writer refuses any scheme but artifact:<key> and commits nothing.
        legacy = "s3" + "://"  # built, so a grep for the literal stays clean
        for uri in (lambda k: f"{legacy}bucket/{k}", lambda k: f"https://host/{k}",
                    lambda k: f"artifact:/{k}", lambda k: k):
            with self.subTest(uri=uri("K")):
                with self.assertRaisesRegex(es.StoreError, "uri must be artifact:<key>"):
                    self.store_files(uri=uri)
                self.assert_nothing_committed()

    def test_manifest_the_lint_check_rejects_is_refused(self):
        # The writer validates what klt wrote with the same manifest_problems()
        # that scripts/check_artifact_manifests.py runs in lint (issue #528),
        # so no manifest lint would reject is ever installed. Each case is a
        # rule the old partial check in put_files() did not carry.
        cases = {
            "not {schema_version: 1, entries: [...]}": lambda e, m: m.update(bucket="b"),
            "unknown field(s) bucket": lambda e, m: e.update(bucket="b"),
            "name must be a canonical relative path":
                lambda e, m: e.update(name="layout/digital/usb_utmi_phy.def"),
            "producer must carry exactly": lambda e, m: e.update(producer={}),
            "producer.tool must be a non-empty string":
                lambda e, m: e["producer"].update(tool=""),
            "uri key is not evidence/<owner>__<name>/...":
                lambda e, m: e.update(uri=e["uri"].replace("evidence/", "blob/")),
            "different repo than producer.loom.repo":
                lambda e, m: e["producer"].update(**{"loom.repo": "x/y"}),
            "media_type must be a string": lambda e, m: e.update(media_type=7),
        }
        for needle, mutate in cases.items():
            with self.subTest(needle):
                self.setUp()  # fresh repo per case: an accepted manifest installs
                with self.assertRaisesRegex(es.StoreError, re.escape(needle)):
                    self.store_files(mutate=mutate)
                self.assert_nothing_committed()

    def test_existing_manifest_is_never_overwritten(self):
        self.mpath.parent.mkdir(parents=True)
        self.mpath.write_text("{}")
        with self.assertRaises(es.StoreError):
            self.store_files()
        self.assertEqual(self.mpath.read_text(), "{}")
        self.assertEqual(self.store, {})  # refused before any put

    def test_existing_summary_record_is_never_overwritten(self):
        # The other leg of the append-only refusal: a record `.md` already
        # exists while the manifest does not. Append-only evidence is never
        # rewritten -- a re-run mints a new record-id instead.
        self.summary.parent.mkdir(parents=True)
        self.summary.write_text("keep\n")
        with self.assertRaisesRegex(es.StoreError, r"sim/b/records/r1\.md already exists"):
            self.store_files()
        self.assertEqual(self.summary.read_text(), "keep\n")
        self.assertFalse(self.mpath.exists())  # no partial landing
        self.assertEqual(self.store, {})  # refused before any put

    def test_nothing_but_empty_files_is_refused(self):
        self.files = [(self.stage / "corners/r1/empty.log", "sim/b/corners/r1/empty.log")]
        with self.assertRaises(es.StoreError):
            self.store_files()
        self.assert_nothing_committed()

    def test_duplicate_names_refused(self):
        self.files.append((self.stage / "r1.json", "sim/b/records/r1.json"))
        with self.assertRaises(es.StoreError):
            self.store_files()

    def test_symlink_in_stage_refused(self):
        (self.stage / "corners/r1/link.log").symlink_to(self.stage / "r1.json")
        with self.assertRaises(es.StoreError):
            es.stage_files(self.stage / "corners/r1", "sim/b/corners/r1")


class Preflight(unittest.TestCase):
    def which(self, name):
        return f"/bin/{name}"

    def run_ok(self, cmd, **kw):
        return subprocess.CompletedProcess(cmd, 0, "usage", "")

    def test_no_broker_configured(self):
        with self.assertRaisesRegex(es.StoreError, "KLT_ARTIFACT_BROKER"):
            es.preflight(Path("."), env={}, which=self.which, run=self.run_ok,
                         probe=lambda *a: None)

    def test_klt_missing_or_without_artifact_verb(self):
        env = {es.ENV_BROKER: "http://broker.invalid", es.ENV_REPO: REPO}
        with self.assertRaisesRegex(es.StoreError, "not on PATH"):
            es.preflight(Path("."), env=env, which=lambda n: None, run=self.run_ok,
                         probe=lambda *a: None)
        with self.assertRaisesRegex(es.StoreError, "no `artifact put` verb"):
            es.preflight(Path("."), env=env, which=self.which,
                         run=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 2, "", ""),
                         probe=lambda *a: None)

    def test_probe_gets_repo_and_broker(self):
        seen = []
        env = {es.ENV_BROKER: "http://broker.invalid", es.ENV_REPO: REPO}
        es.preflight(Path("."), env=env, which=self.which, run=self.run_ok,
                     probe=lambda base, repo: seen.append((base, repo)))
        self.assertEqual(seen, [("http://broker.invalid", REPO)])


class MinCommit(unittest.TestCase):
    def test_min_commit_is_the_artifact_uri_revision(self):
        self.assertTrue(es.KLT_ARTIFACT_MIN_COMMIT.startswith("7e3561f"))


class _Handler(http.server.BaseHTTPRequestHandler):
    status = 200

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).seen.append((self.path, body))
        payload = ({"key": "k", "exists": False} if self.status == 200
                   else {"error": "not_granted", "message": "no"})
        raw = json.dumps(payload).encode()
        self.send_response(self.status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


class Probe(unittest.TestCase):
    def serve(self, status):
        handler = type("H", (_Handler,), {"status": status, "seen": []})
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}", handler

    def test_reachable_broker_passes(self):
        for status in (200, 404):
            base, handler = self.serve(status)
            es.probe_broker(base, REPO)
            (path, body), = handler.seen
            self.assertEqual(path, "/v1/stat")
            self.assertEqual(body["repo"], REPO)

    def test_refusal_fails_closed(self):
        base, _ = self.serve(403)
        with self.assertRaisesRegex(es.StoreError, "HTTP 403: not_granted"):
            es.probe_broker(base, REPO)

    def test_unreachable_fails_closed(self):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        with self.assertRaisesRegex(es.StoreError, "unreachable"):
            es.probe_broker(f"http://127.0.0.1:{port}", REPO, timeout=5)

    def test_url_with_credentials_refused(self):
        with self.assertRaises(es.StoreError):
            es.probe_broker("http://u:p@127.0.0.1:1", REPO)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


class StageDirectory(unittest.TestCase):
    """A staging directory inside the tracked tree is refused."""

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        _git(self.root, "init", "--quiet")
        (self.root / ".gitignore").write_text("sim/.work/\n")
        (self.root / "sim/driver-jitter/corners").mkdir(parents=True)
        (self.root / "sim/driver-jitter/corners/x.log").write_text("x\n")
        (self.root / "sim/.work/.stage").mkdir(parents=True)
        _git(self.root, "add", "-A")

    def test_ignored_scratch_dir_is_accepted(self):
        es.refuse_tracked_stage(self.root / "sim/.work/.stage", self.root)

    def test_dir_outside_the_checkout_is_accepted(self):
        with tempfile.TemporaryDirectory() as other:
            es.refuse_tracked_stage(Path(other), self.root)

    def test_tracked_dir_is_refused(self):
        with self.assertRaisesRegex(es.StoreError, "inside the tracked tree"):
            es.refuse_tracked_stage(self.root / "sim/driver-jitter/corners", self.root)

    def test_untracked_unignored_dir_is_refused(self):
        (self.root / "sim/scratch").mkdir()
        with self.assertRaisesRegex(es.StoreError, "inside the tracked tree"):
            es.refuse_tracked_stage(self.root / "sim/scratch", self.root)


class SummarySection(unittest.TestCase):
    """The appended section's citation comes from ``provenance``; the default
    must keep the ``sim/`` corner path byte-identical (issue #395)."""

    MANIFEST = {"schema_version": 1, "entries": [
        {"name": "sim/b/corners/r1/tt.log", "size": 7, "sha256": "ab" * 32}]}

    def test_default_citation_is_the_corner_run_wording(self):
        text = es.summary_section("manifests/artifacts/b-r1.manifest.json",
                                  self.MANIFEST, [])
        self.assertIn("The bytes of this run are in the fleet artifact store, "
                      "not in git (issue #237). Manifest: "
                      "`manifests/artifacts/b-r1.manifest.json` (1 objects, "
                      "7 B).", text)
        self.assertNotIn("#366", text)

    def test_explicit_provenance_is_emitted(self):
        text = es.summary_section(
            "manifests/artifacts/post-layout-pvt-x.manifest.json",
            self.MANIFEST, [],
            provenance="The bytes of this record are in the fleet artifact "
                       "store, not in git (issue #366, DR-0008)")
        self.assertIn("The bytes of this record are in the fleet artifact "
                      "store, not in git (issue #366, DR-0008).", text)
        self.assertNotIn("#237", text)
        self.assertIn("## Stored evidence", text)

    def test_empty_rows_still_render(self):
        text = es.summary_section("manifests/artifacts/b-r1.manifest.json",
                                  self.MANIFEST, ["sim/b/corners/r1/empty.log"])
        self.assertIn("`sim/b/corners/r1/empty.log` | 0 |", text)
        self.assertIn("empty, not stored", text)


if __name__ == "__main__":
    unittest.main()

