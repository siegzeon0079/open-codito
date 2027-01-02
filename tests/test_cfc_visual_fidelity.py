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


def test_cfc_back_route_uses_corridor_and_staggers_tracks() -> None:
    """Back-route from an upper block uses the corridor above dst, and dual back-routes stagger x_in."""
    pou = PouInfo(
        name="CNCVars",
        pou_type="program",
        language="CFC",
        cfc={
            "blocks": [
                {
                    "localId": "1",
                    "typeName": "SMC_CheckVelocities",
                    "instanceName": "cv",
                    "callType": "FunctionBlock",
                    "pos": (18, 2),
                    "inputs": ["bExecute"],
                    "outputs": ["poqDataOut"],
                },
                {
                    "localId": "2",
                    "typeName": "SMC_Interpolator",
                    "instanceName": "ipo",
                    "callType": "FunctionBlock",
                    "pos": (6, 12),
                    "inputs": ["bExecute", "poqDataIn", "bSlow_Stop", "bEmergency_Stop"],
                    "outputs": ["bDone", "bError", "wErrorID", "piSetPosition"],
                },
                {
                    "localId": "3",
                    "typeName": "OR",
                    "instanceName": "",
                    "callType": "Operator",
                    "pos": (36, 14),
                    "inputs": ["", ""],
                    "outputs": [""],
                },
            ],
            "inVariables": [],
            "outVariables": [],
            "wires": [
                {"from_id": "1", "from_pin": "poqDataOut", "to_id": "2", "to_pin": "poqDataIn", "wire_id": "w1"},
                {"from_id": "3", "from_pin": "OUT1", "to_id": "2", "to_pin": "bEmergency_Stop", "wire_id": "w2"},
            ],
            "comments": [],
        },
    )
    svg = render_cfc_svg(pou)
    polylines = _parse_polylines(svg)
    assert len(polylines) == 2
    # w1 (cv above -> ipo.poqDataIn) routes through the corridor above ipo, NOT below ipo
    w1_ymid = polylines[0][2][1]
    w2_ymid = polylines[1][2][1]
    assert w1_ymid < polylines[0][-1][1]  # corridor is above poqDataIn pin
    assert w2_ymid > polylines[1][-1][1]  # feedback from right-hand OR routes below ipo
    # Entry vertical tracks (x_in) entering ipo are staggered so the two wires never fuse
    assert abs(polylines[0][3][0] - polylines[1][3][0]) >= 7.5


def test_cfc_forward_wire_avoids_intermediate_outvar_and_adds_crossing_gap() -> None:
    """Forward wire climbs after an intermediate outVariable on y2, and distinct-net crossings emit ISA-5.1 gaps."""
    pou = PouInfo(
        name="CrossingDemo",
        pou_type="program",
        language="CFC",
        cfc={
            "blocks": [
                {
                    "localId": "1",
                    "typeName": "SMC_Interpolator",
                    "instanceName": "ipo",
                    "callType": "FunctionBlock",
                    "pos": (4, 10),
                    "inputs": ["bExecute"],
                    "outputs": ["bDone", "bError", "wErrorID", "piSetPosition"],
                },
                {
                    "localId": "2",
                    "typeName": "SMC_TRAFO",
                    "instanceName": "trafo",
                    "callType": "FunctionBlock",
                    "pos": (32, 10),
                    "inputs": ["pi"],
                    "outputs": ["dx"],
                },
            ],
            "inVariables": [],
            "outVariables": [
                {"localId": "3", "expression": "bInit", "pos": (20, 12), "negated": True},
            ],
            "wires": [
                {"from_id": "1", "from_pin": "bDone", "to_id": "3", "to_pin": "IN", "wire_id": "w_done"},
                {"from_id": "1", "from_pin": "piSetPosition", "to_id": "2", "to_pin": "pi", "wire_id": "w_pi"},
            ],
            "comments": [],
        },
    )
    svg = render_cfc_svg(pou)
    polylines = _parse_polylines(svg)
    assert len(polylines) == 2
    # w_pi vertical riser mx must sit to the RIGHT of bInit (outVariable at x=20), not riding on w_done
    binit_x = polylines[0][-1][0]
    w_pi_mx = polylines[1][2][0]
    assert w_pi_mx > binit_x + 80.0
    # Now check crossing gaps when two distinct nets cross perpendicularly
    pou_cross = PouInfo(
        name="CrossGap",
        pou_type="program",
        language="CFC",
        cfc={
            "blocks": [
                {"localId": "1", "typeName": "SRC", "instanceName": "a", "pos": (2, 2),
                 "inputs": [], "outputs": ["o1", "o2", "o3"]},
                {"localId": "2", "typeName": "DST", "instanceName": "b", "pos": (20, 2),
                 "inputs": ["i1", "i2", "i3"], "outputs": []},
            ],
            "inVariables": [],
            "outVariables": [],
            "wires": [
                {"from_id": "1", "from_pin": "o1", "to_id": "2", "to_pin": "i3", "wire_id": "w1"},
                {"from_id": "1", "from_pin": "o2", "to_id": "2", "to_pin": "i2", "wire_id": "w2"},
            ],
            "comments": [],
        },
    )
    svg_cross = render_cfc_svg(pou_cross)
    assert 'class="wire-crossing-gap"' in svg_cross
    assert 'class="wire-crossing-over"' in svg_cross


