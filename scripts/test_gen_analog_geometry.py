#!/usr/bin/env python3
"""Geometry self-tests for ``gen_analog_layout.py``: body ties, body straps,
tap-pad anchors and on-grid origins.

The per-plan process isolation, ``--emit-block-report`` and ``bbox_um``
contracts of ``gen_analog_layout.py`` are pinned by ``test_gen_analog_layout``
(same directory); this module is the geometry suite that grew beside them.
Nothing here needs klt or the PDK: ``_KltPlanStub`` stands in for the only
``klayout_tools`` internal these cases reach.

Issue #346: LVS found every committed stream mismatching on the same three
things -- floating PMOS wells, an untied substrate, and a labelled port set
that was not the schematic's. All three are decided by
``_netlist_pin_map()`` / ``_write_pin_labels()``, so these cases pin that
contract, on synthetic plan/digest inputs:

  * every device body resolves to the net the schematic puts it on, and is
    tied through one of its group's own tap pads;
  * a group whose devices disagree on their body net is a reported problem,
    never a silent short, and a group with no tap pad is reported untied
    rather than tied to nothing;
  * the terminal map covers one-pin nets, which the plan's own ``nets[]``
    omits because there is nothing to route;
  * a tap pad takes its via on the port point, not inset like a full-height
    source/drain strip -- a 0.42um pad cannot hold an inset 0.26um via.

Issue #344: ``OriginOnGridTests`` pins ``_assert_origins_on_grid`` -- klt
0.9.0 places origins on-grid, so the generator asserts that instead of
snapping. Needs ``klayout.db``.

Issue #484: ``ScriptedTrackTests`` / ``RoutingHintTests`` pin the scripted
route's per-net track width -- a plan's ``routing.nets[<net>].width_um``
widens a scripted net's metal-3 track, drawn first in the gap under the
device row, two x-disjoint such tracks sharing one row, and every other
field of a ``routing.nets`` entry reported as un-honoured. A plan that
declares no width must route exactly as before (``test_without_a_declared_
width_nothing_moves``), which is what lets the four untouched analog
streams keep reproducing.

Issue #406: the body strap's two inputs become measurements, not assertions.
``StrapBodyPadsTests`` calls ``_strap_body_pads()`` directly on real klayout
geometry (skipped where ``klayout.db`` is not importable -- it needs the
boolean engine, not a stub; CI installs klayout-tools first):

  * a strap leg is measured against every leg drawn for an earlier group in
    the same run -- legs are accumulated explicitly instead of trusting
    KLayout's live-view regions (``klt_m1`` re-read the cell through lazy
    evaluation, an implementation detail, not a contract);
  * the tap-pad square is derived from the stream at each port coordinate
    and checked against ``PAD_SQUARE_UM``: drift is refused with a problem,
    not silently absorbed;
  * a tap pad with no metal-1 at its port is refused loudly, never silently
    falling back to the constant.

Usage:
    python3 scripts/test_gen_analog_geometry.py
Exit codes: 0 all cases behave as specified, 1 otherwise.
"""

from __future__ import annotations

import contextlib
import io
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import gen_analog_layout as gal  # noqa: E402
import gen_analog_routing as gar  # noqa: E402
from test_gen_analog_layout import _klayout_available  # noqa: E402


def _mos_ports(prefix: str = "U0", taps: int = 4) -> list[dict]:
    """``mos_array``-shaped ports: three terminals plus corner tap pads."""
    ports = [
        {"name": f"{prefix}_S", "x_um": 0.21, "y_um": 2.0, "direction_deg": 180},
        {"name": f"{prefix}_D", "x_um": 1.29, "y_um": 2.0, "direction_deg": 0},
        {"name": f"{prefix}_G", "x_um": 0.75, "y_um": 4.96, "direction_deg": 90},
    ]
    corners = [(-0.65, -0.86, 270), (-0.65, 6.28, 90), (2.15, -0.86, 270), (2.15, 6.28, 90)]
    for index, (x, y, direction) in enumerate(corners[:taps]):
        ports.append(
            {"name": f"TAP_PAD{index}", "x_um": x, "y_um": y, "direction_deg": direction}
        )
    return ports


class _KltPlanStub:
    """Stand in for the two ``layout_plan_execute`` internals
    ``_netlist_pin_map`` reads, so these cases need no klt install.

    The ``klayout_tools`` package entry itself is stubbed too when it is not
    already imported -- ``_netlist_pin_map()`` touches nothing else from it,
    so no klayout or PDK stubbing is needed. Both entries are restored on
    exit."""

    _NAMES = ("klayout_tools", "klayout_tools.layout_plan_execute")

    def __enter__(self):
        self.saved = tuple(sys.modules.get(name) for name in self._NAMES)
        if self.saved[0] is None:
            sys.modules["klayout_tools"] = types.ModuleType("klayout_tools")
        module = types.ModuleType("klayout_tools.layout_plan_execute")
        module._TERMINAL_SUFFIXES = {
            "mos_array": {"S": "S", "D": "D", "G": "G"},
            "res_array": {"A": "A", "B": "B"},
        }

        def owned(ports, suffix):
            marker = f"_{suffix}"
            return [p["name"] for p in ports if p["name"].endswith(marker)]

        module.device_owned_port_names = owned
        sys.modules["klayout_tools.layout_plan_execute"] = module
        return self

    def __exit__(self, *exc):
        for name, saved in zip(self._NAMES, self.saved):
            if saved is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = saved
        return False


