"""CD3.28a: PLCopen TC6 LD/FBD body parsing into NWL + fbd_tree IR."""

from __future__ import annotations

import pathlib
import re
import xml.etree.ElementTree as ET
import zipfile

import pytest

from open_co3.render.svg_fbd import nwl_to_st, render_fbd_svg
from open_co3.render.svg_fbd_canvas import render_fbd_flow_svg
from open_co3.render.svg_nwl import render_nwl_svg
from open_co3.xml.plcopen import parse_plcopen_xml
from open_co3.xref import build_xref

NS20 = "http://www.plcopen.org/xml/tc6_0200"
NS21 = "http://www.plcopen.org/xml/tc6_0201"
NS_METHOD = "http://www.3s-software.com/plcopenxml/method"
NS_PROPERTY = "http://www.3s-software.com/plcopenxml/property"
NS_ELEM = "http://www.3s-software.com/plcopenxml/fbdelementtype"
NS_CALL = "http://www.3s-software.com/plcopenxml/fbdcalltype"
NS_STCODE = "http://www.3s-software.com/plcopenxml/stcode"


def _project(ns: str, body: str, *, interface: str = "") -> bytes:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<project xmlns="{ns}">
  <types><pous>
    <pou name="TestPou" pouType="program">
      {interface}
      <body>{body}</body>
    </pou>
  </pous></types>
