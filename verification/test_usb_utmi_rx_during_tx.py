"""cocotb characterisation of what `rtl/usb_utmi_phy.v`'s receiver reports
while the device itself transmits, and at the turnaround (issue #580;
`spec/decisions/0003`, gate 3 asks for this trace of the baseline).

This records the behaviour of the present 12 MHz pipeline. It is not a
requirement on it: the receive path is not gated by `txoe`, and these tests
assert the clock counts that follow from that so a later change is noticed.

Line model (the counts depend on it): one `txdp`/`txdm` value per clock
cell, copied to `rxdp`/`rxdm` at the falling edge in the middle of the same
cell, so the PHY samples it at the rising edge that ends the cell. No wire,
driver or receiver delay is added, and no skew between the two lines.

Clock numbering: clock 0 is the first cell with `txoe` high (the first SYNC
K on the wire). An output "rises at clock n" when it first reads 1 in cell n
(sampled at the cell's falling edge) and "falls at clock n" when it first
reads 0 again.

A separate module from `test_usb_utmi_phy.py` for the reason
`test_usb_utmi_txoe.py` gives: that file's hash is pinned by live records and
it is replayed against the gate-level netlists. Its helpers are imported.

This file is *input* to `klt functional-verification` (see
`request-usb-utmi-rx-during-tx.json`), not a pytest module.
"""

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge

import test_usb_utmi_phy as base
from test_usb_utmi_phy import (
    J_CELL,
    K_CELL,
    SE0_CELL,
    _good_body,
    _reset,
    _rx_frame_cells,
    _start_clock,
)

# The three device packets whose receive-side trace is recorded.
PACKETS = {
    "one byte": [0x55],
    "bit stuffing": [0x00, 0xFF, 0xFF, 0x3C, 0x01],
    "long": [(7 * i + 3) & 0xFF for i in range(64)],
}

# The recorded trace, in clocks (see "Clock numbering" above).
#   ready:     clocks at which TxReady reads 1 while txoe is high
#   se0:       first of the two transmitted SE0 cells
#   txoe_fall: first clock with txoe low again
#   active:    (RxActive rise, RxActive fall)
#   valid:     clocks at which RxValid pulses (each pulse is one clock)
# RxError never reads 1 for any of these packets.
EXPECTED = {
    "one byte": {
        "ready": [14],
        "se0": 16,
        "txoe_fall": 19,
        "active": (10, 20),
        "valid": [19],
    },
    "bit stuffing": {
        "ready": [14, 23, 32, 40, 48],
        "se0": 50,
        "txoe_fall": 53,
        "active": (10, 54),
        "valid": [19, 28, 37, 45, 53],
    },
    # 64 bytes: one every 8 clocks, plus 2 stuff bits inside the 37th.
    "long": {
        "ready": [14 + 8 * i for i in range(36)] + [304 + 8 * i for i in range(28)],
        "se0": 522,
        "txoe_fall": 525,
        "active": (10, 526),
        "valid": [19 + 8 * i for i in range(36)] + [309 + 8 * i for i in range(28)],
    },
}

# Host packet for the turnaround: several bytes, with bit stuffing.
HOST_PAYLOAD = [0x69, 0xFF, 0x00, 0xFC]

# Gaps swept: idle J bit times between the last cell of the device's EOP (its
# J bit, the last cell with txoe high) and the host's first SYNC K.
GAPS = range(0, 17)
# Per device packet: the line level of its last data cell (the cell before the
# first SE0), and the smallest swept gap from which every gap receives the host
# packet whole. After a packet that ends on K, the J of its EOP decodes as a 0;
# at gap 0 that 0 runs straight into the SYNC's seven 0s, and usb_sync_detector
# holds its match through the extra 0 (issue #582).
LAST_LEVEL = {"one byte": K_CELL, "bit stuffing": J_CELL, "long": K_CELL}
MIN_WHOLE_GAP = {"one byte": 0, "bit stuffing": 0, "long": 0}

HOST_TAIL = 14  # idle J cells after the host's EOP