def test_cfc_forward_vertical_wire_clears_intermediate_var_box() -> None:
    """Forward wire climbing past an intermediate inVariable (e.g. MaxBlock) routes around it."""
    cfc = {
        "inVariables": [{"localId": "3", "expression": "MaxBlock", "pos": (30, 8)}],
        "outVariables": [],
        "blocks": [
            {
                "localId": "1",
                "typeName": "TON",
                "instanceName": "TON_0",
                "pos": (12, 10),
                "inputs": ["IN", "PT"],
                "outputs": ["Q", "ET"],
            },
            {
                "localId": "2",
                "typeName": "CTU",
                "instanceName": "Count_2",
                "pos": (42, 5),
                "inputs": ["CU", "RESET", "PV"],
                "outputs": ["Q", "CV"],
            },
        ],
        "wires": [
            {"wire_id": "w1", "from_id": "1", "from_pin": "Q", "to_id": "2", "to_pin": "RESET"},
            {"wire_id": "w2", "from_id": "3", "from_pin": "", "to_id": "2", "to_pin": "PV"},
        ],
        "comments": [],
    }
    svg = render_cfc_svg(PouInfo(name="Counter", pou_type="program", language="CFC", cfc=cfc))
    from itertools import pairwise
    ns = "{http://www.w3.org/2000/svg}"
    root = ET.fromstring(svg)
    max_g = next(
        g for g in root.iter(f"{ns}g") if any(t.attrib.get("data-sim-tag") == "MaxBlock" for t in g.iter(f"{ns}text"))
    )
    max_rect = max_g.find(f"{ns}rect")
    mx0 = float(max_rect.attrib["x"])
    mx1 = mx0 + float(max_rect.attrib["width"])
    my0 = float(max_rect.attrib["y"])
    my1 = my0 + float(max_rect.attrib["height"])

    polys = list(root.iter(f"{ns}polyline"))
    assert polys
    for poly in polys:
        pts = [tuple(map(float, pt.split(","))) for pt in poly.attrib["points"].split()]
        for (x1, y1), (x2, y2) in pairwise(pts):
            if abs(x1 - x2) < 0.5 and max(y1, y2) > my0 and min(y1, y2) < my1:
                assert not (mx0 - 2.0 <= x1 <= mx1 + 2.0), f"Vertical wire x={x1} crosses MaxBlock [{mx0}, {mx1}]"