class BodyTieTests(unittest.TestCase):
    """``_netlist_pin_map``: causes A and B of issue #346."""

    def setUp(self):
        self._klt = _KltPlanStub().__enter__()
        self.addCleanup(self._klt.__exit__, None, None, None)

    @staticmethod
    def _inputs(bodies=("VSS", "VDD"), taps=4):
        response = {
            "device_groups": [
                {"id": "mn_a", "generator": "mos_array",
                 "devices": [{"name": "NA", "device_class": "NFET"}]},
                {"id": "mp_a", "generator": "mos_array",
                 "devices": [{"name": "PA", "device_class": "PFET"}]},
            ]
        }
        compose = {
            "blocks": [
                {"id": "mn_a", "generator_report": {"ports": _mos_ports(taps=taps)}},
                {"id": "mp_a", "generator_report": {"ports": _mos_ports(taps=taps)}},
            ]
        }
        digest = {
            "devices": [
                {"name": "NA", "device_class": "NFET",
                 "terminals": {"S": "VSS", "D": "OUT", "G": "IN", "B": bodies[0]}},
                {"name": "PA", "device_class": "PFET",
                 "terminals": {"S": "VDD", "D": "OUT", "G": "IN", "B": bodies[1]}},
            ],
            "nets": [],
        }
        return response, compose, digest

    def test_every_drawn_tap_pad_is_tied_to_its_schematic_net(self):
        pin_map = gal._netlist_pin_map(*self._inputs())
        self.assertEqual(
            {net: [p["block"] for p in pins] for net, pins in pin_map["ties"].items()},
            {"VSS": ["mn_a"] * 4, "VDD": ["mp_a"] * 4},
        )
        self.assertEqual(pin_map["problems"], [])
        self.assertEqual(pin_map["untied"], [])
        for pins in pin_map["ties"].values():
            for pin in pins:
                self.assertTrue(pin["port"].startswith(gal.TAP_PAD_PREFIX))
        # Every drawn pad of the group appears exactly once, in a stable order.
        for pins in pin_map["ties"].values():
            self.assertEqual(
                [p["port"] for p in pins],
                [f"TAP_PAD{i}" for i in range(4)],
            )

    def test_a_pfet_group_ties_its_nwell_pads_too(self):
        # The n-well side: the same tie rule covers a pfet group's drawn
        # n-well pads -- one tie pin per drawn pad, not one per group.
        pin_map = gal._netlist_pin_map(*self._inputs())
        ports = {p["name"] for p in _mos_ports()}
        tied = {p["port"] for p in pin_map["ties"]["VDD"]}
        self.assertEqual(tied, {name for name in ports if name.startswith("TAP_PAD")})

    def test_the_escape_pad_is_still_a_bottom_facing_one(self):
        # The strap carries the group's pads to the rail through ONE escape
        # per group, and that escape keeps dropping straight into the bottom
        # channel: the bottom-facing pad nearest the group's x centre. The
        # tied SET is no longer all-bottom-facing -- the stub's two 90-facing
        # corner pads are tied too, which is what the old assertion could not
        # express.
        pin_map = gal._netlist_pin_map(*self._inputs())
        ports = {p["name"]: p for p in _mos_ports()}
        for pins in pin_map["ties"].values():
            by_block: dict[str, list[dict]] = {}
            for pin in pins:
                by_block.setdefault(pin["block"], []).append(ports[pin["port"]])
            for pad_ports in by_block.values():
                escape = gal._tap_pad_pin(pad_ports)
                self.assertIsNotNone(escape)
                self.assertEqual(ports[escape]["direction_deg"], 270)

    def test_terminal_map_covers_one_pin_nets(self):
        # 'IN' has a single terminal, so the plan's own nets[] omits it -- it
        # still has to be resolvable, or the port cannot be labelled.
        pin_map = gal._netlist_pin_map(*self._inputs())
        self.assertEqual(
            sorted(pin_map["terminals"]), ["IN", "OUT", "VDD", "VSS"]
        )
        self.assertEqual(
            [(p["block"], p["port"]) for p in pin_map["terminals"]["IN"]],
            [("mn_a", "U0_G"), ("mp_a", "U0_G")],
        )

    def test_disagreeing_bodies_are_a_problem_not_a_short(self):
        response, compose, digest = self._inputs()
        digest["devices"].append(
            {"name": "PB", "device_class": "PFET",
             "terminals": {"S": "VDD", "D": "OUT", "G": "IN", "B": "VPU_REG"}}
        )
        response["device_groups"][1]["devices"].append(
            {"name": "PB", "device_class": "PFET"}
        )
        pin_map = gal._netlist_pin_map(response, compose, digest)
        self.assertNotIn("VPU_REG", pin_map["ties"])
        self.assertNotIn("VDD", pin_map["ties"])
        self.assertEqual(len(pin_map["problems"]), 1)
        self.assertIn("mp_a", pin_map["problems"][0])

    def test_a_group_without_tap_pads_is_reported_untied(self):
        pin_map = gal._netlist_pin_map(*self._inputs(taps=0))
        self.assertEqual(pin_map["ties"], {})
        self.assertEqual(
            sorted((u["block"], u["net"]) for u in pin_map["untied"]),
            [("mn_a", "VSS"), ("mp_a", "VDD")],
        )
        self.assertEqual(pin_map["problems"], [])

    def test_a_resistors_second_terminal_is_not_a_body(self):
        response = {
            "device_groups": [
                {"id": "r_1", "generator": "res_array",
                 "devices": [{"name": "1", "device_class": "PPOLYF_U_1K"}]}
            ]
        }
        compose = {
            "blocks": [
                {"id": "r_1", "generator_report": {"ports": [
                    {"name": "R0_A", "x_um": 0.0, "y_um": 1.0, "direction_deg": 180},
                    {"name": "R0_B", "x_um": 4.0, "y_um": 1.0, "direction_deg": 0},
                ]}}
            ]
        }
        digest = {
            "devices": [
                {"name": "1", "device_class": "PPOLYF_U_1K",
                 "terminals": {"A": "VREF", "B": "VDD", "W": "VSS"}}
            ],
            "nets": [],
        }
        pin_map = gal._netlist_pin_map(response, compose, digest)
        # B is a wired terminal here, W is the body -- and with no tap pad of
        # its own it is reported untied, reaching ground through the shared
        # substrate the nfet groups tie.
        self.assertEqual(
            [(p["block"], p["port"]) for p in pin_map["terminals"]["VDD"]],
            [("r_1", "R0_B")],
        )
        self.assertEqual(pin_map["untied"], [{"block": "r_1", "net": "VSS"}])
        self.assertEqual(pin_map["ties"], {})