def _new_trace():
    return {"active": [], "error": [], "valid": [], "bytes": [], "cells": []}


def _rises(samples):
    return [i for i, v in enumerate(samples) if v and (i == 0 or not samples[i - 1])]


def _falls(samples):
    return [i for i in range(1, len(samples)) if samples[i - 1] and not samples[i]]


async def _trace_device_packet(dut, payload):
    """Send `payload` looped back and return the per-clock record, aligned so
    index 0 is clock 0."""
    cycles = 12 * len(payload) + 60
    mon = {"txoe": [], "ready": [], "valid": []}

    async def monitor():
        for _ in range(cycles):
            await FallingEdge(dut.clk)
            mon["txoe"].append(int(dut.txoe.value))
            mon["ready"].append(int(dut.TxReady.value))
            mon["valid"].append(int(dut.RxValid.value))

    task = cocotb.start_soon(monitor())
    result = await base._drive_packets(dut, [payload], cycles)
    await task

    t0 = mon["txoe"].index(1)
    out = {k: v[t0:] for k, v in mon.items()}
    out["dpdm"] = result["dpdm"][t0:]
    out["active"] = result["rx_active"][t0:]
    out["error"] = result["rx_error"][t0:]
    out["bytes"] = result["rx_bytes"]
    assert not any(result["rx_active"][:t0]), "RxActive high before the packet"
    return out


@cocotb.test()
async def test_rx_outputs_during_own_transmission(dut):
    """RxActive, RxValid and RxError against txoe and TxReady, for a one-byte
    packet, a packet with bit stuffing and a long packet."""
    await _start_clock(dut)
    for name, payload in PACKETS.items():
        await _reset(dut)
        t = await _trace_device_packet(dut, payload)

        txoe_fall = _falls(t["txoe"])
        assert len(txoe_fall) == 1, f"{name}: txoe pulses {txoe_fall}"
        txoe_fall = txoe_fall[0]
        ready = [i for i in range(txoe_fall) if t["ready"][i]]
        valid = [i for i, v in enumerate(t["valid"]) if v]
        se0 = t["dpdm"].index(SE0_CELL)
        rise, fall = _rises(t["active"]), _falls(t["active"])
        errors = [i for i, v in enumerate(t["error"]) if v]
        dut._log.info(
            f"{name}: ready={ready} se0={se0} txoe_fall={txoe_fall} "
            f"active_rise={rise} active_fall={fall} valid={valid} error={errors}"
        )

        assert t["bytes"] == payload, f"{name}: received {t['bytes']}"
        assert errors == [], f"{name}: RxError at {errors}"
        assert len(rise) == 1 and len(fall) == 1, f"{name}: RxActive {rise} {fall}"

        got = {
            "ready": ready,
            "se0": se0,
            "txoe_fall": txoe_fall,
            "active": (rise[0], fall[0]),
            "valid": valid,
        }
        assert got == EXPECTED[name], f"{name}: {got} != {EXPECTED[name]}"


async def _turnaround(dut, payload, gap, remove_eop=False):
    """One device packet looped back, then a host packet whose first SYNC K
    follows the last cell of the device's EOP by `gap` idle J bit times.

    With `remove_eop` the line model puts J on rxdp/rxdm in place of the
    device's two SE0 cells. Returns (trace, txoe_fall): the per-clock receive
    outputs from clock 0, and the clock at which txoe fell, which is also the
    first cell the host drives.
    """
    await _reset(dut)
    trace = _new_trace()
    sent = 0
    clock = -1
    substituted = 0
    for _ in range(12 * len(payload) + 60):
        dut.TxValid.value = int(sent < len(payload))
        dut.DataOut.value = payload[sent] if sent < len(payload) else 0
        accept = sent < len(payload) and int(dut.TxReady.value)
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        if accept:
            sent += 1
        txoe = int(dut.txoe.value)
        if clock < 0 and not txoe:
            continue
        clock += 1
        trace["active"].append(int(dut.RxActive.value))
        trace["error"].append(int(dut.RxError.value))
        trace["valid"].append(int(dut.RxValid.value))
        if trace["valid"][-1]:
            trace["bytes"].append(int(dut.DataIn.value))
        if not txoe:
            break
        line = (int(dut.txdp.value), int(dut.txdm.value))
        if remove_eop and line == SE0_CELL:
            line = J_CELL
            substituted += 1
        dut.rxdp.value, dut.rxdm.value = line
    else:
        raise AssertionError("txoe never fell")
    assert substituted == (2 if remove_eop else 0), f"substituted {substituted}"

    cells = ([J_CELL] * gap + _rx_frame_cells(_good_body(HOST_PAYLOAD))
             + [J_CELL] * HOST_TAIL)
    await base._drive_rx_cells(dut, cells, trace)
    return trace, clock


