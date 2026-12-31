"""CD3.27b: PLCopen/FBS child POUs and THIS^./SUPER^. xref resolution."""

from __future__ import annotations

import pathlib

import pytest

from open_co3.fbs import parse_fbs_folder
from open_co3.ir.models import PouInfo, ProjectSummary, VarDecl
from open_co3.xml.plcopen import parse_plcopen_xml
from open_co3.xref import build_xref

NS_METHOD = "http://www.3s-software.com/plcopenxml/method"
NS_PROPERTY = "http://www.3s-software.com/plcopenxml/property"
NS_INTERFACE = "http://www.3s-software.com/plcopenxml/interface"
NS_APPLICATION = "http://www.3s-software.com/plcopenxml/application"


def _plcopen_xml(ns: str) -> bytes:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<project xmlns="{ns}">
  <types><pous>
    <pou name="FB_Test" pouType="functionBlock">
      <interface><localVars>
        <variable name="_x"><type><BOOL/></type></variable>
      </localVars></interface>
      <body><ST><xhtml>_x := FALSE;</xhtml></ST></body>
      <actions>
        <action name="RunAct"><body><ST><xhtml>_x := TRUE;</xhtml></ST></body></action>
        <action name="LdAct"><body><LD localId="0"><leftPowerRail localId="1"/></LD></body></action>
      </actions>
      <addData>
        <data name="{NS_METHOD}"><Method name="Calc">
          <interface>
            <returnType><BOOL/></returnType>
            <inputVars><variable name="v"><type><REAL/></type></variable></inputVars>
          </interface>
          <InterfaceAsPlainText><xhtml>METHOD Calc : BOOL
VAR_INPUT
 v : REAL;
END_VAR</xhtml></InterfaceAsPlainText>
          <body><ST><xhtml>Calc := v &gt; 0.0;</xhtml></ST></body>
        </Method></data>
        <data name="{NS_PROPERTY}"><Property name="Status">
          <interface><returnType><INT/></returnType></interface>
          <InterfaceAsPlainText><xhtml>PROPERTY Status : INT</xhtml></InterfaceAsPlainText>
          <GetAccessor>
            <interface/>
            <body><ST><xhtml>Status := 1;</xhtml></ST></body>
            <InterfaceAsPlainText><xhtml>VAR
END_VAR</xhtml></InterfaceAsPlainText>
          </GetAccessor>
          <SetAccessor>
            <interface/>
            <body><ST><xhtml>_x := Status;</xhtml></ST></body>
            <InterfaceAsPlainText><xhtml>VAR
END_VAR</xhtml></InterfaceAsPlainText>
          </SetAccessor>
        </Property></data>
      </addData>
    </pou>
  </pous></types>
  <addData>
    <data name="{NS_APPLICATION}"><Application><resource name="Res">
      <addData>
        <data name="{NS_INTERFACE}"><Interface name="ITest">
          <Methods><Method name="Check">
            <InterfaceAsPlainText><xhtml>METHOD Check : BOOL</xhtml></InterfaceAsPlainText>
          </Method></Methods>
          <Properties><Property name="Flag">
            <InterfaceAsPlainText><xhtml>PROPERTY Flag : BOOL</xhtml></InterfaceAsPlainText>
            <GetAccessor><InterfaceAsPlainText><xhtml /></InterfaceAsPlainText></GetAccessor>
          </Property></Properties>
          <InterfaceAsPlainText><xhtml>INTERFACE ITest</xhtml></InterfaceAsPlainText>
        </Interface></data>
      </addData>
    </resource></Application></data>
  </addData>
