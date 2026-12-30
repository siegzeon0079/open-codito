"""Best-effort CODESYS V2.3 binary FBD body decoding (tag ``0x11``)."""

from __future__ import annotations

import struct
from typing import Any

from .pro_header import read_pstr_ascii


def decode_fbd_body(data: bytes, start: int) -> dict[str, Any]:
    """Structural decoder for a V2.3 binary FBD body (single-box fast path).

    The single-box network fast path was verified against
    ``Wago_4.0/src/common/DMX.EXP``-era binaries.
    """
    info: dict[str, Any] = {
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
    if start + 5 > len(data) or data[start] != 0x11:
        return info
    net_count = struct.unpack_from("<I", data, start + 1)[0]
    if not (0 < net_count <= 2000):
        return info
    info["networks"] = net_count
    pos = start + 5
    # Single-box network fast path
    if pos + 5 <= len(data) and data[pos : pos + 4] == b"\x00\x00\x00\x03":
        pos += 5  # skip comment/flags + opcode 0x03 + input hint byte
        inst_name, pos = read_pstr_ascii(data, pos)
        inputs: list[str] = []
        in_outs: list[str] = []
        while pos < len(data) and data[pos] in (0x01, 0x41):
            kind = data[pos]
            pos += 1
            op, pos = read_pstr_ascii(data, pos)
            if kind == 0x01:
                inputs.append(op)
            else:
                in_outs.append(op)
        box_type, pos = read_pstr_ascii(data, pos)
        outputs: list[str] = []
        if pos + 2 <= len(data):
            extra_cnt = data[pos]
            pos += 2  # count + 0x00 separator
            for _ in range(min(extra_cnt, 32)):
                if pos >= len(data):
                    break
                pos += 1  # flag byte
                oname, pos = read_pstr_ascii(data, pos)
                if oname:
                    outputs.append(oname)
        assigns: list[str] = []
        if pos + 7 <= len(data) and data[pos : pos + 4] == b"\x00\x00\x00\x00":
            acnt = data[pos + 4]
            pos += 7  # 4 zeros + count + 2 reserved bytes
            for _ in range(min(acnt, 16)):
                aname, pos = read_pstr_ascii(data, pos)
                if aname:
                    assigns.append(aname)
        if inst_name or box_type:
            info["boxes"] = 1
            info["fb_calls"] = 1
            in_map = {f"IN{i}": v for i, v in enumerate(inputs)}
            for i, v in enumerate(in_outs):
                in_map[f"INOUT{i}"] = v
            out_map = {f"OUT{i}": v for i, v in enumerate(outputs)}
            for i, v in enumerate(assigns):
                out_map[f"ASSIGN{i}"] = v
            detail = {
                "index": 1,
                "title": "",
                "rungs": [
                    f"{box_type or inst_name}({inst_name})"
                ],
                "contacts": [],
                "coils": [],
                "parallel_branches": [],
                "fb_calls": [
                    {
                        "instance": inst_name,
                        "box_type": box_type,
                        "inputs": in_map,
                        "outputs": out_map,
                    }
                ],
            }
            info["network_details"].append(detail)
    return info