def _packets(trace):
    """(rise, fall, bytes) of each RxActive episode; fall is None if open."""
    falls = _falls(trace["active"])
    out = []
    for n, rise in enumerate(_rises(trace["active"])):
        fall = falls[n] if n < len(falls) else None
        stop = len(trace["active"]) if fall is None else fall
        valid = [i for i, v in enumerate(trace["valid"]) if v]
        data = [trace["bytes"][k] for k, i in enumerate(valid) if rise <= i < stop]
        out.append((rise, fall, data))
    return out


def _host_packet_received_whole(trace, device_payload):
    """True when the receiver reports exactly two packets, the device's own
    and then the host's with every byte, both closed, and no RxError."""
    packets = _packets(trace)
    return (
        not any(trace["error"])
        and [p[2] for p in packets] == [device_payload, HOST_PAYLOAD]
        and packets[-1][1] is not None
    )


@cocotb.test()
async def test_turnaround_sweep(dut):
    """Host packets at gaps of 0 idle bit times after txoe falls and upward:
    every byte is checked at each gap, and the smallest gap from which the
    packet is received whole is asserted. Below it, the host packet produces
    no RxActive at all."""
    await _start_clock(dut)
    for name, payload in PACKETS.items():
        await _reset(dut)
        dpdm = (await _trace_device_packet(dut, payload))["dpdm"]
        assert dpdm[dpdm.index(SE0_CELL) - 1] == LAST_LEVEL[name], name
        whole = []
        for gap in GAPS:
            trace, txoe_fall = await _turnaround(dut, payload, gap)
            if not _host_packet_received_whole(trace, payload):
                dut._log.info(f"{name}: gap {gap}: {_packets(trace)}")
                # The only loss mode seen: the host packet is missed whole.
                assert [p[2] for p in _packets(trace)] == [payload], name
                assert not any(trace["error"]), f"{name} gap {gap}: RxError"
                continue
            whole.append(gap)
            (_, own_fall, _), (host_rise, _, _) = _packets(trace)
            assert own_fall == txoe_fall + 1, f"{name} gap {gap}: {own_fall}"
            # RxActive rises for the host packet 10 clocks after its first K,
            # the same as for the device's own packet.
            assert host_rise == txoe_fall + gap + 10, (
                f"{name} gap {gap}: host RxActive rise {host_rise - txoe_fall}"
            )
        assert whole == list(range(MIN_WHOLE_GAP[name], GAPS.stop)), (
            f"{name}: host packet received whole at gaps {whole}"
        )


@cocotb.test()
async def test_turnaround_without_device_eop_loses_host_packet(dut):
    """Negative control: with J in place of the device's SE0 cells the
    receiver never closes the device's packet, so at no swept gap does the
    host packet arrive as a packet."""
    await _start_clock(dut)
    for name, payload in PACKETS.items():
        for gap in GAPS:
            trace, txoe_fall = await _turnaround(dut, payload, gap, remove_eop=True)
            what = f"{name} gap {gap}"
            assert not _host_packet_received_whole(trace, payload), what
            packets = _packets(trace)
            assert len(packets) == 1, f"{what}: {packets}"
            # Still in the device's packet when the host's SYNC has ended.
            assert all(trace["active"][10:txoe_fall + gap + 8]), what


