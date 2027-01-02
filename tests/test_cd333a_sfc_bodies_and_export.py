"""CD3.33a: SFC step/action/transition body extraction & native .export SFC branch-tree parity."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from open_co3.cli.formatters import print_report
from open_co3.ir.models import PouInfo
from open_co3.ir.sfc_link import link_sfc_bodies
from open_co3.render.sfc_st import sfc_to_st
from open_co3.render.svg_sfc import render_sfc_svg
from open_co3.v3.guids import (
    SFC_ATTR_INITIAL_PREFIX,
    SFC_ATTR_NAME_PREFIX,
    SFC_ATTR_PARALLEL_PREFIX,
    SFC_ATTR_QUALIFIER_PREFIX,
    SFC_TYPE_BRANCH,
    SFC_TYPE_JUMP,
    SFC_TYPE_STEP,
    SFC_TYPE_STEP_ACTION,
    SFC_TYPE_TRANSITION,
    V3_IMPL_SFC,
    V3_IMPL_ST,
    V3_TYPE_ACTION,
    V3_TYPE_POU,
    V3_TYPE_TRANSITION,
)
from open_co3.xml.native_export import parse_codesys_v3_export
from open_co3.xml.plcopen import parse_plcopen_xml


def _attr_xml(prefix: str, value: str) -> str:
    gid = f"{prefix}-0000-0000-0000-000000000000"
    return (
        '<Single Type="{38391c6d-6d4a-42f8-8ee7-9f45e5adafa8}" Method="IArchivable">'
        f'<Single Name="AttributeId" Type="System.Guid">{gid}</Single>'
        '<Single Name="Value" Type="{778c8bac-3fa0-41e1-99d3-2b628d12def3}" Method="IArchivable">'
        f'<Single Name="Value" Type="string">{value}</Single>'
        "</Single></Single>"
    )


def _step_xml(lid: int, name: str, *, initial: bool = False, actions: list[tuple[str, str]] | None = None) -> str:
    act_xml = ""
    for aid, (qual, target) in enumerate(actions or [], start=1):
        act_xml += (
            f'<Single Type="{{{SFC_TYPE_STEP_ACTION}}}" Method="IArchivable">'
            f'<Single Name="Id" Type="long">{lid * 10 + aid}</Single>'
            '<List Name="Attributes">'
            f"{_attr_xml(SFC_ATTR_NAME_PREFIX, target)}"
            f"{_attr_xml(SFC_ATTR_QUALIFIER_PREFIX, qual)}"
            "</List></Single>"
        )
    return (
        f'<Single Type="{{{SFC_TYPE_STEP}}}" Method="IArchivable">'
        f'<Single Name="Id" Type="long">{lid}</Single>'
        '<List Name="Attributes">'
        f"{_attr_xml(SFC_ATTR_NAME_PREFIX, name)}"
        f"{_attr_xml(SFC_ATTR_INITIAL_PREFIX, 'True' if initial else 'False')}"
        "</List>"
        '<Single Name="ElementList" Type="{587d6556-cfe6-4e76-9cc9-fc0daf0c8c29}" Method="IArchivable">'
        f'<List Name="InnerList">{act_xml}</List>'
        "</Single></Single>"
    )


def _trans_xml(lid: int, cond: str) -> str:
    return (
        f'<Single Type="{{{SFC_TYPE_TRANSITION}}}" Method="IArchivable">'
        f'<Single Name="Id" Type="long">{lid}</Single>'
        f'<Single Name="VariableName" Type="string">{cond}</Single>'
        '<List Name="Attributes">'
        f"{_attr_xml(SFC_ATTR_NAME_PREFIX, cond)}"
        "</List></Single>"
    )


def _jump_xml(lid: int, target: str) -> str:
    return (
        f'<Single Type="{{{SFC_TYPE_JUMP}}}" Method="IArchivable">'
        f'<Single Name="Id" Type="long">{lid}</Single>'
        '<List Name="Attributes">'
        f"{_attr_xml(SFC_ATTR_NAME_PREFIX, target)}"
        "</List></Single>"
    )


def _arm_xml(inner: str) -> str:
    return (
        '<Single Type="{74f81948-1328-492c-b6c1-a9ea72048b28}" Method="IArchivable">'
        '<Single Name="ElementList" Type="{587d6556-cfe6-4e76-9cc9-fc0daf0c8c29}" Method="IArchivable">'
        f'<List Name="InnerList">{inner}</List>'
        "</Single></Single>"
    )


def _branch_xml(lid: int, *, parallel: bool, arms: list[str]) -> str:
    arms_xml = "".join(_arm_xml(a) for a in arms)
    return (
        f'<Single Type="{{{SFC_TYPE_BRANCH}}}" Method="IArchivable">'
        f'<Single Name="Id" Type="long">{lid}</Single>'
        '<List Name="Attributes">'
        f"{_attr_xml(SFC_ATTR_PARALLEL_PREFIX, 'True' if parallel else 'False')}"
        "</List>"
        '<Single Name="ElementList" Type="{587d6556-cfe6-4e76-9cc9-fc0daf0c8c29}" Method="IArchivable">'
        f'<List Name="InnerList">{arms_xml}</List>'
        "</Single></Single>"
    )


def _build_branched_sfc_export() -> bytes:
    """Synthetic CODESYS V3 .export with alternative + parallel SFC branches and child Action/Transition."""
    pou_gid = "11111111-1111-1111-1111-111111111111"
    act_gid = "22222222-2222-2222-2222-222222222222"
    trn_gid = "33333333-3333-3333-3333-333333333333"

    alt_branch = _branch_xml(
        20,
        parallel=False,
        arms=[
            _trans_xml(21, "TrReady") + _step_xml(22, "RunFast", actions=[("N", "DoFast")]),
            _trans_xml(23, "xSlow") + _step_xml(24, "RunSlow"),
        ],
    )
    par_branch = _branch_xml(
        30,
        parallel=True,
        arms=[
            _step_xml(31, "PumpA"),
            _step_xml(32, "PumpB"),
        ],
    )
    root_inner = (
        _step_xml(10, "Init", initial=True)
        + alt_branch
        + _trans_xml(25, "xDone")
        + par_branch
        + _jump_xml(40, "Init")
    )

    xml_str = f"""<?xml version="1.0" encoding="utf-8"?>
