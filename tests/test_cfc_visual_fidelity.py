"""Tests for CFC visual fidelity: grid alignment, wire channels, negation, and VAR_IN_OUT."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_co3.ir.models import PouInfo
from open_co3.render import cfc_to_st, render_cfc_svg
from open_co3.v3 import cfc as v3_cfc
from open_co3.v3.guids import (
    CFC_TYPE_BOX_ELEMENT,
    CFC_TYPE_CONNECTION,
    CFC_TYPE_INPUT_ELEMENT,
    CFC_TYPE_OUTPUT_ELEMENT,
)
from open_co3.xml.plcopen import parse_plcopen_xml


def _parse_polylines(svg: str) -> list[list[tuple[float, float]]]:
    root = ET.fromstring(svg)
    ns = {"s": "http://www.w3.org/2000/svg"}
    out: list[list[tuple[float, float]]] = []
    for pl in root.findall(".//s:polyline", ns):
        pts = [
            (float(pair.split(",")[0]), float(pair.split(",")[1]))
            for pair in (pl.attrib.get("points") or "").split()
            if "," in pair
        ]
        out.append(pts)
    return out


def test_cfc_grid_row_alignment_produces_straight_wires_and_var_gap() -> None:
    """Real CODESYS grid layout: block at y=0, pin0 vars at y=2, pin1 vars at y=3."""
    pou = PouInfo(
        name="CFC_FB",
        pou_type="functionBlock",
        language="CFC",
        cfc={
            "inVariables": [
                {"localId": "1", "expression": "CLK", "pos": (2, 2)},
                {"localId": "2", "expression": "auxBool", "pos": (2, 3)},
            ],
            "blocks": [
                {
                    "localId": "3",
                    "typeName": "CFC_R_TRIG",
                    "instanceName": "",
                    "pos": (12, 0),
                    "inputs": ["CLK", "aux_mem"],
                    "outputs": ["CFC_R_TRIG", "Q"],
                    "inout_inputs": [1],
                }
            ],
            "outVariables": [
                {"localId": "4", "expression": "R_TRIG_OUT", "pos": (26, 3)},
            ],
            "wires": [
                {"from_id": "1", "from_pin": "CLK", "to_id": "3", "to_pin": "CLK", "wire_id": "w1"},
                {"from_id": "2", "from_pin": "auxBool", "to_id": "3", "to_pin": "aux_mem", "wire_id": "w2"},
                {"from_id": "3", "from_pin": "Q", "to_id": "4", "to_pin": "IN", "wire_id": "w3"},
            ],
            "comments": [],
        },
    )
    svg = render_cfc_svg(pou)
    polylines = _parse_polylines(svg)
    assert len(polylines) == 3
    # Every wire should be a 2-point straight horizontal line (zero stair-step jogs)
    for pts in polylines:
        assert len(pts) == 2
        assert abs(pts[0][1] - pts[1][1]) < 0.5
    # Stacked variable boxes have a positive vertical gap (no touching borders)
    root = ET.fromstring(svg)
    ns = {"s": "http://www.w3.org/2000/svg"}
    var_rects = [
        (float(r.attrib["y"]), float(r.attrib["height"]))
        for g in root.findall(".//s:g", ns)
        if "invar" in g.attrib.get("data-sim-tag", "")
        for r in g.findall("s:rect", ns)
    ]
    var_rects.sort()
    assert len(var_rects) == 2
    assert var_rects[1][0] >= var_rects[0][0] + var_rects[0][1] + 3.5
    # VAR_IN_OUT indicator rendered
    assert "↔" in svg


def test_cfc_parallel_nonflat_wires_use_distinct_vertical_channels() -> None:
    """Two offset wires in the same gutter must not fuse onto the same vertical trunk."""
    pou = PouInfo(
        name="CFC_PROGRAMM",
        pou_type="program",
        language="CFC",
        cfc={
            "inVariables": [
                {"localId": "1", "expression": "CLK", "pos": (2, 4)},
                {"localId": "2", "expression": "auxBool", "pos": (2, 5)},
            ],
            "blocks": [
                {
                    "localId": "3",
                    "typeName": "CFC_R_TRIG",
                    "instanceName": "",
                    "pos": (12, 0),
                    "inputs": ["CLK", "aux_mem"],
                    "outputs": ["CFC_R_TRIG", "Q"],
                }
            ],
            "outVariables": [
                {"localId": "4", "expression": "someBool", "pos": (26, 4)},
                {"localId": "5", "expression": "R_TRIG_OUT", "pos": (26, 5)},
            ],
            "wires": [
                {"from_id": "1", "from_pin": "CLK", "to_id": "3", "to_pin": "CLK", "wire_id": "w1"},
                {"from_id": "2", "from_pin": "auxBool", "to_id": "3", "to_pin": "aux_mem", "wire_id": "w2"},
                {"from_id": "3", "from_pin": "CFC_R_TRIG", "to_id": "4", "to_pin": "IN", "wire_id": "w3"},
                {"from_id": "3", "from_pin": "Q", "to_id": "5", "to_pin": "IN", "wire_id": "w4"},
            ],
            "comments": [],
        },
    )
    svg = render_cfc_svg(pou)
    polylines = _parse_polylines(svg)
    assert len(polylines) == 4
    # Left gutter wires (indices 0, 1) have distinct vertical trunk X coordinates
    assert abs(polylines[0][2][0] - polylines[1][2][0]) >= 8.0
    # Right gutter wires (indices 2, 3) have distinct vertical trunk X coordinates
    assert abs(polylines[2][2][0] - polylines[3][2][0]) >= 8.0


def test_cfc_v3_and_plcopen_negation_bubble_and_st_lowering() -> None:
    """Negated CFC input pins produce negation bubbles in SVG and NOT in cfc_to_st."""
    items = [
        {
            "_type": CFC_TYPE_INPUT_ELEMENT, "Id": 1, "Bounds": "2,2,0,0",
            "Text": {"Text": "aux_mem"}, "Output": {"Id": 10},
        },
        {"_type": CFC_TYPE_INPUT_ELEMENT, "Id": 2, "Bounds": "2,3,0,0", "Text": {"Text": "CLK"}, "Output": {"Id": 11}},
        {
            "_type": CFC_TYPE_BOX_ELEMENT,
            "Id": 3,
            "Bounds": "12,0,0,0",
            "Inputs": {"InnerList": [{"Id": 20, "Negated": True}, {"Id": 21}]},
            "Outputs": {"InnerList": [{"Id": 22}]},
            "Texts": {"InnerList": [{"Text": ""}, {"Text": ""}, {"Text": ""}, {"Text": "AND"}]},
        },
        {"_type": CFC_TYPE_OUTPUT_ELEMENT, "Id": 4, "Bounds": "24,2,0,0", "Text": {"Text": "Q"}, "Input": {"Id": 30}},
        {"_type": CFC_TYPE_CONNECTION, "SourcePinId": 10, "DestPinId": 20},
        {"_type": CFC_TYPE_CONNECTION, "SourcePinId": 11, "DestPinId": 21},
        {"_type": CFC_TYPE_CONNECTION, "SourcePinId": 22, "DestPinId": 30},
    ]
    graph = v3_cfc.decode_cfc({"Items": {"InnerList": items}})
    assert graph["blocks"][0]["negated_inputs"] == [0]

    pou = PouInfo(name="CFC_R_TRIG", pou_type="function", language="CFC", cfc=graph)
    svg = render_cfc_svg(pou)
    assert 'class="pin-negation"' in svg
    st = cfc_to_st(pou)
    assert "NOT aux_mem" in st

    xml_bytes = b"""<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://www.plcopen.org/xml/tc6_0201">
  <types><pous>
    <pou name="CFC_R_TRIG" pouType="function">
      <body><addData><data name="http://www.3s-software.com/plcopenxml/cfc" handleUnknown="implementation"><CFC>
        <inVariable localId="1"><position x="20" y="40"/><expression>aux_mem</expression></inVariable>
        <inVariable localId="2"><position x="20" y="80"/><expression>CLK</expression></inVariable>
        <block localId="3" typeName="AND" executionOrderId="1">
          <position x="160" y="30"/>
          <inputVariables>
            <variable formalParameter="IN1" negated="true">
              <connectionPointIn><connection refLocalId="1"/></connectionPointIn>
            </variable>
            <variable formalParameter="IN2">
              <connectionPointIn><connection refLocalId="2"/></connectionPointIn>
            </variable>
          </inputVariables>
          <inOutVariables/>
          <outputVariables><variable formalParameter="OUT"/></outputVariables>
        </block>
        <outVariable localId="4" executionOrderId="2">
          <position x="320" y="40"/>
          <connectionPointIn><connection refLocalId="3" formalParameter="OUT"/></connectionPointIn>
          <expression>Q</expression>
        </outVariable>
      </CFC></data></addData></body>
    </pou>
  </pous></types>