class BodyStrapTests(unittest.TestCase):
    """``_body_strap_boxes``: the perimeter rule, measured not asserted.

    ``mos_array`` draws every tap pad on the cell boundary -- pad columns at
    the left/right edges, pad rows across the bottom/top and down the sides
    -- so a strap confined to the pads' own coordinates cannot reach the
    device. These tests pin that confinement: no box covers a device port,
    and every pad is covered.
    """

    CORNER_PADS = [(-0.65, -0.86), (-0.65, 7.28), (1.93, -0.86), (1.93, 7.28)]
    # A tall mn_2dm-shaped group: corners plus mid-side pads.
    SIDE_PADS = [
        (-0.65, -0.86), (-0.65, 32.28), (1.93, -0.86), (1.93, 32.28),
        (-0.86, 15.71), (2.14, 15.71),
    ]
    DEVICE_PORTS = [(0.21, 2.0), (1.29, 2.0), (0.75, 4.96)]  # S, D, G

    @staticmethod
    def _covers(boxes, point):
        x, y = point
        return any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in boxes)

    def test_corner_pads_make_a_perimeter_ring(self):
        boxes = gal._body_strap_boxes(self.CORNER_PADS)
        self.assertEqual(len(boxes), 4)  # two verticals, two horizontals
        for pad in self.CORNER_PADS:
            self.assertTrue(self._covers(boxes, pad), pad)
        for port in self.DEVICE_PORTS:
            self.assertFalse(self._covers(boxes, port), port)

    def test_side_pads_ride_the_columns_and_never_cross_the_cell(self):
        boxes = gal._body_strap_boxes(self.SIDE_PADS)
        for pad in self.SIDE_PADS:
            self.assertTrue(self._covers(boxes, pad), pad)
        for port in self.DEVICE_PORTS:
            self.assertFalse(self._covers(boxes, port), port)
        # No horizontal at the side pads' own row: a strip across the cell
        # interior there would cross the source/drain strips of a tall cell.
        # (The perimeter verticals legitimately span the row; a horizontal
        # would be a thin box centred on it.)
        side_y = 15.71
        self.assertFalse(
            any(
                abs(y0 - (side_y - gal.WIRE_UM / 2)) < 1e-9
                and x0 < 0.5 < x1
                for x0, y0, x1, _ in boxes
            )
        )

    def test_collinear_pads_get_one_strip(self):
        boxes = gal._body_strap_boxes([(-0.65, -0.86), (1.93, -0.86)])
        self.assertEqual(len(boxes), 1)
        x0, y0, x1, y1 = boxes[0]
        self.assertEqual((x0, x1), (-0.65 - 0.14, 1.93 + 0.14))
        self.assertAlmostEqual(y1 - y0, gal.WIRE_UM)

    def test_a_single_pad_needs_nothing(self):
        self.assertEqual(gal._body_strap_boxes([(1.0, 1.0)]), [])
        self.assertEqual(gal._body_strap_boxes([]), [])

    def test_an_interior_column_never_reaches_the_device(self):
        pads = self.CORNER_PADS + [(0.4, 3.0)]  # between both columns and rows
        boxes = gal._body_strap_boxes(pads)
        for pad in pads:
            self.assertTrue(self._covers(boxes, pad), pad)
        for port in self.DEVICE_PORTS:
            self.assertFalse(self._covers(boxes, port), port)
        # The interior pad gets its own column, and that column is a pad band
        # (0.28 um wide), never a plate that could short across the device.
        column = [b for b in boxes if abs(b[0] - 0.26) < 1e-9]
        self.assertEqual(len(column), 1)
        x0, _, x1, _ = column[0]
        self.assertAlmostEqual(x1 - x0, gal.WIRE_UM)


class PinAnchorTests(unittest.TestCase):
    """A tap pad's via goes on the port point, a strip's is inset."""

    def test_tap_pad_pin_prefers_the_bottom_pad_nearest_the_centre(self):
        pads = [
            {"name": "TAP_PAD0", "x_um": -0.65, "y_um": -0.86, "direction_deg": 270},
            {"name": "TAP_PAD1", "x_um": -0.65, "y_um": 6.28, "direction_deg": 90},
            {"name": "TAP_PAD2", "x_um": 2.15, "y_um": -0.86, "direction_deg": 270},
            {"name": "TAP_PAD3", "x_um": 2.15, "y_um": 6.28, "direction_deg": 90},
            {"name": "TAP_PAD4", "x_um": 0.70, "y_um": -0.86, "direction_deg": 270},
        ]
        self.assertEqual(gal._tap_pad_pin(pads), "TAP_PAD4")
        self.assertIsNone(gal._tap_pad_pin([{"name": "U0_S", "x_um": 0.0}]))

    def test_anchor_rule(self):
        # A tap pad escapes down like a source/drain, but takes its via on
        # the port point the way a gate pad does: the pad is 0.42um square
        # and the via 0.26um, so an inset via would not fit inside it.
        self.assertEqual(gar._pin_anchor("U0_G"), ("top", "centre"))
        self.assertEqual(gar._pin_anchor("U0_S"), ("bottom", "inset"))
        self.assertEqual(gar._pin_anchor("R0_A"), ("bottom", "inset"))
        self.assertEqual(gar._pin_anchor("TAP_PAD0"), ("bottom", "centre"))
        self.assertEqual(gar._pin_anchor("TAP_PAD7"), ("bottom", "centre"))


