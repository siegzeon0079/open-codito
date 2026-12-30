"""XML format tests: PLCopen TC6, native V3 export, symbol configuration."""

from __future__ import annotations

from open_co3.xml.native_export import parse_codesys_v3_export
from open_co3.xml.plcopen import parse_plcopen_xml
from open_co3.xml.symbol_config import parse_symbol_config_xml

PLCOPEN_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://www.plcopen.org/xml/tc6_0201">
  <fileHeader companyName="ACME" productName="PLC" productVersion="3.5.14.0" />
  <types>
    <pous>
      <pou name="PLC_PRG" pouType="program">
        <interface>
          <localVars>
            <variable name="counter">
              <type><INT/></type>
              <initialValue><simpleValue value="0"/></initialValue>
              <documentation><xhtml>Counts cycles</xhtml></documentation>
            </variable>
          </localVars>
        </interface>
        <body>
          <ST><xhtml>counter := counter + 1;</xhtml></ST>
        </body>
      </pou>
    </pous>
  </types>
  <instances>
    <configurations>
      <configuration name="PLC_Config">
        <resource name="Res0">
          <task name="MainTask" interval="T#20ms" priority="1">
            <pouInstance name="PLC_PRG" typeId="PRG"/>
          </task>
          <globalVars name="StandardVars">
            <variable name="gEnable"><type><derived name="BOOL"/></type></variable>
          </globalVars>
        </resource>
      </configuration>
    </configurations>
  </instances>
</project>
"""

NATIVE_EXPORT_XML = b"""<?xml version="1.0" encoding="utf-8"?>
<ExportFile>
  <List Name="EntryList">
    <Single>
      <Single Name="MetaObject">
        <Single Name="Guid">aaaaaaaa-0000-0000-0000-000000000001</Single>
        <Single Name="ParentGuid"></Single>
        <Single Name="Name">Main</Single>
        <Single Name="TypeGuid">6f9dac99-8de1-4efc-8465-68ac443b7d08</Single>
        <Array Name="EmbeddedTypeGuids">
          <Single>3b83b776-fb25-43b8-99f2-3c507c9143fc</Single>
        </Array>
      </Single>
      <Single Name="Object">
        <Single Name="Interface">
          <Single Name="Text">PROGRAM Main</Single>
          <Single Name="Text">VAR</Single>
          <Single Name="Text"> x : INT;</Single>
          <Single Name="Text">END_VAR</Single>
        </Single>
        <Single Name="Implementation">
          <Single Name="Text">x := 1;</Single>
        </Single>
      </Single>
    </Single>
  </List>
</ExportFile>
"""

SYMBOL_CONFIG_XML = b"""<?xml version="1.0" encoding="utf-8"?>
<Symbolconfiguration xmlns="urn:CODESYS symbol configuration">
  <Header>
    <SymbolConfigObject profile="CODESYS V3.5 SP14" compiler="4.2.0.0"/>
  </Header>
  <TypeList>
    <Type name="STD_DINT" iecname="DINT"/>
  </TypeList>
  <NodeList>
    <Node name="PLC">
      <Node name="gCounter" type="STD_DINT"/>
    </Node>
  </NodeList>
</Symbolconfiguration>
"""


class TestPlcopenXml:
    def test_st_program(self) -> None:
        summary = parse_plcopen_xml(PLCOPEN_XML, "plc_prg.xml")
        assert summary.format_kind == "plcopen_xml"
        assert summary.ide_version == "3.5.14.0"
        pou = summary.pous[0]
        assert pou.name == "PLC_PRG"
        assert pou.pou_type == "program"
        assert pou.language == "ST"
        assert pou.st_code == "counter := counter + 1;"
        var = pou.variables[0]
        assert var.name == "counter"
        assert var.data_type == "INT"
        assert var.initial == "0"
        assert var.comment == "Counts cycles"

    def test_tasks_and_gvls(self) -> None:
        summary = parse_plcopen_xml(PLCOPEN_XML, "plc_prg.xml")
        assert summary.tasks[0].name == "MainTask"
        assert summary.tasks[0].calls == ["PLC_PRG"]
        assert summary.gvls["StandardVars"][0].name == "gEnable"
        assert summary.gvls["StandardVars"][0].data_type == "BOOL"
        assert "PLC_Config" in summary.meta.get("devices", [])


class TestNativeExport:
    def test_st_pou(self) -> None:
        summary = parse_codesys_v3_export(NATIVE_EXPORT_XML, "Main.export")
        assert summary.format_kind == "codesys_v3_export"
        assert len(summary.pous) == 1
        pou = summary.pous[0]
        assert pou.name == "Main"
        assert pou.pou_type == "program"
        assert pou.language == "ST"
        assert pou.st_code == "x := 1;"
        assert pou.variables[0].name == "x"
        assert pou.variables[0].data_type == "INT"
        assert pou.raw_decl.startswith("PROGRAM Main")


class TestSymbolConfig:
    def test_nodes_to_gvl(self) -> None:
        summary = parse_symbol_config_xml(SYMBOL_CONFIG_XML, "symbols.xml")
        assert summary.format_kind == "symbol_config_xml"
        assert summary.ide_version == "CODESYS V3.5 SP14 (4.2.0.0)"
        decls = summary.gvls["PLC"]
        assert decls[0].name == "gCounter"
        assert decls[0].data_type == "DINT"  # mapped via iecname
        assert decls[0].scope == "VAR_GLOBAL"
