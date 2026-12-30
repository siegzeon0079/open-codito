"""Best-effort CODESYS V2.3 binary FBD body decoding (tag ``0x11``).

Structural decoder for the FBD/LD object stream inside a V2.3 ``.pro`` /
``.lib`` file.  The stream is a ``<I net_count>`` header followed by
network groups: each observed group starts with the signature
``00 00 00 03`` and carries one box call (flags byte, instance pstr,
positional inputs / in-outs, box-type pstr, outputs, assigns) — the
layout verified against the real ``DMX`` / ``DMX_StageProfi`` bodies of
``Samples/v23/`` (28 bodies, all single-network).

Multi-network bodies are decoded by iterating the group signature with a
bounded forward scan, so parsing never runs away into unrelated object
data; unknown inter-group bytes (LD-only opcodes, trailers) are skipped
rather than guessed.  Each decoded group becomes one network detail with
deterministic ``wire_id`` seams (:mod:`open_co3.ir.graphs`).
"""

from __future__ import annotations

import struct
from typing import Any

from ..ir.graphs import wire_id
from .pro_header import read_pstr_ascii

_NET_SIG = b"\x00\x00\x00\x03"
_MAX_NETS = 2000
_SCAN_WINDOW = 8192
_MAX_INPUTS = 64
_MAX_OUTPUTS = 32
_MAX_ASSIGNS = 16


def _new_info() -> dict[str, Any]:
    return {
        "mode": "FBD_V23",
        "networks": 0,
        "boxes": 0,
        "contacts": 0,
        "nc_contacts": 0,
        "coils": 0,
        "branches": 0,
        "fb_calls": 0,
        "exec_st": 0,
        "network_details": [],
    }


def _parse_box(data: bytes, pos: int) -> tuple[dict[str, Any], int] | None:
    """Parse one box call at ``pos`` (just past the flags byte)."""
    try:
        inst_name, pos = read_pstr_ascii(data, pos)
        inputs: list[str] = []
        in_outs: list[str] = []
        while pos < len(data) and data[pos] in (0x01, 0x41) and len(inputs) + len(in_outs) < _MAX_INPUTS:
            kind = data[pos]
            pos += 1
            op, pos = read_pstr_ascii(data, pos)
            (inputs if kind == 0x01 else in_outs).append(op)
        box_type, pos = read_pstr_ascii(data, pos)
        outputs: list[str] = []
        if pos + 2 <= len(data):
            extra_cnt = min(data[pos], _MAX_OUTPUTS)
            pos += 2  # count + 0x00 separator
            for _ in range(extra_cnt):
                if pos >= len(data):
                    break
                pos += 1  # flag byte
                oname, pos = read_pstr_ascii(data, pos)
                if oname:
                    outputs.append(oname)
        assigns: list[str] = []
        if pos + 7 <= len(data) and data[pos : pos + 4] == b"\x00\x00\x00\x00":
            acnt = min(data[pos + 4], _MAX_ASSIGNS)
            pos += 7  # 4 zeros + count + 2 reserved bytes
            for _ in range(acnt):
                aname, pos = read_pstr_ascii(data, pos)
                if aname:
                    assigns.append(aname)
    except (IndexError, struct.error):
        return None
    if not (inst_name or box_type):
        return None
    in_map = {f"IN{i}": v for i, v in enumerate(inputs)}
    for i, v in enumerate(in_outs):
        in_map[f"INOUT{i}"] = v
    out_map = {f"OUT{i}": v for i, v in enumerate(outputs)}
    for i, v in enumerate(assigns):
        out_map[f"ASSIGN{i}"] = v
    head = f"{inst_name}:{box_type}" if inst_name else box_type
    wires: list[dict[str, str]] = []
    for pin, expr in in_map.items():
        if expr:
            wires.append(
                {
                    "from": expr,
                    "to": f"{head}.in.{pin}",
                    "wire_id": wire_id("fbd", expr, f"{head}.in.{pin}"),
                }
            )
    for pin, expr in out_map.items():
        if expr:
            wires.append(
                {
                    "from": f"{head}.out.{pin}",
                    "to": expr,
                    "wire_id": wire_id("fbd", f"{head}.out.{pin}", expr),
                }
            )
    return (
        {
            "instance": inst_name,
            "box_type": box_type,
            "inputs": in_map,
            "outputs": out_map,
            "wires": wires,
        },
        pos,
    )


def decode_fbd_body(data: bytes, start: int) -> dict[str, Any]:
    """Structural decoder for a V2.3 binary FBD body (multi-network)."""
    info = _new_info()
    if start + 5 > len(data) or data[start] != 0x11:
        return info
    net_count = struct.unpack_from("<I", data, start + 1)[0]
    if not (0 < net_count <= _MAX_NETS):
        return info
    info["networks"] = net_count

    pos = start + 5
    decoded = 0
    while decoded < net_count:
        sig_at = data.find(_NET_SIG, pos, min(pos + _SCAN_WINDOW, len(data)))
        if sig_at < 0:
            break
        parsed = _parse_box(data, sig_at + 5)  # signature + flags byte
        if parsed is None:
            break
        rec, pos = parsed
        info["boxes"] += 1
        info["fb_calls"] += 1
        detail = {
            "index": decoded + 1,
            "title": "",
            "rungs": [f"{rec['box_type'] or rec['instance']}({rec['instance']})"],
            "contacts": [],
            "coils": [],
            "parallel_branches": [],
            "fb_calls": [rec],
        }
        info["network_details"].append(detail)
        decoded += 1

    if decoded != net_count:
        info["networks_decoded"] = decoded
    return info