def test_anonymous_operator_width_clears_four_grid_pitch() -> None:
    """Short anonymous operators (OR/NOT/AND) stay 3-grid-compact so 4-grid neighbors never overlap."""
    from open_co3.render.svg_cfc_layout import block_w

    assert block_w("OR", ["", ""], [""]) == 68.0
    assert block_w("NOT", [""], [""]) == 68.0
    assert block_w("SMC_GroupPower", ["AxisGroup", "Enable"], ["Status"]) >= 116.0

    cfc = {
        "inVariables": [
            {"localId": "10", "expression": "PowerOn", "pos": (2, 7)},
            {"localId": "11", "expression": "GlobalPower", "pos": (2, 8)},
        ],
        "outVariables": [],
        "blocks": [
            {
                "localId": "1",
                "typeName": "SMC_GroupPower",
                "instanceName": "PowerGrp",
                "pos": (14, 1),
                "inputs": ["AxisGroup", "Enable", "bRegulatorOn", "bDriveStart"],
                "outputs": ["Status", "Busy", "Error", "ErrorID"],
            },
            {
                "localId": "2",
                "typeName": "OR",
                "instanceName": "",
                "callType": "operator",
                "pos": (10, 6),
                "inputs": ["", ""],
                "outputs": [""],
            },
        ],
        "wires": [
            {"wire_id": "w1", "from_id": "10", "from_pin": "", "to_id": "2", "to_pin": "IN1"},
            {"wire_id": "w2", "from_id": "11", "from_pin": "", "to_id": "2", "to_pin": "IN2"},
            {"wire_id": "w3", "from_id": "2", "from_pin": "OUT1", "to_id": "1", "to_pin": "bDriveStart"},
        ],
        "comments": [],
    }
    svg = render_cfc_svg(PouInfo(name="ActPower", pou_type="program", language="CFC", cfc=cfc))
    ns = "{http://www.w3.org/2000/svg}"
    root = ET.fromstring(svg)
    block_rects: dict[str, tuple[float, float, float, float]] = {}
    for g in root.iter(f"{ns}g"):
        nid = g.attrib.get("data-sim-node-id", "")
        if "cfc.block:" not in nid:
            continue
        r = g.find(f"{ns}rect")
        assert r is not None
        x, y, w, h = float(r.attrib["x"]), float(r.attrib["y"]), float(r.attrib["width"]), float(r.attrib["height"])
        block_rects[nid] = (x, y, x + w, y + h)
    assert len(block_rects) == 2
    b_power, b_or = sorted(block_rects.values(), key=lambda b: b[0], reverse=True)
    assert b_or[2] < b_power[0] - 20.0, f"OR right edge {b_or[2]} overlaps PowerGrp left edge {b_power[0]}"


def test_v3_cfc_inout_pin_and_multiline_comments() -> None:
    """V3 CFC VAR_IN_OUT pin GUID renders '↔' and multiline comments split cleanly."""
    from open_co3.v3.cfc import decode_cfc
    from open_co3.v3.guids import CFC_TYPE_BOX_ELEMENT, CFC_TYPE_COMMENT, CFC_TYPE_INOUT_PIN

    impl = {
        "Items": {
            "InnerList": [
                {
                    "_type": CFC_TYPE_BOX_ELEMENT,
                    "Id": 10,
                    "Bounds": "20, 10, 0, 0",
                    "KindOfCall": "FunctionBlock",
                    "Inputs": {
                        "InnerList": [
                            {"_type": "c994f6e0-311a-4a1c-bc38-75fe34892406", "Id": 11, "Negated": False},
                            {"_type": CFC_TYPE_INOUT_PIN, "Id": 12, "Negated": False},
                        ]
                    },
                    "Outputs": {"InnerList": [{"Id": 13, "Negated": False}]},
                    "Texts": {
                        "InnerList": [
                            {"Text": "xExecute"},
                            {"Text": "geoLocation"},
                            {"Text": "xDone"},
                            {"Text": "GeoLocator"},
                            {"Text": "locByName"},
                        ]
                    },
                },
                {
                    "_type": CFC_TYPE_COMMENT,
                    "Id": 20,
                    "Bounds": "2, 2, 0, 0",
                    "Text": {"Text": "NOTE:\r\nBuffer location data locally to reduce daily API calls."},
                },
            ]
        }
    }
    cfc = decode_cfc(impl)
    assert cfc["blocks"][0]["inout_inputs"] == [1]
    pou = PouInfo(name="GeoDemo", pou_type="program", language="CFC", cfc=cfc)
    svg = render_cfc_svg(pou)
    assert "↔" in svg
    assert "Buffer location data locally to reduce daily API calls." in svg
