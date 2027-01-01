"""v0.5.1 Part B: wire alignment, PLCopen top-level data, ST/decl parser, FBD dict."""

from __future__ import annotations

import struct
import xml.etree.ElementTree as ET

import pytest

from open_co3.iec_decl import parse_iec_var_decls
from open_co3.render import render_cfc_svg, render_fbd_flow_svg, render_fbd_svg, render_st_cfg_svg
from open_co3.st import build_st_cfg, parse_st, st_pou_to_flow_pou
from open_co3.st.to_fbd_tree import _fmt_expr
from open_co3.v3 import wire
from open_co3.xml.plcopen import parse_plcopen_xml

SVG = "{http://www.w3.org/2000/svg}"


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _wrap(payload: bytes) -> bytes:
    return wire.DESER_MAGIC + b"\x00" * 12 + struct.pack("<I", len(payload)) + payload


def _st_pou(name: str, code: str, **extra: object) -> dict:
    return {"name": name, "language": "ST", "st_code": code, **extra}


def test_wire_0x0c_two_byte_field_prevents_bogus_0xbe_0xac_desync() -> None:
    st = {1: "MessageRecord", 2: "Length", 3: "MessagesToSave", 4: "record-name"}
    schemas = {
        1: (
            "MessageRecord",
            [
                ("Type", 0x00, None),
                ("Length", 0x0C, None),
                ("VariableId", 0x08, None),
                ("SignatureId", 0x08, None),
                ("ScopeId", 0x08, None),
                ("PositionToSave", 0x0A, None),
                ("MessagesToSave", 0x81, None),
                ("Name", 0x0E, None),
            ],
        )
    }
    payload = (
        b"\x0f" + _varint(1)
        + b"\x00" + struct.pack("<H", 18)
        + struct.pack("<iii", -1, -1, -1)
        + struct.pack("<q", 43)
        + b"\x00\x00"          # empty MessagesToSave array (count=0, elem type=0)
        + _varint(4)
    )
    value = wire.deserialize(_wrap(payload), schemas, st)
    assert value["Length"] == 18
    assert value["MessagesToSave"] == []
    assert value["Name"] == "record-name"


def test_plcopen_project_gvls_and_types_deduplicate() -> None:
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://www.plcopen.org/xml/tc6_0201">
  <fileHeader companyName="ACME" productName="PLC" productVersion="3.5.16.0" />
  <types>
    <dataTypes>
      <dataType name="SensorDataStruct">
        <baseType><struct><variable name="temperature">
          <type><REAL/></type>
        </variable></struct></baseType>
        <addData><data name="http://www.3s-software.com/plcopenxml/interfaceasplaintext">
          <InterfaceAsPlainText>
            <xhtml xmlns="http://www.w3.org/1999/xhtml">TYPE SensorDataStruct :
STRUCT
  temperature : REAL;
END_STRUCT
END_TYPE</xhtml>
          </InterfaceAsPlainText>
        </data></addData>
      </dataType>
    </dataTypes>
    <pous/>
  </types>
  <instances><configurations><configuration name="Device">
    <resource name="App">
      <globalVars name="GlobalConstant">
        <variable name="fromResource"><type><INT/></type></variable>
      </globalVars>
      <globalVars name="ResourceOnly">
        <variable name="rFlag"><type><BOOL/></type></variable>
      </globalVars>
    </resource>
  </configuration></configurations></instances>
  <addData>
    <data name="http://www.3s-software.com/plcopenxml/globalvars">
      <globalVars name="GlobalConstant">
        <variable name="locationStringLength"><type><USINT/></type></variable>
      </globalVars>
    </data>
    <data name="http://www.3s-software.com/plcopenxml/globalvars">
      <globalVars name="GlobalIP">
        <variable name="uiPort"><type><UINT/></type></variable>
      </globalVars>
    </data>
  </addData>