<ExportFile>
  <StructuredView Guid="{{d9b2b2cc-ea99-4c3b-aa42-1e5c49e65b84}}">
    <Single Type="{{3daac056-204b-4697-8db6-4231d5509142}}" Method="IArchivable">
      <List2 Name="EntryList">
        <Single Type="{{6198ad31-4b98-445c-927f-3258a0e82fe3}}" Method="IArchivable">
          <Single Name="MetaObject" Type="{{81297157-7ec9-45ce-845e-84cab2b88ade}}" Method="IArchivable">
            <Single Name="Guid" Type="System.Guid">{pou_gid}</Single>
            <Single Name="ParentGuid" Type="System.Guid">00000000-0000-0000-0000-000000000000</Single>
            <Single Name="Name" Type="string">BatchSfc</Single>
            <Single Name="TypeGuid" Type="System.Guid">{V3_TYPE_POU}</Single>
          </Single>
          <Single Name="Object" Type="{{{V3_TYPE_POU}}}" Method="IArchivable">
            <Single Name="Interface" Type="{{a9ed5b7e-75c5-4651-af16-d2c27e98cb94}}" Method="IArchivable">
              <Single Name="TextDocument" Type="{{f3878285-8e4f-490b-bb1b-9acbb7eb04db}}" Method="IArchivable">
                <List Name="TextLines">
                  <Single Type="{{a5de0b0b-1cb5-4913-ac21-9d70293ec00d}}" Method="IArchivable">
                    <Single Name="Text" Type="string">PROGRAM BatchSfc</Single>
                  </Single>
                </List>
              </Single>
            </Single>
            <Single Name="Implementation" Type="{{{V3_IMPL_SFC}}}" Method="IArchivable">
              <Single Name="Root" Type="{{74f81948-1328-492c-b6c1-a9ea72048b28}}" Method="IArchivable">
                <Single Name="ElementList" Type="{{587d6556-cfe6-4e76-9cc9-fc0daf0c8c29}}" Method="IArchivable">
                  <List Name="InnerList">{root_inner}</List>
                </Single>
              </Single>
            </Single>
          </Single>
        </Single>
        <Single Type="{{6198ad31-4b98-445c-927f-3258a0e82fe3}}" Method="IArchivable">
          <Single Name="MetaObject" Type="{{81297157-7ec9-45ce-845e-84cab2b88ade}}" Method="IArchivable">
            <Single Name="Guid" Type="System.Guid">{act_gid}</Single>
            <Single Name="ParentGuid" Type="System.Guid">{pou_gid}</Single>
            <Single Name="Name" Type="string">DoFast</Single>
            <Single Name="TypeGuid" Type="System.Guid">{V3_TYPE_ACTION}</Single>
          </Single>
          <Single Name="Object" Type="{{{V3_TYPE_ACTION}}}" Method="IArchivable">
            <Single Name="Implementation" Type="{{{V3_IMPL_ST}}}" Method="IArchivable">
              <Single Name="TextDocument" Type="{{f3878285-8e4f-490b-bb1b-9acbb7eb04db}}" Method="IArchivable">
                <List Name="TextLines">
                  <Single Type="{{a5de0b0b-1cb5-4913-ac21-9d70293ec00d}}" Method="IArchivable">
                    <Single Name="Text" Type="string">rSpeed := 100.0;</Single>
                  </Single>
                </List>
              </Single>
            </Single>
          </Single>
        </Single>
        <Single Type="{{6198ad31-4b98-445c-927f-3258a0e82fe3}}" Method="IArchivable">
          <Single Name="MetaObject" Type="{{81297157-7ec9-45ce-845e-84cab2b88ade}}" Method="IArchivable">
            <Single Name="Guid" Type="System.Guid">{trn_gid}</Single>
            <Single Name="ParentGuid" Type="System.Guid">{pou_gid}</Single>
            <Single Name="Name" Type="string">TrReady</Single>
            <Single Name="TypeGuid" Type="System.Guid">{V3_TYPE_TRANSITION}</Single>
          </Single>
          <Single Name="Object" Type="{{{V3_TYPE_TRANSITION}}}" Method="IArchivable">
            <Single Name="Implementation" Type="{{{V3_IMPL_ST}}}" Method="IArchivable">
              <Single Name="TextDocument" Type="{{f3878285-8e4f-490b-bb1b-9acbb7eb04db}}" Method="IArchivable">
                <List Name="TextLines">
                  <Single Type="{{a5de0b0b-1cb5-4913-ac21-9d70293ec00d}}" Method="IArchivable">
                    <Single Name="Text" Type="string">TrReady := xStart AND NOT xFault;</Single>
                  </Single>
                </List>
              </Single>
            </Single>
          </Single>
        </Single>
      </List2>
    </Single>
  </StructuredView>
