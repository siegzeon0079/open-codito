"""Regression tests for V3 SFC branch tree decoding and IEC / CODESYS SVG rendering."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_co3.ir.models import PouInfo
from open_co3.render.svg_sfc import render_sfc_svg
from open_co3.v3.guids import (
    SFC_ATTR_ACTION_PREFIX,
    SFC_ATTR_ENTRY_ACTION_PREFIX,
    SFC_ATTR_EXIT_ACTION_PREFIX,
    SFC_ATTR_INITIAL_PREFIX,
    SFC_ATTR_NAME_PREFIX,
    SFC_ATTR_PARALLEL_PREFIX,
    SFC_TYPE_BRANCH,
    SFC_TYPE_CONTAINER,
    SFC_TYPE_JUMP,
    SFC_TYPE_STEP,
    SFC_TYPE_TRANSITION,
)
from open_co3.v3.sfc import decode_sfc

NS = "{http://www.w3.org/2000/svg}"


def _attr(prefix: str, value: str) -> dict:
    return {"AttributeId": f"{prefix}-0000-0000-0000-000000000000", "Value": {"Value": value}}


def _step(lid: int, name: str, *, initial: bool = False, main: str = "", entry: str = "", exit_: str = "") -> dict:
    attrs = [_attr(SFC_ATTR_NAME_PREFIX, name), _attr(SFC_ATTR_INITIAL_PREFIX, "TRUE" if initial else "FALSE")]
    if main:
        attrs.append(_attr(SFC_ATTR_ACTION_PREFIX, main))
    if entry:
        attrs.append(_attr(SFC_ATTR_ENTRY_ACTION_PREFIX, entry))
    if exit_:
        attrs.append(_attr(SFC_ATTR_EXIT_ACTION_PREFIX, exit_))
    return {"_type": SFC_TYPE_STEP, "Id": lid, "Attributes": attrs, "ElementList": {"InnerList": []}}


def _trans(lid: int, cond: str) -> dict:
    return {
        "_type": SFC_TYPE_TRANSITION,
        "Id": lid,
        "VariableName": "",
        "Attributes": [_attr(SFC_ATTR_NAME_PREFIX, cond)],
    }


def _jump(lid: int, target: str) -> dict:
    return {"_type": SFC_TYPE_JUMP, "Id": lid, "Attributes": [_attr(SFC_ATTR_NAME_PREFIX, target)]}


def _container(lid: int, children: list[dict]) -> dict:
    return {"_type": SFC_TYPE_CONTAINER, "Id": lid, "ElementList": {"InnerList": children}}


def _branch(lid: int, arms: list[list[dict]], *, parallel: bool = False) -> dict:
    return {
        "_type": SFC_TYPE_BRANCH,
        "Id": lid,
        "Attributes": [_attr(SFC_ATTR_PARALLEL_PREFIX, "TRUE" if parallel else "FALSE")],
        "ElementList": {"InnerList": [_container(lid * 10 + i, arm) for i, arm in enumerate(arms)]},
    }


def _box_ctrl_pou() -> PouInfo:
    root_obj = _container(
        1,
        [
            _step(2, "START", initial=True, main="START_Action"),
            _trans(3, "bForward"),
            _step(4, "MOVE_FWD", main="MOVE_Action", entry="MOVE_Entry", exit_="MOVE_Exit"),
            _trans(5, "bReady"),
            _step(6, "WAIT", main="WAIT_Action"),
            _branch(
                7,
                [
                    [_trans(8, "bHomePos")],
                    [_trans(9, "bForward"), _jump(10, "MOVE_FWD")],
                ],
                parallel=False,
            ),
            _jump(11, "START"),
        ],
    )
    return PouInfo(name="BoxCtrl", pou_type="functionBlock", language="SFC", sfc=decode_sfc({"Root": root_obj}))


def test_v3_sfc_alternative_branch_codesys_and_iec_modes() -> None:
    """Alternative branch renders CODESYS jump glyphs + E/X or IEC loop-back lines + P1/P0."""
    pou = _box_ctrl_pou()
    decoded = pou.sfc or {}
    assert len(decoded["steps"]) == 3
    assert [t["condition"] for t in decoded["transitions"]] == ["bForward", "bReady", "bHomePos", "bForward"]
    assert [j["target"] for j in decoded["jumps"]] == ["MOVE_FWD", "START"]

    # CODESYS mode: detached jump glyphs and native E/X qualifiers
    cds_root = ET.fromstring(render_sfc_svg(pou, style="codesys"))
    assert len([el for el in cds_root.iter(f"{NS}line") if el.attrib.get("class") == "sfc-alt-bar"]) == 1
    assert len([el for el in cds_root.iter(f"{NS}polygon") if el.attrib.get("class") == "sfc-jump"]) == 2
    cds_texts = {el.text for el in cds_root.iter(f"{NS}text")}
    assert {"E", "X", "START", "MOVE_FWD"} <= cds_texts

    # IEC 61131-3 mode (default): directed loop-back polylines and P1/P0 qualifiers
    iec_root = ET.fromstring(render_sfc_svg(pou, style="iec"))
    assert len([el for el in iec_root.iter(f"{NS}line") if el.attrib.get("class") == "sfc-alt-bar"]) == 1
    iec_jumps = [el for el in iec_root.iter(f"{NS}polyline") if el.attrib.get("class") == "sfc-iec-jump"]
    assert len(iec_jumps) == 2
    assert all(el.attrib.get("marker-end") == "url(#sfc-arrow)" for el in iec_jumps)
    by_tgt = {
        el.attrib.get("data-sim-tag"): [tuple(map(float, pt.split(","))) for pt in el.attrib["points"].split()]
        for el in iec_jumps
    }
    assert by_tgt["START"][2][0] < by_tgt["START"][0][0]  # left arm loops left
    assert by_tgt["MOVE_FWD"][2][0] > by_tgt["MOVE_FWD"][0][0]  # right arm loops right (0 crossings)
    iec_texts = {el.text for el in iec_root.iter(f"{NS}text")}
    assert {"P1", "P0"} <= iec_texts
    assert "E" not in iec_texts and "X" not in iec_texts


def test_v3_sfc_parallel_branch_renders_double_bars() -> None:
    """Parallel branch with two continuing arms draws double divergence and convergence bars."""
    root_obj = _container(
        1,
        [
            _step(2, "INIT", initial=True),
            _trans(3, "bGo"),
            _branch(4, [[_step(5, "LEFT_OP")], [_step(6, "RIGHT_OP")]], parallel=True),
            _trans(7, "bAllDone"),
            _jump(8, "INIT"),
        ],
    )
    decoded = decode_sfc({"Root": root_obj})
    branch_node = next(n for n in decoded["tree"] if n["kind"] == "branch")
    assert branch_node["parallel"] is True

    pou = PouInfo(name="ParCtrl", pou_type="program", language="SFC", sfc=decoded)
    root = ET.fromstring(render_sfc_svg(pou))
    par_bars = [el for el in root.iter(f"{NS}line") if el.attrib.get("class") == "sfc-parallel-bar"]
    assert len(par_bars) == 4  # 2 for divergence + 2 for convergence

    step_xs = {
        el.attrib["data-sim-tag"]: float(el.find(f"{NS}rect").attrib["x"])
        for el in root.iter(f"{NS}g")
        if el.attrib.get("data-sim-tag", "").startswith("sfc.step.")
    }
    assert step_xs["sfc.step.RIGHT_OP"] > step_xs["sfc.step.LEFT_OP"] + 160.0


def test_sfc_iec_61131_3_concatenated_action_blocks() -> None:
    """Action blocks stack flush (0px gap) with one centered horizontal link line."""
    root_obj = _container(1, [_step(2, "MOVE_FWD", initial=True, main="MOVE_Action", entry="MOVE_Entry")])
    decoded = decode_sfc({"Root": root_obj})
    root = ET.fromstring(render_sfc_svg(PouInfo(name="ActTest", pou_type="program", language="SFC", sfc=decoded)))

    act_rects = [
        el.find(f"{NS}rect")
        for el in root.iter(f"{NS}g")
        if el.attrib.get("data-sim-tag", "").startswith("sfc.action.")
    ]
    assert len(act_rects) == 2
    y0, h0 = float(act_rects[0].attrib["y"]), float(act_rects[0].attrib["height"])
    y1 = float(act_rects[1].attrib["y"])
    act_x = float(act_rects[0].attrib["x"])
    assert y1 == y0 + h0

    step_g = next(el for el in root.iter(f"{NS}g") if el.attrib.get("data-sim-tag") == "sfc.step.MOVE_FWD")
    step_rect = step_g.findall(f"{NS}rect")[-1]
    step_right = float(step_rect.attrib["x"]) + float(step_rect.attrib["width"])
    step_mid_y = float(step_rect.attrib["y"]) + float(step_rect.attrib["height"]) / 2
    assert step_mid_y == y0 + h0 / 2

    connectors = [
        el
        for el in root.iter(f"{NS}line")
        if step_right - 0.5 <= float(el.attrib["x1"]) <= act_x + 0.5
        and step_right - 0.5 <= float(el.attrib["x2"]) <= act_x + 0.5
        and not (float(el.attrib["x1"]) == float(el.attrib["x2"]) == act_x)
    ]
    assert len(connectors) == 1
    assert float(connectors[0].attrib["y1"]) == float(connectors[0].attrib["y2"]) == step_mid_y


def test_sfc_step_after_branch_clears_sibling_jump_arm() -> None:
    """A step following a 1-continuing-arm branch clears sibling jump glyphs/labels."""
    root_obj = _container(
        1,
        [
            _step(2, "Power_On", initial=True, main="Power_On_Action"),
            _branch(
                3,
                [[_trans(4, "Powered")], [_trans(5, "Error"), _jump(6, "ResetErrorInDrives")]],
                parallel=False,
            ),
            _step(7, "SetPosition", main="SetPosition_Action", entry="SetPosition_Entry"),
            _trans(8, "PosSet"),
            _jump(9, "Power_On"),
        ],
    )
    decoded = decode_sfc({"Root": root_obj})
    svg = render_sfc_svg(PouInfo(name="MotionCtrl", pou_type="program", language="SFC", sfc=decoded), style="codesys")
    root = ET.fromstring(svg)

    jump_txt = next(el for el in root.iter(f"{NS}text") if el.attrib.get("data-sim-tag") == "ResetErrorInDrives")
    jump_y = float(jump_txt.attrib["y"])

    setpos_act = next(
        el.find(f"{NS}rect")
        for el in root.iter(f"{NS}g")
        if el.attrib.get("data-sim-tag") == "sfc.action.SetPosition_Action"
    )
    assert float(setpos_act.attrib["y"]) > jump_y + 12.0


def test_plcopen_xml_sfc_reconstructs_branch_tree_for_both_styles() -> None:
    """PLCopen XML <SFC> with selectionDivergence/Convergence emits a branch tree."""
    from open_co3.xml.plcopen_sfc import decode_sfc as decode_xml_sfc

    xml_str = """<SFC xmlns="http://www.plcopen.org/xml/tc6_0200">
      <step localId="1" name="Init" initialStep="true"><position x="100" y="20"/></step>
      <inVariable localId="10"><expression>bStart</expression></inVariable>
      <transition localId="2">
        <position x="100" y="60"/>
        <connectionPointIn><connection refLocalId="1"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="10"/></connectionPointIn></condition>
      </transition>
      <step localId="3" name="Dispatch">
        <position x="100" y="100"/>
        <connectionPointIn><connection refLocalId="2"/></connectionPointIn>
      </step>
      <selectionDivergence localId="4">
        <position x="100" y="140"/>
        <connectionPointIn><connection refLocalId="3"/></connectionPointIn>
      </selectionDivergence>
      <inVariable localId="11"><expression>bLeft</expression></inVariable>
      <transition localId="5">
        <position x="100" y="180"/>
        <connectionPointIn><connection refLocalId="4"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="11"/></connectionPointIn></condition>
      </transition>
      <step localId="6" name="LeftStep">
        <position x="100" y="220"/>
        <connectionPointIn><connection refLocalId="5"/></connectionPointIn>
      </step>
      <inVariable localId="12"><expression>bRight</expression></inVariable>
      <transition localId="7">
        <position x="300" y="180"/>
        <connectionPointIn><connection refLocalId="4"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="12"/></connectionPointIn></condition>
      </transition>
      <step localId="8" name="RightStep">
        <position x="300" y="220"/>
        <connectionPointIn><connection refLocalId="7"/></connectionPointIn>
      </step>
      <selectionConvergence localId="9">
        <position x="100" y="260"/>
        <connectionPointIn><connection refLocalId="6"/></connectionPointIn>
        <connectionPointIn><connection refLocalId="8"/></connectionPointIn>
      </selectionConvergence>
      <jumpStep localId="13" targetName="Init">
        <position x="100" y="300"/>
        <connectionPointIn><connection refLocalId="9"/></connectionPointIn>
      </jumpStep>
    </SFC>"""
    decoded = decode_xml_sfc(ET.fromstring(xml_str))
    branch = next(n for n in decoded["tree"] if n["kind"] == "branch")
    assert branch["parallel"] is False
    assert len(branch["arms"]) == 2

    pou = PouInfo(name="XmlLogic", pou_type="program", language="SFC", sfc=decoded)
    iec_root = ET.fromstring(render_sfc_svg(pou, style="iec"))
    cds_root = ET.fromstring(render_sfc_svg(pou, style="codesys"))
    assert len([el for el in iec_root.iter(f"{NS}line") if el.attrib.get("class") == "sfc-alt-bar"]) == 2
    assert len([el for el in iec_root.iter(f"{NS}polyline") if el.attrib.get("class") == "sfc-iec-jump"]) == 1
    assert len([el for el in cds_root.iter(f"{NS}polygon") if el.attrib.get("class") == "sfc-jump"]) == 1


def test_plcopen_nested_branch_order_drop_down_jump_and_long_labels() -> None:
    """Nested divergence with x=0 sorts by leftmost child, enclosed jump drops below loop, labels stay unclipped."""
    from open_co3.xml.plcopen_sfc import decode_sfc as decode_xml_sfc

    c1 = "GVL.SortingArray[WORD_TO_INT(Counter.StoreBlock)] = 1 AND GVL.ValveControl"
    c2 = "GVL.SortingArray[WORD_TO_INT(Counter.StoreBlock)] = 2 AND GVL.ValveControl"
    c3 = "GVL.SortingArray[WORD_TO_INT(Counter.StoreBlock)] = 3 AND GVL.ValveControl"
    xml_str = f"""<SFC xmlns="http://www.plcopen.org/xml/tc6_0200">
      <step localId="1" name="Init" initialStep="true"><position x="100" y="20"/></step>
      <inVariable localId="10"><expression>bStart</expression></inVariable>
      <transition localId="2">
        <position x="100" y="60"/>
        <connectionPointIn><connection refLocalId="1"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="10"/></connectionPointIn></condition>
      </transition>
      <step localId="3" name="RepeatSort">
        <position x="100" y="100"/>
        <connectionPointIn><connection refLocalId="2"/></connectionPointIn>
      </step>
      <selectionDivergence localId="4">
        <position x="0" y="0"/>
        <connectionPointIn><connection refLocalId="3"/></connectionPointIn>
      </selectionDivergence>
      <inVariable localId="11"><expression>{c1}</expression></inVariable>
      <transition localId="5">
        <position x="100" y="160"/>
        <connectionPointIn><connection refLocalId="4"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="11"/></connectionPointIn></condition>
      </transition>
      <step localId="6" name="MoveBlue">
        <position x="100" y="200"/>
        <connectionPointIn><connection refLocalId="5"/></connectionPointIn>
      </step>
      <inVariable localId="12"><expression>bDone</expression></inVariable>
      <transition localId="7">
        <position x="100" y="240"/>
        <connectionPointIn><connection refLocalId="6"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="12"/></connectionPointIn></condition>
      </transition>
      <selectionDivergence localId="20">
        <position x="0" y="0"/>
        <connectionPointIn><connection refLocalId="4"/></connectionPointIn>
      </selectionDivergence>
      <inVariable localId="21"><expression>{c2}</expression></inVariable>
      <transition localId="22">
        <position x="300" y="160"/>
        <connectionPointIn><connection refLocalId="20"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="21"/></connectionPointIn></condition>
      </transition>
      <step localId="23" name="MoveGreen">
        <position x="300" y="200"/>
        <connectionPointIn><connection refLocalId="22"/></connectionPointIn>
      </step>
      <transition localId="24">
        <position x="300" y="240"/>
        <connectionPointIn><connection refLocalId="23"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="12"/></connectionPointIn></condition>
      </transition>
      <inVariable localId="25"><expression>bReset</expression></inVariable>
      <transition localId="26">
        <position x="500" y="160"/>
        <connectionPointIn><connection refLocalId="20"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="25"/></connectionPointIn></condition>
      </transition>
      <step localId="27" name="CloseMotor4">
        <position x="500" y="200"/>
        <connectionPointIn><connection refLocalId="26"/></connectionPointIn>
      </step>
      <inVariable localId="28"><expression>TRUE</expression></inVariable>
      <transition localId="29">
        <position x="500" y="240"/>
        <connectionPointIn><connection refLocalId="27"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="28"/></connectionPointIn></condition>
      </transition>
      <jumpStep localId="30" targetName="Init">
        <position x="500" y="280"/>
        <connectionPointIn><connection refLocalId="29"/></connectionPointIn>
      </jumpStep>
      <inVariable localId="31"><expression>{c3}</expression></inVariable>
      <transition localId="32">
        <position x="700" y="160"/>
        <connectionPointIn><connection refLocalId="20"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="31"/></connectionPointIn></condition>
      </transition>
      <step localId="33" name="MoveRed">
        <position x="700" y="200"/>
        <connectionPointIn><connection refLocalId="32"/></connectionPointIn>
      </step>
      <transition localId="34">
        <position x="700" y="240"/>
        <connectionPointIn><connection refLocalId="33"/></connectionPointIn>
        <condition><connectionPointIn><connection refLocalId="12"/></connectionPointIn></condition>
      </transition>
      <selectionConvergence localId="40">
        <position x="0" y="0"/>
        <connectionPointIn><connection refLocalId="24"/></connectionPointIn>
        <connectionPointIn><connection refLocalId="34"/></connectionPointIn>
      </selectionConvergence>
      <selectionConvergence localId="41">
        <position x="0" y="0"/>
        <connectionPointIn><connection refLocalId="7"/></connectionPointIn>
        <connectionPointIn><connection refLocalId="40"/></connectionPointIn>
      </selectionConvergence>
      <jumpStep localId="42" targetName="RepeatSort">
        <position x="100" y="340"/>
        <connectionPointIn><connection refLocalId="41"/></connectionPointIn>
      </jumpStep>
    </SFC>"""

    decoded = decode_xml_sfc(ET.fromstring(xml_str))
    pou = PouInfo(name="SortLogic", pou_type="program", language="SFC", sfc=decoded)
    root = ET.fromstring(render_sfc_svg(pou, style="iec"))

    step_xs = {
        el.attrib["data-sim-tag"]: float(el.findall(f"{NS}rect")[-1].attrib["x"])
        for el in root.iter(f"{NS}g")
        if el.attrib.get("data-sim-tag", "").startswith("sfc.step.")
    }
    assert step_xs["sfc.step.MoveBlue"] < step_xs["sfc.step.MoveGreen"]
    assert step_xs["sfc.step.MoveGreen"] < step_xs["sfc.step.CloseMotor4"]
    assert step_xs["sfc.step.CloseMotor4"] < step_xs["sfc.step.MoveRed"]

    texts = {el.text for el in root.iter(f"{NS}text")}
    assert {c1, c2, c3} <= texts

    jumps = {
        el.attrib.get("data-sim-tag"): [tuple(map(float, pt.split(","))) for pt in el.attrib["points"].split()]
        for el in root.iter(f"{NS}polyline")
        if el.attrib.get("class") == "sfc-iec-jump"
    }
    assert "Init" in jumps and "RepeatSort" in jumps
    init_drop_y = jumps["Init"][1][1]
    repeat_drop_y = jumps["RepeatSort"][1][1]
    assert init_drop_y > repeat_drop_y
    assert jumps["Init"][2][0] < jumps["RepeatSort"][2][0]

    # CODESYS PLCopen XML often exports x="0" on every SFC element; document order must still keep MoveBlue left
    zero_x_xml = xml_str
    for coord in ('x="100"', 'x="300"', 'x="500"', 'x="700"'):
        zero_x_xml = zero_x_xml.replace(coord, 'x="0"')
    zero_decoded = decode_xml_sfc(ET.fromstring(zero_x_xml))
    zero_pou = PouInfo(name="SortLogicZeroX", pou_type="program", language="SFC", sfc=zero_decoded)
    zero_root = ET.fromstring(render_sfc_svg(zero_pou, style="iec"))
    zero_xs = {
        el.attrib["data-sim-tag"]: float(el.findall(f"{NS}rect")[-1].attrib["x"])
        for el in zero_root.iter(f"{NS}g")
        if el.attrib.get("data-sim-tag", "").startswith("sfc.step.")
    }
    assert zero_xs["sfc.step.MoveBlue"] < zero_xs["sfc.step.MoveGreen"]
    assert zero_xs["sfc.step.MoveGreen"] < zero_xs["sfc.step.CloseMotor4"] < zero_xs["sfc.step.MoveRed"]