</project>
""".encode("ascii")


def _network_title(lid: int, title: str) -> str:
    return f"""<vendorElement localId="{lid}">
      <alternativeText><xhtml>{title}</xhtml></alternativeText>
      <addData><data name="{NS_ELEM}"><ElementType>networktitle</ElementType></data></addData>
    </vendorElement>"""


def _ld_body() -> str:
    return f"""<LD>
      <leftPowerRail localId="0"><position x="0" y="0"/><connectionPointOut formalParameter="none"/></leftPowerRail>
      <comment localId="1"><content><xhtml>Rung start comment</xhtml></content></comment>
      {_network_title(2, "Main Rung")}
      <contact localId="10" negated="false" edge="none">
        <connectionPointIn><connection refLocalId="0"/></connectionPointIn>
        <variable>A</variable>
      </contact>
      <contact localId="11" negated="true" edge="rising">
        <connectionPointIn><connection refLocalId="10"/></connectionPointIn>
        <variable>B</variable>
      </contact>
      <coil localId="12" negated="false" storage="set">
        <connectionPointIn><connection refLocalId="11"/></connectionPointIn>
        <variable>Run</variable>
      </coil>
      <contact localId="20" negated="false" edge="none">
        <connectionPointIn><connection refLocalId="0"/></connectionPointIn>
        <variable>P</variable>
      </contact>
      <contact localId="21" negated="false" edge="none">
        <connectionPointIn><connection refLocalId="0"/></connectionPointIn>
        <variable>Q</variable>
      </contact>
      <coil localId="22" negated="false" storage="reset">
        <connectionPointIn>
          <connection refLocalId="20"/><connection refLocalId="21"/>
        </connectionPointIn>
        <variable>Stop</variable>
      </coil>
      <coil localId="23" negated="false" storage="none" edge="rising">
        <connectionPointIn><connection refLocalId="20"/></connectionPointIn>
        <variable>Pulse</variable>
      </coil>
      {_network_title(3, "Timer")}
      <contact localId="31" negated="false" edge="none">
        <connectionPointIn><connection refLocalId="0"/></connectionPointIn>
        <variable>Enable</variable>
      </contact>
      <inVariable localId="30"><expression>T#2s</expression></inVariable>
      <block localId="32" typeName="TON" instanceName="timer">
        <inputVariables>
          <variable formalParameter="EN">
            <connectionPointIn><connection refLocalId="31"/></connectionPointIn>
          </variable>
          <variable formalParameter="IN">
            <connectionPointIn><connection refLocalId="31"/></connectionPointIn>
          </variable>
          <variable formalParameter="PT">
            <connectionPointIn><connection refLocalId="30"/></connectionPointIn>
          </variable>
        </inputVariables>
        <inOutVariables/>
        <outputVariables>
          <variable formalParameter="Q"><connectionPointOut/></variable>
          <variable formalParameter="ET"><connectionPointOut/></variable>
          <variable formalParameter="ENO"><connectionPointOut/></variable>
        </outputVariables>
        <addData><data name="{NS_CALL}"><CallType>functionblock</CallType></data></addData>
      </block>
      <coil localId="33" negated="false" storage="none">
        <connectionPointIn><connection refLocalId="32" formalParameter="Q"/></connectionPointIn>
        <variable>Lamp</variable>
      </coil>
      <rightPowerRail localId="999"><connectionPointIn/></rightPowerRail>
    </LD>"""


@pytest.mark.parametrize("ns", [NS20, NS21])
def test_ld_contacts_coils_timer_and_network_title(ns: str) -> None:
    summary = parse_plcopen_xml(_project(ns, _ld_body()), "ld.xml")
    pou = summary.pous[0]
    assert pou.language == "LD"
    nwl = pou.nwl
    assert nwl is not None and nwl["network_count"] == 2
    assert nwl["networks"] == ["Main Rung", "Timer"]
    details = nwl["network_details"]
    assert [d["index"] for d in details] == [1, 2]
    assert details[0]["title"] == "Main Rung"
    assert details[0]["comment"] == "Rung start comment"

    net = details[0]
    assert net["contacts"] == [
        {"operand": "A", "negated": False, "edge": ""},
        {"operand": "B", "negated": True, "edge": "P"},
        {"operand": "P", "negated": False, "edge": ""},
        {"operand": "Q", "negated": False, "edge": ""},
    ]
    assert net["coils"] == [
        {"operand": "Run", "negated": False, "op": "S"},
        {"operand": "Stop", "negated": False, "op": "R"},
        {"operand": "Pulse", "negated": False, "op": "P"},
    ]
    roots = net["fbd_tree"]
    assert roots[0]["kind"] == "assign" and roots[0]["target"] == "Run" and roots[0]["op"] == "S"
    run_in = roots[0]["input"]
    assert run_in["kind"] == "gate" and run_in["op"] == "&"
    assert run_in["inputs"][0] == {"kind": "operand", "name": "A", "negated": False, "edge": ""}
    assert run_in["inputs"][1] == {"kind": "operand", "name": "B", "negated": True, "edge": "P"}
    stop_in = roots[1]["input"]
    assert stop_in["kind"] == "gate" and stop_in["op"] == ">=1"
    assert [x["name"] for x in stop_in["inputs"]] == ["P", "Q"]
    assert roots[2]["kind"] == "assign" and roots[2]["edge"] == "P"

    timer = details[1]
    assert timer["title"] == "Timer"
    assert len(timer["fb_calls"]) == 1 and timer["operations"] == []
    box = timer["fb_calls"][0]
    assert box["box_type"] == "TON" and box["instance"] == "timer"
    assert box["call_type"] == "functionblock"
    assert box["inputs"] == {"EN": "Enable", "IN": "Enable", "PT": "T#2s"}
    assert box["outputs"] == {"Q": "Lamp"}
    root = timer["fbd_tree"][0]
    assert root["kind"] == "assign" and root["target"] == "Lamp"
    tree_box = root["input"]
    assert tree_box["kind"] == "box" and tree_box["name"] == "TON" and tree_box["instance"] == "timer"
    assert tree_box["en"] is True and tree_box["eno"] is True
    assert [p["pin"] for p in tree_box["inputs"]] == ["EN", "IN", "PT"]
    assert tree_box["outputs"] == [{"pin": "Q", "target": "Lamp", "negated": False}]


def test_fallback_connected_components_without_networktitle() -> None:
    body = """<LD>
      <leftPowerRail localId="0"><connectionPointOut/></leftPowerRail>
      <contact localId="1" negated="false" edge="none">
        <connectionPointIn><connection refLocalId="0"/></connectionPointIn>
        <variable>A</variable>
      </contact>
      <coil localId="2" negated="false" storage="none">
        <connectionPointIn><connection refLocalId="1"/></connectionPointIn>
        <variable>Y</variable>
      </coil>
      <inVariable localId="3"><expression>inVal</expression></inVariable>
      <outVariable localId="4">
        <connectionPointIn><connection refLocalId="3"/></connectionPointIn>
        <expression>outVal</expression>
      </outVariable>
    </LD>"""
    pou = parse_plcopen_xml(_project(NS21, body), "fallback.xml").pous[0]
    assert pou.language == "LD"
    assert pou.nwl is not None and pou.nwl["network_count"] == 2
    nets = pou.nwl["network_details"]
    assert [n["title"] for n in nets] == ["", ""]
    assert nets[0]["contacts"][0]["operand"] == "A"
    assert nets[0]["coils"][0]["operand"] == "Y"
    assert nets[0]["fbd_tree"][0]["target"] == "Y"
    second = nets[1]["fbd_tree"][0]
    assert second["kind"] == "assign" and second["target"] == "outVal"
    assert second["input"] == {"kind": "operand", "name": "inVal", "negated": False, "edge": ""}


def _fbd_body(stcode_wrapped_xhtml: bool = True) -> str:
    snippet = (
        "<xhtml>result := run;</xhtml>"
        if stcode_wrapped_xhtml
        else "<STCode>result := run;</STCode>"
    )
    return f"""<FBD>
      <leftPowerRail localId="0"><connectionPointOut/></leftPowerRail>
      {_network_title(1, "Calc")}
      <inVariable localId="10"><expression>in1</expression></inVariable>
      <inVariable localId="11"><expression>in2</expression></inVariable>
      <block localId="12" typeName="MyFunc" instanceName="fb1">
        <inputVariables>
          <variable formalParameter="In1">
            <connectionPointIn><connection refLocalId="10"/></connectionPointIn>
          </variable>
          <variable formalParameter="In2">
            <connectionPointIn><connection refLocalId="11"/></connectionPointIn>
          </variable>
        </inputVariables>
        <inOutVariables/>
        <outputVariables>
          <variable formalParameter="Out1"><connectionPointOut/></variable>
          <variable formalParameter="Out2"><connectionPointOut/></variable>
        </outputVariables>
        <addData><data name="{NS_CALL}"><CallType>functionblock</CallType></data></addData>
      </block>
      <outVariable localId="13">
        <connectionPointIn><connection refLocalId="12" formalParameter="Out2"/></connectionPointIn>
        <expression>outRes</expression>
      </outVariable>
      {_network_title(2, "Exec")}
      <inVariable localId="20"><expression>run</expression></inVariable>
      <block localId="21" typeName="EXECUTE">
        <inputVariables>
          <variable formalParameter="EN">
            <connectionPointIn><connection refLocalId="20"/></connectionPointIn>
          </variable>
        </inputVariables>
        <inOutVariables/>
        <outputVariables><variable formalParameter="ENO"><connectionPointOut/></variable></outputVariables>
        <addData>
          <data name="{NS_CALL}"><CallType>execute</CallType></data>
          <data name="{NS_STCODE}">{snippet}</data>
        </addData>
      </block>
    </FBD>"""


@pytest.mark.parametrize("xhtml", [True, False])
def test_fbd_block_outputs_and_execute_stcode_xref(xhtml: bool) -> None:
    iface = """<interface><localVars>
      <variable name="result"><type><INT/></type></variable>
    </localVars></interface>"""
    summary = parse_plcopen_xml(_project(NS20, _fbd_body(xhtml), interface=iface), "fbd.xml")
    pou = summary.pous[0]
    assert pou.language == "FBD"
    assert pou.nwl is not None and pou.nwl["network_count"] == 2
    calc, execute = pou.nwl["network_details"]
    assert calc["title"] == "Calc"
    assert len(calc["fb_calls"]) == 1 and calc["operations"] == []
    box = calc["fb_calls"][0]
    assert box["box_type"] == "MyFunc" and box["instance"] == "fb1"
    assert box["inputs"] == {"In1": "in1", "In2": "in2"}
    assert box["outputs"] == {"Out2": "outRes"}
    root = calc["fbd_tree"][0]
    assert root["kind"] == "assign" and root["target"] == "outRes"
    tree_box = root["input"]
    assert tree_box["kind"] == "box" and tree_box["name"] == "MyFunc"
    assert tree_box["outputs"] == [{"pin": "Out2", "target": "outRes", "negated": False}]

    assert len(execute["operations"]) == 1
    exec_box = execute["operations"][0]
    assert exec_box["box_type"] == "EXECUTE"
    assert "result := run" in exec_box["st_snippet"]
    exec_tree = execute["fbd_tree"][0]
    assert exec_tree["kind"] == "box" and exec_tree["name"] == "EXECUTE"
    assert "result := run" in exec_tree["st_snippet"]

    xref = build_xref([summary])
    result_refs = xref["symbols"]["result"]["refs"]
    assert any(r["location"] == "TestPou" and r["kind"] == "write" for r in result_refs)
    run_refs = xref["symbols"]["run"]["refs"]
    assert any(r["location"] == "TestPou" and r["kind"] == "read" for r in run_refs)


def test_child_pou_bodies_get_nwl() -> None:
    ld = """<LD><contact localId="1" negated="false" edge="none"><variable>A</variable></contact>
      <coil localId="2" negated="false" storage="none">
        <connectionPointIn><connection refLocalId="1"/></connectionPointIn><variable>Y</variable>
      </coil></LD>"""
    fbd = """<FBD><inVariable localId="1"><expression>a</expression></inVariable>
      <outVariable localId="2">
        <connectionPointIn><connection refLocalId="1"/></connectionPointIn><expression>y</expression>
      </outVariable></FBD>"""
    xml = f"""<?xml version="1.0" encoding="utf-8"?>