</project>"""
    summary = parse_plcopen_xml(xml, "project.xml")
    assert list(summary.gvls).count("GlobalConstant") == 1
    assert {"GlobalConstant", "GlobalIP", "ResourceOnly"} <= set(summary.gvls)
    assert summary.gvls["GlobalIP"][0].name == "uiPort"
    assert summary.gvls["ResourceOnly"][0].name == "rFlag"
    assert [name for name, _ in summary.duts] == ["SensorDataStruct"]
    assert "temperature : REAL;" in summary.duts[0][1]


def test_st_pragmas_repeat_ref_return_postfix_and_leading_dot() -> None:
    code = (
        "{attribute 'qualified_only'}\n"
        "{region Init}\n"
        "{IF defined(pou:CAA.TaskLock)}\n"
        "CAA.TaskLock(FALSE);\n"
        "{ELSE}\n"
        "x := 1;\n"
        "{END_IF}\n"
        "{implicit on}\n"
        "evHandler.mouseUp REF= lastUp;\n"
        "{implicit off}\n"
        "{warning disable C0357}\n"
        "{analysis -2}\n"
        "pxSwitch := ADR(.OutputA);\n"
        "tk := m_tmpQueue.GetFromStart(0)^;\n"
        "chain := a().b();\n"
        "REPEAT\n"
        "  stateOld := state;\n"
        "  state := state + 1;\n"
        "UNTIL state >= 5 END_REPEAT;\n"
        "RETURN;"
    )
    stmts = parse_st(code)
    assert all(s["kind"] != "raw" for s in stmts)
    assert [s["kind"] for s in stmts] == [
        "call", "assign", "assign", "assign", "assign", "assign", "repeat", "return",
    ]
    ref = stmts[2]
    assert ref["op"] == "REF=" and ref["target"] == "evHandler.mouseUp"
    assert ref["expr"] == {"kind": "var", "name": "lastUp"}
    assert _fmt_expr(stmts[3]["expr"]) == "ADR(.OutputA)"
    assert stmts[4]["expr"]["postfix"] == "^"
    assert stmts[4]["expr"]["name"] == "m_tmpQueue.GetFromStart"
    assert stmts[5]["expr"]["postfix"] == ".b()"
    assert _fmt_expr(stmts[5]["expr"]) == "a().b()"
    repeat = stmts[6]
    assert repeat["kind"] == "repeat"
    assert [s["kind"] for s in repeat["body"]] == ["assign", "assign"]
    assert repeat["until"]["op"] == ">="
    assert stmts[7] == {"kind": "return"}


def test_st_new_ast_nodes_render_strict_svg_and_flow() -> None:
    code = (
        "{IF defined(pou:X)}\n"
        "px := ADR(.OutputA);\n"
        "{END_IF}\n"
        "evHandler.mouseUp REF= lastUp;\n"
        "tk := m_tmpQueue.GetFromStart(0)^;\n"
        "REPEAT\n"
        "  x := x + 1;\n"
        "UNTIL x >= 3 END_REPEAT;\n"
        "IF tk = 0 THEN RETURN; END_IF;"
    )
    pou = _st_pou("Hardened", code, variables=[{"name": "tk", "data_type": "INT"}])
    cfg_svg = render_st_cfg_svg(pou)
    root = ET.fromstring(cfg_svg)
    assert root.tag == f"{SVG}svg"
    cfg = build_st_cfg(pou)
    assert any(n.get("loop_kind") == "REPEAT" for n in cfg["nodes"])

    flow = st_pou_to_flow_pou(pou)
    flow_svg = render_fbd_flow_svg(flow)
    assert ET.fromstring(flow_svg).tag == f"{SVG}svg"
    fbd_svg = render_fbd_svg(flow)
    assert ET.fromstring(fbd_svg).tag == f"{SVG}svg"


def test_iec_decl_address_qualifiers_var_stat_and_multiline_comments() -> None:
    decl = (
        "PROGRAM Main\n"
        "VAR\n"
        "  (* multi-line comment\n"
        "     bogus : INT;\n"
        "     another : BOOL;\n"
        "  *)\n"
        "  good : INT;\n"
        "  wZiffern AT %MW16 : ARRAY[0..3] OF WORD;\n"
        "END_VAR\n"
        "VAR CONSTANT\n"
        "  NUM_MODIFIERS : UDINT := 4;\n"
        "END_VAR\n"
        "VAR_IN_OUT CONSTANT\n"
        "  programName : STRING;\n"
        "END_VAR\n"
        "VAR RETAIN\n"
        "  retained : BOOL;\n"
        "END_VAR\n"
        "VAR PERSISTENT\n"
        "  persisted : INT;\n"
        "END_VAR\n"
        "VAR_STAT\n"
        "  hold : UDINT;\n"
        "END_VAR\n"
    )
    decls = parse_iec_var_decls(decl)
    by_name = {v.name: v for v in decls}
    assert set(by_name) == {
        "good", "wZiffern", "NUM_MODIFIERS", "programName",
        "retained", "persisted", "hold",
    }
    assert "bogus" not in by_name
    io = by_name["wZiffern"]
    assert io.data_type == "ARRAY[0..3] OF WORD"
    assert io.address == "AT %MW16"
    assert io.scope == "VAR"
    assert by_name["NUM_MODIFIERS"].scope == "VAR"
    assert by_name["NUM_MODIFIERS"].qualifiers == "CONSTANT"
    assert by_name["NUM_MODIFIERS"].initial == "4"
    assert by_name["programName"].qualifiers == "CONSTANT"
    assert by_name["retained"].qualifiers == "RETAIN"
    assert by_name["persisted"].qualifiers == "PERSISTENT"
    assert by_name["hold"].scope == "VAR_STAT"


def test_render_fbd_svg_accepts_st_pou_to_flow_pou_dict() -> None:
    pou = _st_pou(
        "DictFlow",
        "y := (a AND NOT b) OR c;\nIF start THEN ton1(IN := run, PT := T#2S, Q => done); END_IF;",
        variables=[{"name": "ton1", "data_type": "TON"}],
    )
    flow = st_pou_to_flow_pou(pou)
    assert isinstance(flow, dict) and "nwl" in flow
    svg = render_fbd_svg(flow)
    root = ET.fromstring(svg)
    assert root.tag == f"{SVG}svg"
    assert root.attrib["class"] == "logic-svg fbd-svg"
    assert "DictFlow" in svg


@pytest.mark.parametrize("kind", ["st_cfg", "flow", "fbd"])
def test_st_new_nodes_do_not_crash_renderers(kind: str) -> None:
    code = "REPEAT x := x + 1; UNTIL x > 2 END_REPEAT;\nfoo^.bar REF= baz;\ny := Get(0)^;"
    pou = _st_pou("Loops", code)
    if kind == "st_cfg":
        svg = render_st_cfg_svg(pou)
    elif kind == "flow":
        svg = render_fbd_flow_svg(pou)
    else:
        svg = render_fbd_svg(st_pou_to_flow_pou(pou))
    assert ET.fromstring(svg).tag == f"{SVG}svg"


def test_plcopen_cfc_inout_variable_pins_and_wires() -> None:
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://www.plcopen.org/xml/tc6_0201">
  <fileHeader companyName="ACME" productName="PLC" productVersion="3.5.16.0" />
  <types><pous>
    <pou name="AxisCtrl" pouType="program">
      <interface/>
      <body>
        <ST><xhtml xmlns="http://www.w3.org/1999/xhtml" /></ST>
        <addData>
          <data name="http://www.3s-software.com/plcopenxml/cfc">
            <CFC>
              <inVariable localId="1">
                <position x="0" y="0" />
                <connectionPointOut><expression /></connectionPointOut>
                <expression>TRUE</expression>
              </inVariable>
              <inVariable localId="2">
                <position x="0" y="2" />
                <connectionPointOut><expression /></connectionPointOut>
                <expression>FALSE</expression>
              </inVariable>
              <inOutVariable localId="3">
                <position x="0" y="4" />
                <connectionPointOut><expression /></connectionPointOut>
                <expression>AxisX</expression>
              </inOutVariable>
              <block localId="10" executionOrderId="1" typeName="MC_Power" instanceName="pw">
                <position x="12" y="0" />
                <inputVariables>
                  <variable formalParameter="Enable">
                    <connectionPointIn><connection refLocalId="1" /></connectionPointIn>
                  </variable>
                  <variable formalParameter="bRegulatorOn">
                    <connectionPointIn><connection refLocalId="2" /></connectionPointIn>
                  </variable>
                </inputVariables>
                <inOutVariables>
                  <variable formalParameter="Axis">
                    <connectionPointIn><connection refLocalId="3" /></connectionPointIn>
                  </variable>
                </inOutVariables>
                <outputVariables>
                  <variable formalParameter="Status" />
                </outputVariables>
              </block>
            </CFC>
          </data>
        </addData>
      </body>
    </pou>
  </pous></types>
  <instances><configurations><configuration name="Device">
    <resource name="App" />
  </configuration></configurations></instances>
</project>"""
    summary = parse_plcopen_xml(xml, "cfc_inout.xml")
    pou = summary.pous[0]
    assert pou.language == "CFC" and pou.cfc is not None
    block = pou.cfc["blocks"][0]
    assert block["inputs"] == ["Enable", "bRegulatorOn", "Axis"]
    assert block["outputs"] == ["Status"]
    assert [v["expression"] for v in pou.cfc["inVariables"]] == ["TRUE", "FALSE", "AxisX"]
    assert {
        "from_id": "3", "from_pin": "", "to_id": "10", "to_pin": "Axis",
    } in pou.cfc["wires"]
    svg = render_cfc_svg(pou)
    assert ET.fromstring(svg).tag == f"{SVG}svg"
    assert ">Axis<" in svg and ">AxisX<" in svg