</ExportFile>
"""
    return xml_str.encode("utf-8")


def test_native_export_sfc_branch_tree_and_linked_bodies(capsys: pytest.CaptureFixture[str]) -> None:
    """Native .export SFC decodes alt+parallel branch trees and links child Action/Transition bodies."""
    summary = parse_codesys_v3_export(_build_branched_sfc_export(), "batch_sfc.export")
    sfc_pou = next(p for p in summary.pous if p.name == "BatchSfc")
    assert sfc_pou.sfc is not None
    tree = sfc_pou.sfc["tree"]
    branches = [n for n in tree if n.get("kind") == "branch"]
    assert len(branches) == 2
    assert branches[0]["parallel"] is False and len(branches[0]["arms"]) == 2
    assert branches[1]["parallel"] is True and len(branches[1]["arms"]) == 2

    # Linked action & transition bodies
    assert sfc_pou.sfc["action_bodies"]["DoFast"]["st_code"] == "rSpeed := 100.0;"
    assert sfc_pou.sfc["transition_bodies"]["TrReady"]["st_code"] == "TrReady := xStart AND NOT xFault;"

    # Both IEC and CODESYS SVGs render cleanly
    for style in ("iec", "codesys"):
        svg = render_sfc_svg(sfc_pou, style=style)
        ET.fromstring(svg)
        assert "PumpA" in svg and "PumpB" in svg

    # sfc_to_st inlines linked ST action & transition bodies
    st = sfc_to_st(sfc_pou.sfc, sfc_pou.name)
    assert "rSpeed := 100.0;" in st
    assert "IF xStart AND NOT xFault THEN (* TrReady *)" in st

    # CLI --nwl prints step action targets plus ActionBody and TransBody summaries
    print_report([summary], dump_nwl=True, nwl_filter="BatchSfc")
    out = capsys.readouterr().out
    assert "Step RunFast Actions(N:DoFast)" in out
    assert "ActionBody DoFast [ST]: rSpeed := 100.0;" in out
    assert "TransBody TrReady [ST]: TrReady := xStart AND NOT xFault;" in out


def test_plcopen_xml_sfc_actions_and_transitions_linked() -> None:
    """PLCopen TC6 XML extracts both <actions> and <transitions> and links them to parent SFC."""
    xml_bytes = b"""<?xml version="1.0" encoding="utf-8"?>
