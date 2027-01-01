"""Unit and SVG regression tests for structured NWL FBD expression trees."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from open_co3.ir.graphs import IdSequencer
from open_co3.ir.models import PouInfo
from open_co3.render.svg_fbd import render_fbd_network, render_fbd_svg
from open_co3.v3.guids import (
    NWL_TYPE_ASSIGN,
    NWL_TYPE_BOX,
    NWL_TYPE_BRANCH_VAR,
    NWL_TYPE_OPERAND,
    NWL_TYPE_OPERAND_REF,
)
from open_co3.v3.nwl import decode_network


def _op_ref(name: str, flags: int = 0) -> dict:
    return {
        "_type": NWL_TYPE_OPERAND_REF,
        "Operand": {"_type": NWL_TYPE_OPERAND, "Operand": name, "Type": "BOOL", "Flags": {"Flags": flags}},
    }


def _op_item(name: str, typ: str = "INT", flags: int = 0) -> dict:
    return {"_type": NWL_TYPE_OPERAND, "Operand": name, "Type": typ, "Flags": {"Flags": flags}}


def _box(
    box_type: str,
    call_type: str,
    in_items: list,
    *,
    en: bool = False,
    eno: bool = False,
    in_names: list[str] | None = None,
    out_names: list[str] | None = None,
    out_items: list | None = None,
    in_flags: list[int] | None = None,
    st_snippet: str = "",
) -> dict:
    node: dict = {
        "_type": NWL_TYPE_BOX,
        "BoxType": box_type,
        "CallType": call_type,
        "EN": en,
        "ENO": eno,
        "InputItems": in_items,
        "InputParam": {"Names": in_names or []},
        "OutputParam": {"Names": out_names or []},
        "OutputItems": {"OutputItems": out_items or []},
    }
    if in_flags is not None:
        node["InputFlags"] = [{"Flags": f} for f in in_flags]
    if st_snippet:
        node["ProvidesSTSnippet"] = True
        node["STSnippet"] = {"TextLines": [{"Text": ln} for ln in st_snippet.splitlines()]}
    return node


def _assign(target: str, rval: dict, flags: int = 0) -> dict:
    return {
        "_type": NWL_TYPE_ASSIGN,
        "RValue": rval,
        "OutputItems": {"OutputItems": [_op_item(target, "BOOL", flags=flags)]},
    }


def _branch_def(vid: int, inp: dict) -> dict:
    return {"_type": NWL_TYPE_BRANCH_VAR, "VarId": vid, "Input": inp}


def _branch_ref(vid: int) -> dict:
    return {"_type": NWL_TYPE_BRANCH_VAR, "VarId": vid, "Input": None}


def test_nested_gates_with_negation_bubbles():
    raw_net = {
        "Id": 1,
        "Title": "Latch",
        "NetworkItems": [
            _assign(
                "Alarms_ESTOP",
                _box(
                    "OR",
                    "Or",
                    [
                        _op_ref("Switch_Status2", flags=0x01),
                        _box("AND", "And", [_op_ref("Alarms_ESTOP"), _op_ref("System_Reset", flags=0x01)]),
                    ],
                ),
            )
        ],
    }
    net = decode_network(raw_net, 1)
    assert len(net["fbd_tree"]) == 1
    root = net["fbd_tree"][0]
    assert root["kind"] == "assign" and root["op"] == "" and root["target"] == "Alarms_ESTOP"
    assert root["input"]["kind"] == "gate"
    assert root["input"]["op"] == ">=1"

    card = render_fbd_network(net, iter([]), IdSequencer("T"), "N1")
    svg = card["svg"]
    ET.fromstring(svg)
    assert "&gt;=1" in svg
    assert "&amp;" in svg
    assert svg.count('r="3.5"') == 2
    assert "NOT " not in svg
    assert "..." not in svg
    # Tight auto-fit width (not bloated beyond content)
    vb = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg)
    assert vb and int(vb.group(1)) < 560


def test_chained_en_eno_boxes_wired_end_to_end():
    lt = _box("LT", "Lt", [_op_item("Commands_PR_INT"), _op_item("0")], in_names=["IN1", "IN2"])
    or_gate = _box("OR", "Or", [_op_ref("Alarms_ESTOP"), lt])
    move1 = _box(
        "MOVE",
        "Move",
        [or_gate, _op_item("0")],
        en=True,
        eno=True,
        in_names=["EN", "IN"],
        out_names=["OUT"],
        out_items=[_op_item("Commands_PR_INT")],
    )
    move2 = _box(
        "MOVE",
        "Move",
        [move1, _op_item("0")],
        en=True,
        eno=True,
        in_names=["EN", "IN"],
        out_names=["OUT"],
        out_items=[_op_item("Actual_PR")],
    )
    net = decode_network({"Id": 2, "Title": "Chain", "NetworkItems": [move2]}, 1)
    card = render_fbd_network(net, iter([]), IdSequencer("T"), "N2")
    svg = card["svg"]
    ET.fromstring(svg)
    assert ">LT<" in svg
    assert svg.count(">MOVE<") == 2
    assert "Commands_PR_INT" in svg and "Actual_PR" in svg
    assert "data-sim-wire-id=" in svg


def test_vertical_fanout_branch_and_sr_assign():
    raw_net = {
        "Id": 3,
        "Title": "FanOut",
        "NetworkItems": [
            _branch_def(0, _op_ref("iServo_Ready")),
            _assign("PRCommand0", _box("AND", "And", [_branch_ref(0), _op_ref("Cmd.0")])),
            _assign("PRCommand1", _box("AND", "And", [_branch_ref(0), _op_ref("Cmd.1")])),
            _assign("qTrigger", _branch_ref(0), flags=0x02),
        ],
    }
    net = decode_network(raw_net, 1)
    assert net["fbd_tree"][0]["kind"] == "branch"
    assert len(net["fbd_tree"][0]["targets"]) == 3

    card = render_fbd_network(net, iter([]), IdSequencer("T"), "N3")
    svg = card["svg"]
    ET.fromstring(svg)
    # Vertical bus junction dots
    assert svg.count('r="2.8"') >= 4
    # S box rendered for flag 0x02
    assert ">S<" in svg
    # Stacked vertically at distinct y positions
    ys = [
        float(re.search(rf'y="([^"]+)"[^>]*>{name}</text>', svg).group(1))
        for name in ("PRCommand0", "PRCommand1", "qTrigger")
    ]
    assert ys[0] < ys[1] < ys[2]


def test_execute_renders_full_st_snippet():
    lines = [f"Tag{i} := In{i};" for i in range(12)]
    exec_box = _box(
        "EXECUTE",
        "Execute",
        [_op_ref("Always_ON")],
        en=True,
        eno=True,
        in_names=["EN"],
        st_snippet="\n".join(lines),
    )
    net = decode_network({"Id": 4, "Title": "Exec", "NetworkItems": [exec_box]}, 1)
    card = render_fbd_network(net, iter([]), IdSequencer("T"), "N4")
    svg = card["svg"]
    ET.fromstring(svg)
    assert "Tag0 := In0;" in svg
    assert "Tag11 := In11;" in svg
    assert "..." not in svg
    vb = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg)
    assert vb and int(vb.group(2)) > 200


def test_flat_fallback_without_fbd_tree():
    pou = PouInfo(
        name="LegacyFbd",
        pou_type="PROGRAM",
        language="FBD",
        nwl={
            "mode": "Fbd",
            "network_details": [
                {
                    "index": 1,
                    "title": "Simple",
                    "contacts": [{"operand": "Start", "kind": "NO"}],
                    "coils": [{"operand": "Motor", "kind": "OUT"}],
                    "fb_calls": [],
                    "operations": [],
                }
            ],
        },
    )
    svg = render_fbd_svg(pou)
    ET.fromstring(svg)
    assert "Start" in svg and "Motor" in svg and ">=1" not in svg


def test_fbd_box_preserves_primary_output_pin_and_negated_side_outputs():
    """Primary named output pin stays on row 0 (no wire slash through row 1) and negated outputs draw a bubble."""
    box = _box(
        "LoadPalett",
        "FunctionBlock",
        [_op_ref("gKisten[ucKiste].bEndPosi")],
        in_names=["bReady"],
        out_names=["bGo", "bVoll", "ucKiste"],
        out_items=[
            _op_item("", "BOOL"),
            _op_item("bLogoOff", "BOOL", flags=0x01),
            _op_item("ucKiste", "BYTE"),
        ],
    )
    asg = _assign("bVor", box)
    net = decode_network({"Id": 5, "Title": "Robo", "NetworkItems": [asg]}, 1)
    card = render_fbd_network(net, iter([]), IdSequencer("R"), "N5")
    svg = card["svg"]
    ET.fromstring(svg)
    assert ">bGo<" in svg and ">bVoll<" in svg and ">ucKiste<" in svg
    # bGo (row 0) is above bVoll (row 1), so bVor wire on row 0 does not cross bLogoOff on row 1
    y_vor = float(re.search(r'y="([^"]+)"[^>]*>bVor</text>', svg).group(1))
    y_logo = float(re.search(r'y="([^"]+)"[^>]*>bLogoOff</text>', svg).group(1))
    assert y_logo > y_vor + 18.0
    # Negated output bVoll draws an inversion bubble (r="3.5")
    assert 'r="3.5"' in svg


def test_fbd_chained_operator_box_wires_flush_to_next_box():
    """Chained operator box (ADD with no named outputs) connects flush to downstream box without a stub gap."""
    add_box = _box("ADD", "Operator", [_op_ref("ucKiste"), _op_ref("1")])
    disp_box = _box(
        "allDisplay",
        "FunctionBlock",
        [add_box, _op_ref("24")],
        in_names=["ucKiste", "ucMaxAnzahl"],
    )
    net = decode_network({"Id": 6, "Title": "Chain", "NetworkItems": [disp_box]}, 1)
    card = render_fbd_network(net, iter([]), IdSequencer("R"), "N6")
    svg = card["svg"]
    root = ET.fromstring(svg)
    ns = {"s": "http://www.w3.org/2000/svg"}
    # Find ADD box rect right edge and verify a wire starts flush at that exact x
    box_rects = [
        (float(r.attrib["x"]), float(r.attrib["width"]))
        for r in root.findall(".//s:g/s:rect", ns)
        if float(r.attrib["height"]) > 30.0
    ]
    add_right = min(x + w for x, w in box_rects)
    wire_x1s = [float(ln.attrib["x1"]) for ln in root.findall(".//s:line", ns) if "data-sim-wire-id" in ln.attrib]
    assert any(abs(x1 - add_right) < 0.5 for x1 in wire_x1s)
