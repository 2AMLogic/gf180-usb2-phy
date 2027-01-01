"""`sim/se-receiver-mc/build_requests.py` builds from the bench it loaded (issue #618).

The builder used to reopen each source manifest after loading it, so the
request settings could come from different bytes than the validated bench.
The PDK is stubbed and the source benches are scratch copies: only what the
builder writes is under test, and nothing is dispatched.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "sim" / "se-receiver-mc" / "build_requests.py"

_spec = importlib.util.spec_from_file_location("se_receiver_mc_build", SCRIPT)
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)


class BuildRequestsManifestTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        design = self.tmp / "design.ngspice"
        design.write_text(".param sw_stat_mismatch = 0\n")
        pdk = SimpleNamespace(design_include=design, variant="gf180mcuD")
        self.sources = {}
        for side, src in build.SOURCES.items():
            self.sources[side] = self.tmp / "sources" / side / src.name
            shutil.copytree(src / "testbench", self.sources[side] / "testbench")
        for patcher in (mock.patch.object(build, "find_pdk", return_value=pdk),
                        mock.patch.object(build, "SOURCES", self.sources)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _build(self, name: str) -> dict[str, bytes]:
        work = self.tmp / name
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, build.main([str(work)]))
        return {p.relative_to(work).as_posix(): p.read_bytes()
                for p in sorted(work.rglob("*")) if p.is_file()}

    def test_every_variant_is_built_from_the_manifest_that_was_loaded(self):
        reference = self._build("reference")
        self.assertEqual(len(self.sources) * len(build.VARIANTS) * 2, len(reference))
        real_load = build.tb_mod.load

        def load_then_edit(src, *args, **kwargs):
            tb = real_load(src, *args, **kwargs)
            path = Path(src) / "testbench" / "tb.json"
            edited = dict(json.loads(path.read_text()), klt_supply_source="vedited", checks={})
            path.write_text(json.dumps(edited))
            return tb

        with mock.patch.object(build.tb_mod, "load", side_effect=load_then_edit):
            self.assertEqual(reference, self._build("edited-after-load"))

        requests = {name: json.loads(data) for name, data in self._build("fresh").items()
                    if name.endswith("request.json")}
        self.assertEqual(len(self.sources) * len(build.VARIANTS), len(requests))
        for name, request in requests.items():
            self.assertEqual(["vsup"], list(json.loads(reference[name])["corners"]["supply_v"]), name)
            self.assertEqual(["vedited"], list(request["corners"]["supply_v"]), name)
            self.assertTrue(all("limits" not in m for m in request["measurements"]), name)


if __name__ == "__main__":
    unittest.main()