<project xmlns="http://www.plcopen.org/xml/tc6_0200">
  <fileHeader companyName="Test" productName="CODESYS" productVersion="3.5" creationDateTime="2027-01-01T00:00:00"/>
  <types>
    <pous>
      <pou name="MixSfc" pouType="program">
        <interface/>
        <actions>
          <action name="MixOn">
            <body><ST><xhtml xmlns="http://www.w3.org/1999/xhtml">xMixer := TRUE;</xhtml></ST></body>
          </action>
        </actions>
        <transitions>
          <transition name="TrHot">
            <body><ST><xhtml xmlns="http://www.w3.org/1999/xhtml">rTemp &gt; 60.0</xhtml></ST></body>
          </transition>
        </transitions>
        <body>
          <SFC>
            <step localId="1" name="Idle" initialStep="true"/>
            <transition localId="2">
              <connectionPointIn><connection refLocalId="1"/></connectionPointIn>
              <condition><reference name="TrHot"/></condition>
            </transition>
            <step localId="3" name="Mix" initialStep="false">
              <connectionPointIn><connection refLocalId="2"/></connectionPointIn>
            </step>
            <actionBlock localId="4">
              <connectionPointIn><connection refLocalId="3"/></connectionPointIn>
              <action qualifier="N"><reference name="MixOn"/></action>
            </actionBlock>
          </SFC>
        </body>
      </pou>
    </pous>
  </types>