<project xmlns="{NS21}"><types><pous>
  <pou name="P" pouType="functionBlock">
    <actions><action name="Act"><body>{ld}</body></action></actions>
    <addData>
      <data name="{NS_METHOD}"><Method name="M"><body>{fbd}</body></Method></data>
      <data name="{NS_PROPERTY}"><Property name="Pr">
        <GetAccessor><body>{ld}</body></GetAccessor>
        <SetAccessor><body>{fbd}</body></SetAccessor>
      </Property></data>
    </addData>
  </pou>
</pous></types></project>""".encode("ascii")
    summary = parse_plcopen_xml(xml, "members.xml")
    by_name = {p.name: p for p in summary.pous}
    for name, lang in (("P.Act", "LD"), ("P.M", "FBD"), ("P.Pr.Get", "LD"), ("P.Pr.Set", "FBD")):
        pou = by_name[name]
        assert pou.language == lang
        assert pou.nwl is not None and pou.nwl["network_count"] >= 1
        assert pou.nwl["network_details"][0]["fbd_tree"]


def test_ld_pin_only_contacts_unconnected_output_pins_and_label() -> None:
    body = f"""<LD>
      <leftPowerRail localId="0"><position x="0" y="0"/><connectionPointOut formalParameter="none"/></leftPowerRail>
      <label localId="1" label="LBL_DRIVE_ENABLE"><position x="0" y="0"/></label>
      {_network_title(2, "Drive Enable")}
      <inVariable localId="4"><expression>AxisA</expression></inVariable>
      <contact localId="5" negated="false" edge="none">
        <connectionPointIn><connection refLocalId="0"/></connectionPointIn>
        <variable>DriveCmd.Enable</variable>
      </contact>
      <contact localId="6" negated="false" edge="none">
        <connectionPointIn><connection refLocalId="0"/></connectionPointIn>
        <variable>DriveCmd.RegulatorOn</variable>
      </contact>
      <block localId="3" typeName="MC_Power" instanceName="AxisA_P">
        <inputVariables>
          <variable formalParameter="Enable">
            <connectionPointIn><connection refLocalId="5"/></connectionPointIn>
          </variable>
          <variable formalParameter="bRegulatorOn">
            <connectionPointIn><connection refLocalId="6"/></connectionPointIn>
          </variable>
        </inputVariables>
        <inOutVariables>
          <variable formalParameter="Axis">
            <connectionPointIn><connection refLocalId="4"/></connectionPointIn>
            <connectionPointOut/>
          </variable>
        </inOutVariables>
        <outputVariables>
          <variable formalParameter="Status"><connectionPointOut/></variable>
          <variable formalParameter="Busy"><connectionPointOut/></variable>
          <variable formalParameter="Error"><connectionPointOut/></variable>
          <variable formalParameter="ErrorID"><connectionPointOut/></variable>
          <variable formalParameter="ENO"><connectionPointOut/></variable>
        </outputVariables>
        <addData><data name="{NS_CALL}"><CallType>functionblock</CallType></data></addData>
      </block>
      <rightPowerRail localId="99"><connectionPointIn/></rightPowerRail>
    </LD>"""
    pou = parse_plcopen_xml(_project(NS20, body), "drive_enable.xml").pous[0]
    assert pou.language == "LD" and pou.nwl is not None
    net = pou.nwl["network_details"][0]
    assert net["label"] == "LBL_DRIVE_ENABLE"
    assert net["contacts"] == []
    assert len(net["fb_calls"]) == 1
    box = net["fb_calls"][0]
    assert box["inputs"] == {
        "Enable": "DriveCmd.Enable",
        "bRegulatorOn": "DriveCmd.RegulatorOn",
        "Axis": "AxisA",
    }
    assert box["outputs"] == {}
    assert box["output_pins"] == ["Status", "Busy", "Error", "ErrorID"]

    svg = render_nwl_svg(pou)
    root = ET.fromstring(svg)
    texts = [el.text for el in root.iter() if el.tag.endswith("text") and el.text]
    for expected in ("LBL_DRIVE_ENABLE:", "Status", "Busy", "Error", "ErrorID"):
        assert expected in texts
    # Direct pin-only contacts must not be duplicated as rung contacts before the FB box.
    assert texts.count("DriveCmd.Enable") == 1
    assert texts.count("DriveCmd.RegulatorOn") == 1


def _corpus_pous() -> list[object]:
    root = pathlib.Path("Samples")
    marker = re.compile(rb"<(?:[A-Za-z0-9_]+:)?(?:LD|FBD)\b")
    pous = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        docs: list[tuple[str, bytes]] = []
        if path.suffix.lower() == ".xml":
            data = path.read_bytes()
            if marker.search(data):
                docs.append((str(path), data))
        elif zipfile.is_zipfile(path):
            try:
                with zipfile.ZipFile(path) as zf:
                    for name in zf.namelist():
                        if name.lower().endswith(".xml"):
                            data = zf.read(name)
                            if marker.search(data):
                                docs.append((f"{path}::{name}", data))
            except zipfile.BadZipFile:
                continue
        for source, data in docs:
            summary = parse_plcopen_xml(data, source)
            pous.extend(p for p in summary.pous if p.language in ("LD", "FBD") and p.nwl is not None)
    return pous


@pytest.mark.skipif(not pathlib.Path("Samples").is_dir(), reason="Samples corpus absent")
def test_real_corpus_renders_strict_xml_svgs() -> None:
    pous = _corpus_pous()
    assert sum(1 for p in pous if p.language == "LD") == 25
    assert sum(1 for p in pous if p.language == "FBD") == 2
    for pou in pous:
        details = pou.nwl["network_details"]
        assert details, pou.name
        for net in details:
            assert net["fbd_tree"], f"{pou.name} network {net['index']}"
        for svg in (render_fbd_svg(pou), render_nwl_svg(pou), render_fbd_flow_svg(pou)):
            root = ET.fromstring(svg)
            assert root.tag.endswith("svg")
        assert isinstance(nwl_to_st(pou), str)