@cocotb.test()
async def test_host_packet_at_gap_0_after_host_packet(dut):
    """Two host packets with no idle cell between the first one's EOP and the
    second's SYNC, the first ending on K or on J (issue #582). Both are
    received whole."""
    await _start_clock(dut)
    seen = set()
    for name, payload in PACKETS.items():
        await _reset(dut)
        first = _rx_frame_cells(_good_body(payload))
        seen.add(first[first.index(SE0_CELL) - 1])
        trace = _new_trace()
        await base._drive_rx_cells(
            dut,
            [J_CELL] * HOST_TAIL + first + _rx_frame_cells(_good_body(HOST_PAYLOAD)) + [J_CELL] * HOST_TAIL,
            trace,
        )
        assert not any(trace["error"]), f"{name}: RxError"
        packets = _packets(trace)
        assert [p[2] for p in packets] == [payload, HOST_PAYLOAD], f"{name}: {packets}"
        assert packets[-1][1] is not None, f"{name}: second packet left open"
    assert seen == {J_CELL, K_CELL}, f"first packets end on {seen}"


async def _abort(dut, payload, at, hold):
    """Looped-back transmission of `payload` with UTMI Reset raised in clock
    `at` for `hold` clocks, idle, then a host packet."""
    await _reset(dut)
    trace = _new_trace()
    txoe_trace = []
    sent = 0
    clock = -1
    for _ in range(at + hold + 40):
        in_reset = clock >= at and clock < at + hold
        dut.Reset.value = int(in_reset)
        offer = sent < len(payload) and clock < at
        dut.TxValid.value = int(offer)
        dut.DataOut.value = payload[sent] if offer else 0
        accept = offer and int(dut.TxReady.value)
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        if accept:
            sent += 1
        if clock < 0 and not int(dut.txoe.value):
            continue
        clock += 1
        txoe_trace.append(int(dut.txoe.value))
        trace["active"].append(int(dut.RxActive.value))
        trace["error"].append(int(dut.RxError.value))
        trace["valid"].append(int(dut.RxValid.value))
        if trace["valid"][-1]:
            trace["bytes"].append(int(dut.DataIn.value))
        dut.rxdp.value = int(dut.txdp.value)
        dut.rxdm.value = int(dut.txdm.value)
    assert int(dut.Reset.value) == 0
    after = await base._drive_rx_cells(
        dut, _rx_frame_cells(_good_body(HOST_PAYLOAD)) + [J_CELL] * HOST_TAIL
    )
    return trace, txoe_trace, after


@cocotb.test()
async def test_utmi_reset_abort_ends_receive_side_clean(dut):
    """UTMI Reset in every clock of a transmission, SYNC through the EOP J:
    txoe, RxActive, RxValid and RxError read 0 from the next clock on, and a
    following host packet is received whole."""
    await _start_clock(dut)
    for name in ("one byte", "bit stuffing"):
        payload = PACKETS[name]
        exp = EXPECTED[name]
        for hold in (1, 3):
            for at in range(exp["txoe_fall"]):
                what = f"{name}, Reset at clock {at} for {hold}"
                trace, txoe, after = await _abort(dut, payload, at, hold)
                end = at + 1  # first clock after the sampling edge
                assert txoe[:end] == [1] * end and not any(txoe[end:]), what
                rise = exp["active"][0]
                active = [int(rise <= i <= at) for i in range(len(trace["active"]))]
                assert trace["active"] == active, f"{what}: RxActive {trace['active']}"
                valid = [i for i, v in enumerate(trace["valid"]) if v]
                assert valid == [v for v in exp["valid"] if v <= at], f"{what}: {valid}"
                assert trace["bytes"] == payload[:len(valid)], what
                assert not any(trace["error"]), f"{what}: RxError"
                assert after["bytes"] == HOST_PAYLOAD, f"{what}: {after['bytes']}"
                assert not any(after["error"]), f"{what}: RxError after"
                assert len(_rises(after["active"])) == 1, what
                assert after["active"][-1] == 0, what