</project>
""".encode("ascii")


@pytest.mark.parametrize("ns", [
    "http://www.plcopen.org/xml/tc6_0200",
    "http://www.plcopen.org/xml/tc6_0201",
])
def test_plcopen_child_pous(ns: str) -> None:
    summary = parse_plcopen_xml(_plcopen_xml(ns), "oop.xml")
    names = [p.name for p in summary.pous]
    assert names[:6] == [
        "FB_Test",
        "FB_Test.RunAct",
        "FB_Test.LdAct",
        "FB_Test.Calc",
        "FB_Test.Status",
        "FB_Test.Status.Get",
    ]
    assert "FB_Test.Status.Set" in names
    assert names[names.index("ITest") + 1] == "ITest.Check"
    by_name = {p.name: p for p in summary.pous}
    action = by_name["FB_Test.RunAct"]
    assert (action.pou_type, action.parent_pou, action.member_kind) == (
        "action", "FB_Test", "Action"
    )
    assert action.language == "ST" and action.st_code == "_x := TRUE;"
    assert by_name["FB_Test.LdAct"].language == "LD"
    method = by_name["FB_Test.Calc"]
    assert (method.pou_type, method.parent_pou, method.member_kind) == (
        "method", "FB_Test", "Method"
    )
    assert method.language == "ST" and method.st_code == "Calc := v > 0.0;"
    assert "METHOD Calc : BOOL" in method.raw_decl
    assert method.variables[0].name == "v"
    prop = by_name["FB_Test.Status"]
    assert (prop.pou_type, prop.member_kind, prop.language) == (
        "property", "Property", "ST"
    )
    assert prop.raw_decl == "PROPERTY Status : INT"
    get = by_name["FB_Test.Status.Get"]
    assert (get.pou_type, get.member_kind, get.parent_pou) == (
        "property_get", "PropertyGet", "FB_Test"
    )
    assert get.st_code == "Status := 1;"
    set_ = by_name["FB_Test.Status.Set"]
    assert (set_.pou_type, set_.member_kind, set_.st_code) == (
        "property_set", "PropertySet", "_x := Status;"
    )
    iface = by_name["ITest"]
    assert (iface.pou_type, iface.parent_pou, iface.member_kind) == (
        "interface", "", "Interface"
    )
    assert iface.raw_decl == "INTERFACE ITest"
    check = by_name["ITest.Check"]
    assert (check.pou_type, check.parent_pou, check.member_kind) == (
        "method", "ITest", "InterfaceMethod"
    )
    assert check.raw_decl == "METHOD Check : BOOL"
    flag = by_name["ITest.Flag"]
    assert flag.member_kind == "InterfaceProperty" and flag.parent_pou == "ITest"
    flag_get = by_name["ITest.Flag.Get"]
    assert flag_get.member_kind == "PropertyGet" and flag_get.parent_pou == "ITest"
    members = summary.meta["oop_members"]
    assert {"name": "Calc", "kind": "method", "parent": "FB_Test"} in members
    assert {"name": "Status", "kind": "property", "parent": "FB_Test"} in members
    assert {"name": "Get", "kind": "prop_accessor", "parent": "Status"} in members
    assert {"name": "ITest", "kind": "interface", "parent": ""} in members
    assert {"name": "Check", "kind": "itf_method", "parent": "ITest"} in members


def _write_fbs(root: pathlib.Path) -> pathlib.Path:
    fbs = root / "Demo.fbsproj"
    (fbs / "Timer.fb.st^" / "Motor.prop.st^").mkdir(parents=True)
    (fbs / "Timer.fb.st").write_text(
        "FUNCTION_BLOCK Timer\nVAR\n _x : BOOL;\nEND_VAR\n_x := FALSE;", encoding="ascii"
    )
    (fbs / "Timer.fb.st^" / "Start.meth.st").write_text(
        "METHOD Start : BOOL\nVAR_INPUT\n en : BOOL;\nEND_VAR\n"
        "THIS^._x := en;\nStart := TRUE;", encoding="ascii"
    )
    (fbs / "Timer.fb.st^" / "Run.act.st").write_text("_x := TRUE;", encoding="ascii")
    (fbs / "Timer.fb.st^" / "Trans1.trans.st").write_text("_x", encoding="ascii")
    (fbs / "Timer.fb.st^" / "Motor.prop.st").write_text(
        "PROPERTY Motor : BOOL", encoding="ascii"
    )
    (fbs / "Timer.fb.st^" / "Motor.prop.st^" / "Get.st").write_text(
        "VAR\nEND_VAR\nMotor := THIS^._x;", encoding="ascii"
    )
    (fbs / "Timer.fb.st^" / "Motor.prop.st^" / "Set.st").write_text(
        "VAR\nEND_VAR\nTHIS^._x := Motor;", encoding="ascii"
    )
    (fbs / "ITest.itf.st").write_text("INTERFACE ITest", encoding="ascii")
    return fbs


def test_fbs_child_members(tmp_path: pathlib.Path) -> None:
    summary = parse_fbs_folder(_write_fbs(tmp_path), "Demo.fbsproj")
    names = [p.name for p in summary.pous]
    assert names[0] == "ITest"
    assert names[names.index("Timer") + 1] == "Timer.Motor"
    by_name = {p.name: p for p in summary.pous}
    timer = by_name["Timer"]
    assert timer.member_kind == "" and timer.st_code == "_x := FALSE;"
    method = by_name["Timer.Start"]
    assert (method.pou_type, method.parent_pou, method.member_kind) == (
        "method", "Timer", "Method"
    )
    assert method.st_code == "THIS^._x := en;\nStart := TRUE;"
    assert method.variables[0].name == "en"
    action = by_name["Timer.Run"]
    assert (action.pou_type, action.member_kind, action.st_code) == (
        "action", "Action", "_x := TRUE;"
    )
    prop = by_name["Timer.Motor"]
    assert (prop.pou_type, prop.member_kind, prop.raw_decl) == (
        "property", "Property", "PROPERTY Motor : BOOL"
    )
    get = by_name["Timer.Motor.Get"]
    assert (get.pou_type, get.member_kind, get.parent_pou) == (
        "property_get", "PropertyGet", "Timer"
    )
    assert get.st_code == "Motor := THIS^._x;"
    set_ = by_name["Timer.Motor.Set"]
    assert (set_.pou_type, set_.member_kind, set_.st_code) == (
        "property_set", "PropertySet", "THIS^._x := Motor;"
    )
    trans = by_name["Timer.Trans1"]
    assert (trans.pou_type, trans.member_kind, trans.st_code) == (
        "transition", "Transition", "_x"
    )
    iface = by_name["ITest"]
    assert (iface.pou_type, iface.member_kind, iface.parent_pou) == (
        "interface", "Interface", ""
    )
    members = summary.meta["oop_members"]
    assert {"name": "Start", "kind": "method", "parent": "Timer"} in members
    assert {"name": "Run", "kind": "action", "parent": "Timer"} in members
    assert {"name": "Motor", "kind": "property", "parent": "Timer"} in members
    assert {"name": "Get", "kind": "prop_accessor", "parent": "Motor"} in members
    assert {"name": "Set", "kind": "prop_accessor", "parent": "Motor"} in members
    assert {"name": "ITest", "kind": "interface", "parent": ""} in members


def test_xref_this_super_and_child_pous() -> None:
    summary = ProjectSummary(
        source="oop.xref",
        format_kind="v3_zip_project",
        pous=[
            PouInfo(
                name="FB_Engine",
                pou_type="function_block",
                language="ST",
                variables=[
                    VarDecl("_xStarted", "BOOL", "VAR"),
                    VarDecl("_rValue", "REAL", "VAR"),
                    VarDecl("_untouched", "BOOL", "VAR"),
                ],
                st_code="_untouched := FALSE;",
            ),
            PouInfo(
                name="FB_Engine.Stop",
                pou_type="method",
                language="ST",
                parent_pou="FB_Engine",
                member_kind="Method",
                st_code="THIS^._xStarted := FALSE;\nSUPER^.BaseCall();\n"
                        "THIS^._rValue := SUPER^.ReadValue();",
            ),
            PouInfo(
                name="FB_Engine.Value.Get",
                pou_type="property_get",
                language="ST",
                parent_pou="FB_Engine",
                member_kind="PropertyGet",
                st_code="THIS^._rValue := 2.0;",
            ),
            PouInfo(
                name="FB_Engine.Run",
                pou_type="action",
                language="LD",
                parent_pou="FB_Engine",
                member_kind="Action",
                nwl={
                    "network_details": [
                        {
                            "contacts": [{"operand": "gStart"}],
                            "coils": [{"operand": "gDone"}],
                            "fb_calls": [],
                            "operations": [],
                        }
                    ]
                },
            ),
            PouInfo(
                name="FB_Engine.CfcAct",
                pou_type="action",
                language="CFC",
                parent_pou="FB_Engine",
                member_kind="Action",
                cfc={
                    "inVariables": [{"expression": "gStart"}],
                    "outVariables": [{"expression": "gDone"}],
                    "blocks": [{"instanceName": "fbTimer"}],
                },
            ),
        ],
        gvls={
            "GVL": [
                VarDecl("gStart", "BOOL", "VAR_GLOBAL"),
                VarDecl("gDone", "BOOL", "VAR_GLOBAL"),
            ]
        },
    )
    symbols = build_xref([summary])["symbols"]
    assert {"kind": "write", "location": "FB_Engine.Stop", "count": 1} in \
        symbols["_xStarted"]["refs"]
    assert symbols["_xStarted"]["unused"] is False
    assert any(
        r["kind"] == "call" and r["location"] == "FB_Engine.Stop"
        for r in symbols["BaseCall"]["refs"]
    )
    assert any(r["kind"] == "call" for r in symbols["ReadValue"]["refs"])
    assert symbols["_untouched"]["unused"] is False
    assert any(
        r["kind"] == "write" and r["location"] == "FB_Engine.Value.Get"
        for r in symbols["_rValue"]["refs"]
    )
    assert any(
        r["kind"] == "read" and r["location"] == "FB_Engine.Run"
        for r in symbols["gStart"]["refs"]
    )
    assert any(
        r["kind"] == "write" and r["location"] == "FB_Engine.Run"
        for r in symbols["gDone"]["refs"]
    )
    assert any(
        r["location"] == "FB_Engine.CfcAct" for r in symbols["gStart"]["refs"]
    )
    assert any(r["kind"] == "call" for r in symbols["fbTimer"]["refs"])
    assert "THIS" not in symbols and "SUPER" not in symbols