</project>
"""
    summary = parse_plcopen_xml(xml_bytes, "mix_sfc.xml")
    names = {p.name: p.pou_type for p in summary.pous}
    assert names["MixSfc.MixOn"] == "action"
    assert names["MixSfc.TrHot"] == "transition"

    sfc_pou = next(p for p in summary.pous if p.name == "MixSfc")
    assert sfc_pou.sfc is not None
    assert sfc_pou.sfc["action_bodies"]["MixOn"]["st_code"] == "xMixer := TRUE;"
    assert sfc_pou.sfc["transition_bodies"]["TrHot"]["st_code"] == "rTemp > 60.0"

    st = sfc_to_st(sfc_pou.sfc, sfc_pou.name)
    assert "xMixer := TRUE;" in st
    assert "IF rTemp > 60.0 THEN (* TrHot *)" in st


def test_link_sfc_bodies_handles_graphical_actions() -> None:
    """Graphical child actions record has_nwl/has_cfc and lower with language annotation."""
    parent = PouInfo(
        name="LineSfc",
        pou_type="program",
        language="SFC",
        sfc={
            "steps": [
                {
                    "localId": "1",
                    "name": "Run",
                    "initial": True,
                    "actions": [{"qualifier": "N", "target": "LdAct"}],
                }
            ],
            "transitions": [],
            "jumps": [],
        },
    )
    child = PouInfo(
        name="LineSfc.LdAct",
        pou_type="action",
        language="LD",
        parent_pou="LineSfc",
        member_kind="Action",
        nwl={"mode": "Ld", "networks": 1},
    )
    link_sfc_bodies([parent, child])
    assert parent.sfc["action_bodies"]["LdAct"] == {"pou": "LineSfc.LdAct", "language": "LD", "has_nwl": True}
    st = sfc_to_st(parent.sfc, parent.name)
    assert "(* N: LdAct [LD] *)" in st
    assert "LdAct();" in st


def test_child_sfc_action_links_sibling_actions_and_transitions_only() -> None:
    """An SFC-implemented child Action (e.g. Main.MotionControl) resolves sibling Main.* actions/transitions."""
    from open_co3.fbs.folder import parse_fbs_files

    main_pou = PouInfo(name="Main", pou_type="program", language="ST", st_code="MotionControl();")
    motion_sfc = PouInfo(
        name="Main.MotionControl",
        pou_type="action",
        language="SFC",
        parent_pou="Main",
        member_kind="Action",
        sfc={
            "steps": [
                {
                    "localId": "1",
                    "name": "SetPosition",
                    "initial": True,
                    "actions": [
                        {"qualifier": "N", "target": "setposition_action"},
                        {"qualifier": "X", "target": "SetPosition_Exit"},
                    ],
                }
            ],
            "transitions": [{"localId": "2", "name": "SetPosition__to__Reset", "condition": "powered"}],
            "jumps": [],
        },
    )
    act_main = PouInfo(
        name="Main.SetPosition_Action",
        pou_type="action",
        language="ST",
        parent_pou="Main",
        member_kind="Action",
        st_code="xPosReq := TRUE;",
    )
    act_exit = PouInfo(
        name="Main.SetPosition_Exit",
        pou_type="action",
        language="IL",
        parent_pou="Main",
        member_kind="Action",
        st_code="LD FALSE\nST xPosReq",
    )
    unrelated_sib = PouInfo(
        name="Main.VisuSwitching",
        pou_type="action",
        language="ST",
        parent_pou="Main",
        member_kind="Action",
        st_code="iPage := 1;",
    )
    trn_powered = PouInfo(
        name="Main.Powered",
        pou_type="transition",
        language="ST",
        parent_pou="Main",
        member_kind="Transition",
        st_code="// axis ready check\nPowered:= xDrive1Ok\nAND xDrive2Ok;",
    )
    link_sfc_bodies([main_pou, motion_sfc, act_main, act_exit, unrelated_sib, trn_powered])
    assert motion_sfc.sfc is not None
    assert set(motion_sfc.sfc["action_bodies"]) == {"setposition_action", "SetPosition_Exit"}
    assert set(motion_sfc.sfc["transition_bodies"]) == {"powered"}

    lowered = sfc_to_st(motion_sfc.sfc, motion_sfc.name)
    assert "xPosReq := TRUE;" in lowered
    # Raw IL child action is NOT mislabeled or pasted as ST statements
    assert "(* X: SetPosition_Exit [IL] *)" in lowered
    assert "SetPosition_Exit();" in lowered
    assert "LD FALSE" not in lowered
    # Multi-line ST transition with // comment and no-space := lowers cleanly
    assert "IF xDrive1Ok AND xDrive2Ok THEN (* powered *)" in lowered

    # FBS project with XML-backed SFC parent folder links child .act.st and .trans.st bodies
    sfc_export = _build_branched_sfc_export()
    fbs_summary = parse_fbs_files(
        [
            ("BatchSfc.prg.xml.v3", sfc_export),
            ("BatchSfc.prg.xml.v3^/RunSlowAct.act.st", b"rSpeed := 25.0;"),
            ("BatchSfc.prg.xml.v3^/xSlow.trans.st", b"xSlow := xEcoMode;"),
        ],
        "demo.fbsproj",
        "fbs_project",
    )
    fbs_sfc = next(p for p in fbs_summary.pous if p.name == "BatchSfc")
    assert fbs_sfc.sfc is not None
    assert fbs_sfc.sfc["action_bodies"]["RunSlowAct"]["st_code"] == "rSpeed := 25.0;"
    assert fbs_sfc.sfc["transition_bodies"]["xSlow"]["st_code"] == "xSlow := xEcoMode;"
