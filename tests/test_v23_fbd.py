"""Multi-network V2.3 binary FBD body decoding tests (tag ``0x11``), synthetic."""

from __future__ import annotations

import struct

from open_co3.ir.graphs import iter_pou_nodes
from open_co3.ir.models import PouInfo
from open_co3.v23.pro_fbd import decode_fbd_body

NET_SIG = b"\x00\x00\x00\x03"


def pstr(text: str) -> bytes:
    raw = text.encode("ascii")
    return bytes([len(raw)]) + raw


def box_group(inst: str, inputs: list[str], box_type: str, outputs: list[str], assigns: list[str]) -> bytes:
    """One observed network group: signature + flags + box call."""
    out = bytearray(NET_SIG + b"\x05")
    out += pstr(inst)
    for op in inputs:
        out += b"\x01" + pstr(op)
    out += pstr(box_type)
    out += bytes([len(outputs), 0x00])
    for op in outputs:
        out += b"\x00" + pstr(op)
    out += b"\x00\x00\x00\x00" + bytes([len(assigns), 0x00, 0x00])
    for op in assigns:
        out += pstr(op)
    return bytes(out)


def fbd_body(net_count: int, groups: list[bytes]) -> bytes:
    return b"\x11" + struct.pack("<I", net_count) + b"".join(groups)


class TestDecodeFbdBody:
    def test_single_network_regression(self) -> None:
        body = fbd_body(1, [box_group("DMX_Master", ["Enable", "'10.0.0.120'"], "FbDmx", ["Connect"], ["Ready"])])
        info = decode_fbd_body(body, 0)
        assert info["mode"] == "FBD_V23"
        assert info["networks"] == 1
        assert info["boxes"] == 1
        assert info["fb_calls"] == 1
        assert "networks_decoded" not in info
        fb = info["network_details"][0]["fb_calls"][0]
        assert fb["instance"] == "DMX_Master"
        assert fb["box_type"] == "FbDmx"
        assert list(fb["inputs"].values()) == ["Enable", "'10.0.0.120'"]
        assert list(fb["outputs"].values()) == ["Connect", "Ready"]
        assert fb["outputs"]["ASSIGN0"] == "Ready"

    def test_multi_network(self) -> None:
        groups = [
            box_group("fbPump", ["xStart"], "FbPump", ["xPump"], []),
            box_group("fbFan", ["xStart", "xBoost"], "FbFan", ["xFan", "xFanErr"], []),
        ]
        body = fbd_body(2, groups)
        info = decode_fbd_body(body, 0)
        assert info["networks"] == 2
        assert info["fb_calls"] == 2
        assert [d["index"] for d in info["network_details"]] == [1, 2]
        assert info["network_details"][0]["rungs"] == ["FbPump(fbPump)"]
        assert info["network_details"][1]["fb_calls"][0]["instance"] == "fbFan"
        assert len(info["network_details"][1]["fb_calls"][0]["inputs"]) == 2

    def test_wires_and_node_ids_are_deterministic(self) -> None:
        body = fbd_body(1, [box_group("fbPump", ["xStart"], "FbPump", ["xPump"], [])])
        info = decode_fbd_body(body, 0)
        fb = info["network_details"][0]["fb_calls"][0]
        assert fb["wires"][0] == {
            "from": "xStart",
            "to": "fbPump:FbPump.in.IN0",
            "wire_id": "w:fbd:xStart->fbPump-FbPump.in.IN0",
        }
        assert fb["wires"][1]["to"] == "xPump"
        pou = PouInfo(name="FbHolder", pou_type="function_block", language="FBD", nwl=info)
        first = [(nid, t) for nid, t, _ in iter_pou_nodes(pou)]
        second = [(nid, t) for nid, t, _ in iter_pou_nodes(pou)]
        assert first == second
        assert first[0][1] == "nwl.fb_call.FbPump"

    def test_trailing_bytes_between_networks_are_skipped(self) -> None:
        groups = [
            box_group("fbA", ["xA"], "FbA", ["yA"], []),
            b"\x64\x00\x00\x00\x04" + b"\x00" * 8,  # opaque trailer / LD-only bytes
            box_group("fbB", ["xB"], "FbB", ["yB"], []),
        ]
        info = decode_fbd_body(fbd_body(2, groups), 0)
        assert info["networks"] == 2
        assert info["fb_calls"] == 2

    def test_declared_count_mismatch_is_recorded(self) -> None:
        body = fbd_body(3, [box_group("fbA", ["xA"], "FbA", ["yA"], [])])
        info = decode_fbd_body(body, 0)
        assert info["networks"] == 3
        assert info["networks_decoded"] == 1

    def test_bad_input_is_graceful(self) -> None:
        assert decode_fbd_body(b"\x12" + b"\x00" * 8, 0)["network_details"] == []
        assert decode_fbd_body(b"\x11\x00\x00\x00\x00", 0)["networks"] == 0
        assert decode_fbd_body(b"\x11" + struct.pack("<I", 5000), 0)["networks"] == 0
        # hard truncation inside the first input: box parse fails cleanly
        truncated = fbd_body(1, [box_group("fbA", ["xA"], "FbA", ["yA"], [])])[:12]
        info = decode_fbd_body(truncated, 0)
        assert info["networks"] == 1
        assert info["networks_decoded"] == 0
        assert info["network_details"] == []
        # soft truncation inside the optional assigns tail: box still decodes
        soft = fbd_body(1, [box_group("fbA", ["xA"], "FbA", ["yA"], [])])[:-4]
        info2 = decode_fbd_body(soft, 0)
        assert info2["fb_calls"] == 1
        assert "networks_decoded" not in info2