</project>"""
    summary = parse_plcopen_xml(xml_bytes, "cfc_neg.xml")
    blk = summary.pous[0].cfc["blocks"][0]
    assert blk["negated_inputs"] == [0]
    assert 'class="pin-negation"' in render_cfc_svg(summary.pous[0])


def test_cfc_r_trig_operator_pin2_and_straight_alignment() -> None:
    """Operator box (AND with empty pin labels) wires IN2 to pin 1, aligns row 0 straight, and places T-junction."""
    items = [
        {
            "_type": CFC_TYPE_INPUT_ELEMENT, "Id": 1, "Bounds": "2,1,0,0",
            "Text": {"Text": "aux_mem"}, "Output": {"Id": 10},
        },
        {"_type": CFC_TYPE_INPUT_ELEMENT, "Id": 2, "Bounds": "2,3,0,0", "Text": {"Text": "CLK"}, "Output": {"Id": 11}},
        {
            "_type": CFC_TYPE_BOX_ELEMENT,
            "Id": 3,
            "Bounds": "14,0,0,0",
            "KindOfCall": "Operator",
            "Inputs": {"InnerList": [{"Id": 20, "Negated": True}, {"Id": 21}]},
            "Outputs": {"InnerList": [{"Id": 22}]},
            "Texts": {"InnerList": [{"Text": ""}, {"Text": ""}, {"Text": ""}, {"Text": "AND"}]},
        },
        {"_type": CFC_TYPE_OUTPUT_ELEMENT, "Id": 4, "Bounds": "26,1,0,0", "Text": {"Text": "Q"}, "Input": {"Id": 30}},
        {
            "_type": CFC_TYPE_OUTPUT_ELEMENT, "Id": 5, "Bounds": "26,3,0,0",
            "Text": {"Text": "aux_mem"}, "Input": {"Id": 31},
        },
        {"_type": CFC_TYPE_CONNECTION, "SourcePinId": 10, "DestPinId": 20},
        {"_type": CFC_TYPE_CONNECTION, "SourcePinId": 11, "DestPinId": 21},
        {"_type": CFC_TYPE_CONNECTION, "SourcePinId": 22, "DestPinId": 30},
        {"_type": CFC_TYPE_CONNECTION, "SourcePinId": 11, "DestPinId": 31},
    ]
    graph = v3_cfc.decode_cfc({"Items": {"InnerList": items}})
    pou = PouInfo(name="CFC_R_TRIG", pou_type="function", language="CFC", cfc=graph)
    svg = render_cfc_svg(pou)
    polylines = _parse_polylines(svg)
    assert len(polylines) == 4
    # Wire 0 (aux_mem -> AND.IN1) and Wire 2 (AND.OUT1 -> Q) are straight horizontal lines
    assert len(polylines[0]) == 2 and abs(polylines[0][0][1] - polylines[0][1][1]) < 0.5
    assert len(polylines[2]) == 2 and abs(polylines[2][0][1] - polylines[2][1][1]) < 0.5
    # Wire 1 (CLK -> AND.IN2) lands on pin 1 (24px below pin 0), NOT pin 0!
    pin0_y = polylines[0][1][1]
    pin1_y = polylines[1][-1][1]
    assert abs(pin1_y - (pin0_y + 24.0)) < 0.5
    # Junction dot sits at the actual branch split X of Wire 1
    root = ET.fromstring(svg)
    ns = {"s": "http://www.w3.org/2000/svg"}
    junc = [c for c in root.findall(".//s:circle", ns) if c.attrib.get("class") == "wire-junction"]
    assert len(junc) == 1
    assert abs(float(junc[0].attrib["cx"]) - polylines[1][2][0]) < 0.5


def test_cfc_pin_attached_invar_shifts_left_of_block() -> None:
    """Pin-attached V3 CFC inVariables sharing Bounds.x with their target block shift left with straight wires."""
    pou = PouInfo(
        name="CAMonline",
        pou_type="program",
        language="CFC",
        cfc={
            "blocks": [
                {
                    "localId": "63",
                    "typeName": "MC_MoveVelocity",
                    "instanceName": "v_1",
                    "callType": "FunctionBlock",
                    "pos": (70, 2),
                    "inputs": ["Execute", "Velocity", "Acceleration", "Deceleration", "Direction", "Axis"],
                    "outputs": ["InVelocity", "CommandAborted", "Error", "ErrorID"],
                },
                {
                    "localId": "37",
                    "typeName": "AND",
                    "instanceName": "",
                    "callType": "Operator",
                    "pos": (50, 6),
                    "inputs": ["", ""],
                    "outputs": [""],
                    "negated_inputs": [1],
                },
            ],
            "inVariables": [
                {"localId": "236", "expression": "1000", "pos": (70, 6)},
                {"localId": "238", "expression": "1000", "pos": (70, 7)},
                {"localId": "258", "expression": "Drive1", "pos": (70, 9)},
                {"localId": "248", "expression": "bInit", "pos": (50, 9)},
            ],
            "outVariables": [],
            "wires": [
                {"from_id": "236", "from_pin": "1000", "to_id": "63", "to_pin": "Acceleration", "wire_id": "w1"},
                {"from_id": "238", "from_pin": "1000", "to_id": "63", "to_pin": "Deceleration", "wire_id": "w2"},
                {"from_id": "258", "from_pin": "Drive1", "to_id": "63", "to_pin": "Axis", "wire_id": "w3"},
                {"from_id": "248", "from_pin": "bInit", "to_id": "37", "to_pin": "IN2", "wire_id": "w4"},
            ],
            "comments": [],
        },
    )
    svg = render_cfc_svg(pou)
    polylines = _parse_polylines(svg)
    assert len(polylines) == 4
    # First 3 wires (1000, 1000, Drive1 -> v_1) are straight left-to-right horizontal lines, not wrap-around loops
    for pts in polylines[:3]:
        assert len(pts) == 2
        assert pts[0][0] < pts[1][0]
        assert abs(pts[0][1] - pts[1][1]) < 0.5
    # bInit sits below AND (no vertical overlap), so it stays aligned under AND with its wrap-around feedback loop
    assert len(polylines[3]) == 6


def test_cfc_pin_attached_invar_at_left_edge_stays_in_bounds() -> None:
    """When a pin-attached inVariable is pushed left of a block at min_x, the sheet shifts right to avoid clipping."""
    pou = PouInfo(
        name="LeftEdge",
        pou_type="program",
        language="CFC",
        cfc={
            "blocks": [
                {
                    "localId": "10",
                    "typeName": "SMC_CAMVisu",
                    "instanceName": "cv",
                    "callType": "FunctionBlock",
                    "pos": (0, 0),
                    "inputs": ["CE"],
                    "outputs": [],
                },
            ],
            "inVariables": [{"localId": "11", "expression": "ce", "pos": (0, 2)}],
            "outVariables": [],
            "wires": [{"from_id": "11", "from_pin": "ce", "to_id": "10", "to_pin": "CE", "wire_id": "w1"}],
            "comments": [],
        },
    )
    svg = render_cfc_svg(pou)
    root = ET.fromstring(svg)
    ns = {"s": "http://www.w3.org/2000/svg"}
    rect_xs = [float(r.attrib["x"]) for r in root.findall(".//s:g/s:rect", ns) if "x" in r.attrib]
    assert min(rect_xs) >= 31.5
    polylines = _parse_polylines(svg)
    assert len(polylines) == 1 and len(polylines[0]) == 2
    assert polylines[0][0][0] < polylines[0][1][0]