@unittest.skipUnless(
    _klayout_available(),
    "needs the real klayout.db boolean engine (installed by CI's "
    "klayout-tools step; a bare lint host skips these)",
)
class OriginOnGridTests(unittest.TestCase):
    """``_assert_origins_on_grid`` (issue #344): klt 0.9.0 places origins
    on-grid, so the generator asserts it instead of snapping."""

    @staticmethod
    def _layout(origins_dbu):
        import klayout.db as kdb

        layout = kdb.Layout()
        layout.dbu = 0.001
        top = layout.create_cell("TOP")
        for i, (x, y) in enumerate(origins_dbu):
            child = layout.create_cell(f"dev{i}")
            top.insert(kdb.CellInstArray(child.cell_index(), kdb.Trans(kdb.Vector(x, y))))
        return layout, top

    def test_on_grid_passes(self):
        layout, top = self._layout([(0, 0), (5000, 10), (12345 // 5 * 5, -5)])
        gal._assert_origins_on_grid(layout, top)

    def test_off_grid_fails_naming_instance(self):
        layout, top = self._layout([(0, 0), (5003, 10)])
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            gal._assert_origins_on_grid(layout, top)
        self.assertIn("dev1", err.getvalue())
        self.assertNotIn("dev0", err.getvalue())

    @staticmethod
    def _one(trans, array=None):
        """TOP with one ``dev`` instance; ``array`` is ``(a, b, na, nb)``."""
        import klayout.db as kdb

        layout = kdb.Layout()
        layout.dbu = 0.001
        top = layout.create_cell("TOP")
        child = layout.create_cell("dev")
        if array is None:
            top.insert(kdb.CellInstArray(child.cell_index(), trans))
        else:
            a, b, na, nb = array
            top.insert(
                kdb.CellInstArray(
                    child.cell_index(), trans, kdb.Vector(*a), kdb.Vector(*b), na, nb
                )
            )
        return layout, top

    def _fails(self, layout, top):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            gal._assert_origins_on_grid(layout, top)
        return err.getvalue()

    def test_rotated_and_mirrored_origins_judged_on_displacement(self):
        import klayout.db as kdb

        for rot in range(4):
            for mirror in (False, True):
                with self.subTest(rot=rot, mirror=mirror):
                    gal._assert_origins_on_grid(
                        *self._one(kdb.Trans(rot, mirror, kdb.Vector(5000, -10)))
                    )
                    msg = self._fails(
                        *self._one(kdb.Trans(rot, mirror, kdb.Vector(5003, 10)))
                    )
                    self.assertIn("dev", msg)

    def test_on_grid_array_passes(self):
        import klayout.db as kdb

        gal._assert_origins_on_grid(
            *self._one(kdb.Trans(1, True, kdb.Vector(5000, 5)), ((10005, 0), (0, 20), 3, 2))
        )

    def test_off_grid_array_step_fails_though_base_is_on_grid(self):
        import klayout.db as kdb

        # base (5000, 5) is on-grid; the second column lands at x = 10003.
        msg = self._fails(
            *self._one(kdb.Trans(kdb.Vector(5000, 5)), ((5003, 0), (0, 20), 3, 2))
        )
        self.assertIn("dev at (10.003000, 0.005000)", msg)
        self.assertNotIn("(5.000000, 0.005000)", msg)


@unittest.skipUnless(
    _klayout_available(),
    "needs the real klayout.db boolean engine (installed by CI's "
    "klayout-tools step; a bare lint host skips these)",
)
class StrapBodyPadsTests(unittest.TestCase):
    """``_strap_body_pads`` called directly, on real klayout geometry.

    These are the first cases to exercise the strap's clearance path itself
    (the classes above pin the pure helpers it calls). They need the real
    ``klayout.db`` boolean engine, so they skip on a bare lint host and run
    wherever klayout is importable (CI installs klayout-tools before the
    unittest leg). Issue #406's two observations, pinned as contracts:

    * **cross-group leg clearance is measured**: two groups on different
      body nets, close enough that the second group's leg would pass 0.22 um
      from the first group's drawn leg, get that leg refused. On the
      pre-#406 generator this case passes too -- ``klt_m1`` turned out to
      be a live view, not a snapshot, so the old code already measured the
      clearance through KLayout's lazy regions. The test pins the invariant
      across klayout versions; the #406 fix stops relying on the
      implementation detail;
    * **the pad square is measured, not assumed**: a stream whose tap pads
      are not ``PAD_SQUARE_UM`` square is refused with a drift problem (the
      standard ``scripts/analog_erc.py`` holds itself to), its pads left
      their own escape stubs;
    * **a tap pad with no metal-1 at its port is refused loudly** -- never
      silently absorbed by falling back to the constant.
    """

    def _strap(self, groups, pad_size=None, padless_pads=()):
        """Run ``_strap_body_pads`` on a synthetic stream.

        ``groups`` is a list of ``(net, block, pads)`` with ``pads`` a list
        of ``(x, y)`` um tap-pad centres; each group also gets a ``U0_S``
        device port well outside its strap boxes, so the non-tap-port
        refusal never fires. ``pad_size`` is the drawn pad square (default
        the committed one); a pad named in ``padless_pads`` gets no
        metal-1 at all.

        Returns ``(strapped, problems, stats, ctx)``; ``ctx`` carries the
        built layout (``top``, ``geo``, ``layer``) so a case can measure the
        delivered metal instead of trusting the stats.
        """
        import klayout.db as kdb

        layout = kdb.Layout()
        layout.dbu = 0.001
        top = layout.create_cell("TOP")
        geo = gar._Geometry(layout)
        layer = layout.layer(*gal.M1)
        dev_m1 = kdb.Region()
        ports: dict[tuple[str, str], tuple[float, float]] = {}
        nets: list[dict] = []
        half = (pad_size or gal.PAD_SQUARE_UM) / 2.0
        for net, block, pads in groups:
            pins = []
            for i, (x, y) in enumerate(pads):
                name = f"TAP_PAD{i}"
                ports[(block, name)] = (x, y)
                pins.append({"block": block, "port": name})
                if (block, name) not in padless_pads:
                    dev_m1.insert(geo.box(x - half, y - half, x + half, y + half))
            ports[(block, "U0_S")] = (-9.0, -9.0)
            pins.append({"block": block, "port": "U0_S"})
            nets.append({"net": net, "pins": pins})
        return (
            *gal._strap_body_pads(geo, top, nets, ports, dev_m1),
            {"top": top, "geo": geo, "layer": layer},
        )

    def test_a_leg_is_measured_against_legs_drawn_for_earlier_groups(self):
        # The cross-group clearance invariant, on the adversarial fixture:
        # g_a (a four-pad ring) sorts first ("AAA" < "BBB"); its column leg
        # is cut by g_b's pads, and its mid-band piece lands at x in
        # [-0.14, 0.14]. g_b's column leg would then run 0.22 um from that
        # drawn piece (0.36 - 0.14) -- inside the WIRE_UM clearance every
        # checked leg honours. The measured contract: g_b's mid-band metal
        # is refused. Both groups end unstrapped (their rings are split by
        # the cuts), so their pads fall back to per-pad stubs -- the
        # fail-safe path.
        #
        # This fixture is deliberately closer than any mos_array arrangement
        # can draw (0.42 um pads cannot approach a 0.28 um leg strip this
        # tightly without cutting it first), and on the pre-#406 generator
        # it PASSES TOO -- `klt_m1` turned out to be a live view, not a
        # snapshot, so the old code already measured this clearance at
        # runtime. What the test pins is that the invariant no longer
        # depends on that KLayout implementation detail: with the legs
        # accumulated explicitly, an eagerly-materialising Region in some
        # future klayout cannot silently reopen the gap.
        import klayout.db as kdb

        strapped, problems, stats, ctx = self._strap(
            [
                ("AAA", "g_a", [(0.0, 0.0), (0.0, 3.0)]),
                ("BBB", "g_b", [(0.5, 0.0), (0.5, 3.0)]),
            ]
        )
        self.assertEqual(problems, [])
        self.assertEqual(strapped, set())
        self.assertEqual(stats["legs_drawn"], 5)
        self.assertEqual(stats["legs_dropped"], 0)
        self.assertEqual(stats["groups_strapped"], 2)
        self.assertEqual(stats["pad_square_um"], [[0.42, 0.42]])
        # The near-miss zone itself: g_b's strip (x in [0.36, 0.64]) between
        # its two pad rows must carry no strap metal at all -- the pieces
        # there sit closer than WIRE_UM to g_a's drawn mid-band leg. Read
        # back the actual top-cell metal, not the stats, so the assertion
        # measures the delivered geometry.
        drawn = kdb.Region(ctx["top"].begin_shapes_rec(ctx["layer"]))
        zone = kdb.Region(ctx["geo"].box(0.36, 0.21, 0.64, 2.79))
        self.assertTrue((drawn & zone).is_empty())

    def test_two_groups_far_apart_both_strap(self):
        # The accumulation must not over-block: a neighbour far outside any
        # sized band straps exactly as before the change, and the measured
        # pad square is recorded in the stats.
        _strapped, problems, stats, _ctx = self._strap(
            [
                ("AAA", "g_a", [(0.0, 0.0), (0.0, 3.0)]),
                ("BBB", "g_b", [(6.0, 0.0), (6.0, 3.0)]),
            ]
        )
        self.assertEqual(problems, [])
        self.assertEqual(stats["groups_strapped"], 2)
        self.assertEqual(stats["legs_drawn"], 2)
        self.assertEqual(stats["legs_dropped"], 0)
        self.assertEqual(stats["pad_square_um"], [[0.42, 0.42]])

    def test_a_pad_square_that_drifts_from_the_committed_size_is_refused(self):
        # The pad square is measured from the stream, not taken from the
        # constant: pads drawn 0.5 um square do not match PAD_SQUARE_UM, so
        # the group is refused with a drift problem -- naming both the
        # observed and the committed size -- and its pads are left their own
        # escape stubs. Never silently strapped with a carve-out sized for
        # the wrong square.
        strapped, problems, stats, _ctx = self._strap(
            [("AAA", "g_a", [(0.0, 0.0), (0.0, 3.0)])], pad_size=0.5
        )
        self.assertEqual(strapped, set())
        self.assertEqual(len(problems), 1)
        self.assertIn("g_a", problems[0])
        self.assertIn("0.5", problems[0])
        self.assertIn("0.42", problems[0])
        self.assertEqual(stats["legs_drawn"], 0)
        self.assertEqual(stats["groups_strapped"], 0)
        self.assertEqual(stats["pad_square_um"], [[0.5, 0.5]])

    def test_a_tap_pad_with_no_metal1_at_its_port_is_refused_loudly(self):
        # No silent fallback to PAD_SQUARE_UM: a port with nothing drawn on
        # it is a generator this rule does not understand, so the group is
        # refused and the missing metal reported by port name.
        strapped, problems, stats, _ctx = self._strap(
            [("AAA", "g_a", [(0.0, 0.0), (0.0, 3.0)])],
            padless_pads={("g_a", "TAP_PAD1")},
        )
        self.assertEqual(strapped, set())
        self.assertEqual(len(problems), 1)
        self.assertIn("g_a", problems[0])
        self.assertIn("TAP_PAD1", problems[0])
        self.assertEqual(stats["legs_drawn"], 0)
        self.assertEqual(stats["groups_strapped"], 0)


def _track_fixture(kdb, names, *, bar=True):
    """A row of source/drain-strip devices over an optional resistor bar.

    Returns ``(geo, top, nets, ports, dev_m1)`` in the shape
    ``_route_scripted`` consumes: one device per name, its ``U0_D`` pin the
    only pin of that net, and -- with ``bar`` -- the lowest net's bar pin.
    """
    layout = kdb.Layout()
    layout.dbu = 0.0005
    geo = gar._Geometry(layout)
    top = layout.create_cell("top")
    m1 = layout.layer(*gar.M1)
    device = layout.create_cell("device")
    device.shapes(m1).insert(geo.box(0.0, 0.0, 0.42, 30.0))
    device.shapes(m1).insert(geo.box(0.86, 0.0, 1.28, 30.0))
    nets = []
    ports = {}
    for index, name in enumerate(names):
        x = 10.0 + 5.74 * index
        top.insert(
            kdb.CellInstArray(device.cell_index(), kdb.Trans(geo.d(x), geo.d(9.23)))
        )
        ports[(f"d{index}", "U0_D")] = (x + 1.07, 24.23)
        nets.append(
            {
                "net": name,
                "routed": False,
                "pins": [{"block": f"d{index}", "port": "U0_D"}],
            }
        )
    if bar:
        resistor = layout.create_cell("resistor")
        resistor.shapes(m1).insert(geo.box(0.0, 0.0, 60.0, 2.0))
        top.insert(
            kdb.CellInstArray(resistor.cell_index(), kdb.Trans(geo.d(-48.0), 0))
        )
        ports[("r0", "R0_B")] = (11.5, 1.0)
        nets[-1]["pins"].append({"block": "r0", "port": "R0_B"})
    return geo, top, nets, ports, gar._device_region(geo, top, gar.M1)


@unittest.skipUnless(_klayout_available(), "needs the real klayout.db")
class ScriptedTrackTests(unittest.TestCase):
    """``_route_scripted`` honours a plan's per-net ``routing.nets``
    ``width_um`` on the net's metal-3 track (issue #484).

    The driver's two internal output nets carry the whole 50 pF load
    current, and the scripted route drew them like every other net: a
    0.28 um track at the depth their alphabetical name happened to get, so
    each stub ran the full depth of that channel. A net whose plan declares
    a width is drawn first,
    its track widened to that width and placed in the gap between the
    device row and whatever sits below it, so its stubs are the shortest;
    two such tracks that clear each other in x share one row. Nothing else
    moves: a plan that declares no width keeps the legacy pitch, origin
    and order byte for byte, which is what keeps the four other committed
    streams reproducing."""

    def test_a_declared_width_net_is_drawn_first_on_a_wide_track(self):
        import klayout.db as kdb

        geo, top, nets, ports, dev_m1 = _track_fixture(
            kdb, ["A_FIRST", "M_MIDDLE", "Z_OUTINT"]
        )
        # The legacy channel origin, read before anything is drawn.
        legacy_origin = gar._snap(top.bbox().bottom * geo.dbu - gar.CHANNEL_MARGIN_UM)
        routed = gar._route_scripted(
            geo, top, nets, ports, dev_m1=dev_m1, widths={"Z_OUTINT": 3.0}
        )
        self.assertEqual(routed["problems"], [])
        wide = routed["nets"]["Z_OUTINT"]
        self.assertEqual(wide["track_width_um"], 3.0)
        # The wide track sits one channel margin under the row most of the
        # net's pins leave from -- its drain, not the lone bar head further
        # down -- which is above the top-cell-bbox origin the narrow nets
        # keep (the bar's bottom).
        lowest_landing = 9.23 + gar.PIN_VIA_INSET_UM
        expected = gar._snap(lowest_landing - gar.CHANNEL_MARGIN_UM)
        self.assertEqual(wide["tracks_um"]["bottom"], expected)
        self.assertGreater(expected, legacy_origin)
        # Every later bottom track starts below the wide one, clear by the
        # legacy pitch's spacing, and the alphabetical order survives among
        # the narrow nets.
        first = routed["nets"]["A_FIRST"]
        middle = routed["nets"]["M_MIDDLE"]
        self.assertLessEqual(
            first["tracks_um"]["bottom"] + gar.WIRE_UM / 2,
            expected - 3.0 / 2 - (gar.TRACK_PITCH_UM - gar.WIRE_UM) + 1e-9,
        )
        self.assertLess(
            middle["tracks_um"]["bottom"],
            first["tracks_um"]["bottom"],
        )
        # Read the delivered geometry back: the wide net's metal-3 track is
        # 3.0 um tall and spans its bar head to its drain, and its metal-2
        # stubs stay at the minimum width.
        m3 = geo.region(top, gar.M3).merged()
        tall = [p for p in m3.each() if abs(p.bbox().height() * geo.dbu - 3.0) < 1e-9]
        self.assertEqual(len(tall), 1)
        track = tall[0].bbox()
        self.assertAlmostEqual(track.bottom * geo.dbu, expected - 1.5, places=9)
        self.assertAlmostEqual(track.top * geo.dbu, expected + 1.5, places=9)
        self.assertLessEqual(track.left * geo.dbu, 11.5)
        self.assertGreaterEqual(track.right * geo.dbu, 22.55)
        m2 = geo.region(top, gar.M2).merged()
        stub_zone = kdb.Region(geo.box(22.55 - 1.0, expected + 1.5, 22.55 + 1.0, 9.53))
        stubs = list((m2 & stub_zone).each())
        self.assertEqual(len(stubs), 1)
        self.assertAlmostEqual(stubs[0].bbox().width() * geo.dbu, gar.WIRE_UM)
        # And the row is still one conductor per net, nothing shorted.
        check = gar._connectivity(geo, top, nets, ports)
        self.assertEqual(check["shorts"], [])
        self.assertTrue(all(check["routed"].values()), check["routed"])

    def test_the_stub_leaves_from_the_pin_and_lands_on_the_wide_track(self):
        import klayout.db as kdb

        geo, top, nets, ports, dev_m1 = _track_fixture(kdb, ["A_FIRST", "Z_OUTINT"])
        routed = gar._route_scripted(
            geo, top, nets, ports, dev_m1=dev_m1, widths={"Z_OUTINT": 3.0}
        )
        self.assertEqual(routed["problems"], [])
        track_y = routed["nets"]["Z_OUTINT"]["tracks_um"]["bottom"]
        centres = [
            (s.bbox().center().x * geo.dbu, s.bbox().center().y * geo.dbu)
            for s in geo.region(top, gar.VIA2).merged().each()
        ]
        # One via-2 per stub of the wide net lands on the wide track: its
        # drain, and the bar head, whose stub now runs *up* to a track
        # above it. The other net's via-2 stays on its own track.
        on_wide = [(x, y) for x, y in centres if abs(x - 16.81) < 0.01 or abs(x - 11.5) < 0.01]
        self.assertEqual(len(on_wide), 2)
        for _x, y in on_wide:
            self.assertAlmostEqual(y, track_y, places=6)
        others = [(x, y) for x, y in centres if (x, y) not in on_wide]
        self.assertEqual(len(others), 1)
        self.assertLess(others[0][1], track_y - 1.5)

    def test_without_a_declared_width_nothing_moves(self):
        import klayout.db as kdb

        names = ["C_LAST", "A_FIRST", "B_MIDDLE"]
        geo, top, nets, ports, dev_m1 = _track_fixture(kdb, names)
        # Read the origin before routing: the tracks themselves extend the
        # top cell downwards once drawn.
        y_low = top.bbox().bottom * geo.dbu - gar.CHANNEL_MARGIN_UM
        routed = gar._route_scripted(geo, top, nets, ports, dev_m1=dev_m1)
        self.assertEqual(routed["problems"], [])
        # Legacy origin: the top-cell bbox (the bar's bottom), not the device
        # metal; legacy pitch; legacy alphabetical order; no width recorded.
        for k, name in enumerate(sorted(names)):
            entry = routed["nets"][name]
            self.assertNotIn("track_width_um", entry)
            self.assertEqual(
                entry["tracks_um"]["bottom"],
                gar._snap(y_low - k * gar.TRACK_PITCH_UM),
            )

    def test_widths_wider_than_wide_route_in_descending_width_order(self):
        import klayout.db as kdb

        geo, top, nets, ports, dev_m1 = _track_fixture(
            kdb, ["A_FIRST", "B_SECOND", "C_THIRD"], bar=False
        )
        routed = gar._route_scripted(
            geo, top, nets, ports, dev_m1=dev_m1, widths={"B_SECOND": 3.0, "A_FIRST": 5.0}
        )
        self.assertEqual(routed["problems"], [])
        ys = {name: entry["tracks_um"]["bottom"] for name, entry in routed["nets"].items()}
        self.assertGreater(ys["A_FIRST"], ys["B_SECOND"])
        self.assertLess(ys["C_THIRD"], ys["B_SECOND"])
        # Each track clears the one above it by the legacy spacing.
        self.assertAlmostEqual(
            ys["A_FIRST"] - 5.0 / 2 - (gar.TRACK_PITCH_UM - gar.WIRE_UM) - 3.0 / 2,
            ys["B_SECOND"],
            places=9,
        )

    def test_two_declared_width_nets_that_clear_in_x_share_one_track_row(self):
        import klayout.db as kdb

        # The driver's two output nets sit in x-disjoint clusters: both then
        # get the row next to the devices, so their stubs -- and the arms
        # klt's star charges them -- are the same length.
        geo, top, nets, ports, dev_m1 = _track_fixture(
            kdb, ["A_OUT", "B_OUT", "C_NARROW"], bar=False
        )
        routed = gar._route_scripted(
            geo, top, nets, ports, dev_m1=dev_m1, widths={"A_OUT": 3.0, "B_OUT": 3.0}
        )
        self.assertEqual(routed["problems"], [])
        a, b, c = (routed["nets"][name] for name in ("A_OUT", "B_OUT", "C_NARROW"))
        expected = gar._snap(9.23 + gar.PIN_VIA_INSET_UM - gar.CHANNEL_MARGIN_UM)
        self.assertEqual(a["tracks_um"]["bottom"], expected)
        self.assertEqual(b["tracks_um"]["bottom"], expected)
        # The narrow net that follows starts under the shared row.
        self.assertAlmostEqual(
            c["tracks_um"]["bottom"],
            gar._snap(
                expected
                - 1.5
                - (gar.TRACK_PITCH_UM - gar.WIRE_UM)
                - gar.WIRE_UM / 2
            ),
            places=9,
        )
        tracks = sorted(
            (p.bbox().left * geo.dbu, p.bbox().right * geo.dbu)
            for p in geo.region(top, gar.M3).merged().each()
            if abs(p.bbox().bottom * geo.dbu - (expected - 1.5)) < 1e-9
        )
        self.assertEqual(len(tracks), 2)
        (a0, a1), (b0, b1) = tracks
        self.assertAlmostEqual(a0, 11.07 - gar.END_EXT_UM, places=9)
        self.assertAlmostEqual(b1, 16.81 + gar.END_EXT_UM, places=9)
        self.assertGreaterEqual(b0 - a1, gar.TRACK_PITCH_UM - gar.WIRE_UM)
        check = gar._connectivity(geo, top, nets, ports)
        self.assertEqual(check["shorts"], [])
        self.assertTrue(all(check["routed"].values()), check["routed"])

    def test_declared_width_nets_that_might_touch_keep_separate_rows(self):
        import klayout.db as kdb

        # Here the second wide net also owns the bar head 0.57 um from the
        # first net's drain column, so the two tracks would end 0.15 um
        # apart: closer than the track spacing, so the rows stay separate.
        geo, top, nets, ports, dev_m1 = _track_fixture(kdb, ["A_OUT", "B_OUT"])
        routed = gar._route_scripted(
            geo, top, nets, ports, dev_m1=dev_m1, widths={"A_OUT": 3.0, "B_OUT": 3.0}
        )
        self.assertEqual(routed["problems"], [])
        a = routed["nets"]["A_OUT"]["tracks_um"]["bottom"]
        b = routed["nets"]["B_OUT"]["tracks_um"]["bottom"]
        self.assertNotEqual(a, b)
        self.assertAlmostEqual(
            b, gar._snap(a - 1.5 - (gar.TRACK_PITCH_UM - gar.WIRE_UM) - 1.5), places=9
        )
        check = gar._connectivity(geo, top, nets, ports)
        self.assertEqual(check["shorts"], [])
        self.assertTrue(all(check["routed"].values()), check["routed"])

    def test_a_declared_width_that_is_not_a_width_is_refused(self):
        import klayout.db as kdb

        geo, top, nets, ports, dev_m1 = _track_fixture(kdb, ["A_FIRST", "Z_OUTINT"])
        for bad in (0.0, -1.0, float("nan"), 0.1):
            with self.subTest(width=bad):
                copy = [dict(net, pins=list(net["pins"])) for net in nets]
                with self.assertRaises(ValueError):
                    gar._route_scripted(
                        geo, top, copy, ports, dev_m1=dev_m1, widths={"Z_OUTINT": bad}
                    )

    def _gate_fixture(self, kdb):
        geo, top, nets, ports, dev_m1 = _track_fixture(kdb, ["A_GATE", "B_GATE"], bar=False)
        for index, net in enumerate(nets):
            block = net["pins"][0]["block"]
            ports[(block, "U0_G")] = ports[(block, "U0_D")]
            net["pins"] = [{"block": block, "port": "U0_G"}]
        return geo, top, nets, ports, dev_m1

    def test_a_declared_width_top_track_is_drawn_that_wide_with_clearance(self):
        import klayout.db as kdb

        geo, top, nets, ports, dev_m1 = self._gate_fixture(kdb)
        y_high = top.bbox().top * geo.dbu + gar.CHANNEL_MARGIN_UM
        routed = gar._route_scripted(
            geo, top, nets, ports, dev_m1=dev_m1, widths={"A_GATE": 3.0}
        )
        self.assertEqual(routed["problems"], [])
        wide = routed["nets"]["A_GATE"]
        narrow = routed["nets"]["B_GATE"]
        self.assertEqual(wide["track_width_um"], 3.0)
        # Read the delivered metal-3 back: the declared track is 3.0 um tall.
        m3 = geo.region(top, gar.M3).merged()
        heights = sorted(p.bbox().height() * geo.dbu for p in m3.each())
        self.assertAlmostEqual(heights[-1], 3.0, places=9)
        centre = wide["tracks_um"]["top"]
        tall = [p for p in m3.each() if abs(p.bbox().height() * geo.dbu - 3.0) < 1e-9]
        self.assertEqual(len(tall), 1)
        self.assertAlmostEqual(tall[0].bbox().center().y * geo.dbu, centre, places=3)
        # It grows upward from the fixed track's lower edge, and the next
        # track clears its top edge by the legacy spacing.
        self.assertAlmostEqual(centre - 1.5, y_high - gar.WIRE_UM / 2, places=3)
        self.assertGreaterEqual(
            narrow["tracks_um"]["top"] - gar.WIRE_UM / 2,
            centre + 1.5 + gar.TRACK_CLEARANCE_UM - 1e-3,
        )
        check = gar._connectivity(geo, top, nets, ports)
        self.assertEqual(check["shorts"], [])

    def test_a_width_hint_on_an_already_routed_net_is_not_validated(self):
        import klayout.db as kdb

        geo, top, nets, ports, dev_m1 = _track_fixture(kdb, ["A_FIRST", "Z_OUTINT"])
        nets[0]["routed"] = True
        # 0.23 um is below the metal-3 minimum, but klt drew this net.
        routed = gar._route_scripted(
            geo, top, nets, ports, dev_m1=dev_m1, widths={"A_FIRST": 0.23}
        )
        self.assertNotIn("A_FIRST", routed["nets"])
        with self.assertRaises(ValueError):
            gar._route_scripted(
                geo, top, nets, ports, dev_m1=dev_m1,
                widths={"A_FIRST": 0.23, "Z_OUTINT": 0.23},
            )
        with self.assertRaises(ValueError):
            gar._route_scripted(
                geo, top, nets, ports, dev_m1=dev_m1,
                widths={"A_FIRST": 0.23}, force={"A_FIRST"},
            )


class RoutingHintTests(unittest.TestCase):
    """The plan's ``routing.nets`` entries split into what a scripted route
    can honour and what it cannot (issue #484)."""

    def test_only_width_is_honoured_and_the_rest_is_reported(self):
        widths, unsupported = gar.scripted_width_hints(
            {
                "layer_role": "metal",
                "width_um": 0.23,
                "nets": {
                    "DP_OUTINT": {"width_um": 3.0},
                    "VDD": {"layer_role": "metal3", "width_um": 2.0},
                    "TXOE": {"waypoints_um": [[0.0, 0.0, "metal3"], [5.0, 0.0, "metal3"]]},
                },
            }
        )
        self.assertEqual(widths, {"DP_OUTINT": 3.0, "VDD": 2.0})
        self.assertEqual(unsupported, {"VDD": ["layer_role"], "TXOE": ["waypoints_um"]})

    def test_no_nets_block_means_no_widths(self):
        self.assertEqual(gar.scripted_width_hints(None), ({}, {}))
        self.assertEqual(gar.scripted_width_hints({}), ({}, {}))
        self.assertEqual(gar.scripted_width_hints({"nets": {}}), ({}, {}))
        self.assertEqual(
            gar.scripted_width_hints({"layer_role": "metal", "width_um": 0.23}), ({}, {})
        )


if __name__ == "__main__":
    unittest.main()
