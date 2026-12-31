"""Native ``.export`` graphical body decoding tests (NWL / CFC / SFC), synthetic."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_co3.ir.graphs import iter_pou_nodes
from open_co3.xml.export_bodies import decode_graph_body, element_to_node
from open_co3.xml.native_export import parse_codesys_v3_export

NWL_IMPL_TYPE = "25e509de-33d4-4447-93f8-c9e4ea381c8b"
CFC_IMPL_TYPE = "32d3375e-c010-41e2-9e43-b2fbf4f2b374"
CFC_PAGE_IMPL_TYPE = "30124a67-851d-45eb-873a-0374fa1cfa68"
SFC_IMPL_TYPE = "74f81948-1328-492c-b6c1-a9ea72048b28"
POU_TYPE = "6f9dac99-8de1-4efc-8465-68ac443b7d08"


def _pou_entry(name: str, impl_type: str, body: str, decl_lines: list[str]) -> str:
    lines = "".join(
        f"""              <Single Type="{{a5de0b0b-1cb5-4913-ac21-9d70293ec00d}}" Method="IArchivable">
                <Single Name="Id" Type="long">{idx}</Single>
                <Null Name="Tag" />
                <Single Name="Text" Type="string">{text}</Single>
              </Single>
"""
        for idx, text in enumerate(decl_lines, start=2)
    )
    return f"""
    <Single Type="{{6198ad31-4b98-445c-927f-3258a0e82fe3}}" Method="IArchivable">
      <Single Name="MetaObject" Type="{{81297157-7ec9-45ce-845e-84cab2b88ade}}" Method="IArchivable">
        <Single Name="Name" Type="string">{name}</Single>
        <Single Name="TypeGuid" Type="System.Guid">{POU_TYPE}</Single>
        <Array Name="EmbeddedTypeGuids" Type="System.Guid">
          <Single Type="System.Guid">{impl_type}</Single>
        </Array>
      </Single>
      <Single Name="Object" Type="{{{POU_TYPE}}}" Method="IArchivable">
        <Single Name="Implementation" Type="{{{impl_type}}}" Method="IArchivable">{body}</Single>
        <Single Name="Interface" Type="{{a9ed5b7e-75c5-4651-af16-d2c27e98cb94}}" Method="IArchivable">
          <Single Name="TextDocument" Type="{{f3878285-8e4f-490b-bb1b-9acbb7eb04db}}" Method="IArchivable">
            <Array Name="TextLines" Type="{{a5de0b0b-1cb5-4913-ac21-9d70293ec00d}}">{lines}
            </Array>
          </Single>
        </Single>
      </Single>
    </Single>"""


NWL_BODY = """
          <Single Name="DefaultViewMode" Type="string">Ld</Single>
          <List Name="NetworkList" Type="System.Collections.ArrayList">
            <Single Type="{d9a99d73-b633-47db-b876-a752acb25871}" Method="IArchivable">
              <Single Name="Title" Type="string">Start pump</Single>
              <List Name="NetworkItems" Type="System.Collections.ArrayList">
                <Single Type="{9873c309-1f09-4ebf-9078-42d8057ef11b}" Method="IArchivable">
                  <Single Name="OutputItems" Type="{f40d3e09-c02c-4522-a88c-dac23558cfc4}" Method="IArchivable">
                    <List Name="OutputItems" Type="System.Collections.ArrayList">
                      <Single Type="{c9b2f165-48a2-4a45-8326-3952d8a3d708}" Method="IArchivable">
                        <Single Name="Operand" Type="string">xPump</Single>
                        <Single Name="Type" Type="string">BOOL</Single>
                        <Single Name="Flags" Type="{668066f2-6069-46b3-8962-8db8d13d7db2}" Method="IArchivable">
                          <Single Name="Flags" Type="int">0</Single>
                        </Single>
                        <Single Name="Boolean" Type="bool">False</Single>
                        <Single Name="Id" Type="long">25</Single>
                      </Single>
                    </List>
                  </Single>
                  <Single Name="RValue" Type="{9de7f100-1b87-424c-a62e-45b0cfc85ed2}" Method="IArchivable">
                    <Single Name="Operand" Type="{c9b2f165-48a2-4a45-8326-3952d8a3d708}" Method="IArchivable">
                      <Single Name="Operand" Type="string">xStart</Single>
                      <Single Name="Type" Type="string">BOOL</Single>
                      <Single Name="Boolean" Type="bool">True</Single>
                      <Single Name="Id" Type="long">24</Single>
                    </Single>
                    <Single Name="Id" Type="long">23</Single>
                  </Single>
                  <Single Name="Id" Type="long">26</Single>
                </Single>
              </List>
              <Single Name="Id" Type="long">7</Single>
            </Single>
          </List>"""

CFC_BODY = """
          <Single Name="CanvasWidth" Type="int">400</Single>
          <Single Name="Items" Type="{e5a377d3-6819-4b48-b29f-34ba5c5b1b34}" Method="IArchivable">
            <List Name="InnerList" Type="System.Collections.ArrayList">
              <Single Type="{d51129f5-df27-4886-99d1-c564d2e2c1f6}" Method="IArchivable">
                <Single Name="Text" Type="{ee3f2711-93f0-4b6e-8c02-99b6a3d4f4a1}" Method="IArchivable">
                  <Single Name="Text" Type="string">xStart</Single>
                </Single>
                <Single Name="Output" Type="{7ba05f1d-0cea-4f0f-9f28-4e5b1c6f9c11}" Method="IArchivable">
                  <Single Name="Id" Type="long">101</Single>
                </Single>
                <Single Name="Bounds" Type="string">10,20</Single>
                <Single Name="Id" Type="long">1</Single>
              </Single>
              <Single Type="{8d9e2b78-3efe-4fe4-8160-f3a7381ddd8f}" Method="IArchivable">
                <Single Name="Text" Type="{ee3f2711-93f0-4b6e-8c02-99b6a3d4f4a1}" Method="IArchivable">
                  <Single Name="Text" Type="string">xPump</Single>
                </Single>
                <Single Name="Input" Type="{7ba05f1d-0cea-4f0f-9f28-4e5b1c6f9c11}" Method="IArchivable">
                  <Single Name="Id" Type="long">102</Single>
                </Single>
                <Single Name="Bounds" Type="string">30,20</Single>
                <Single Name="Id" Type="long">2</Single>
              </Single>
              <Single Type="{5ae2e111-ecff-4a21-b647-2d4da63f8db7}" Method="IArchivable">
                <Single Name="SourcePinId" Type="long">101</Single>
                <Single Name="DestPinId" Type="long">102</Single>
              </Single>
            </List>
          </Single>"""


def _sfc_step(local_id: int, name_sid: str, initial: str) -> str:
    return f"""
              <Single Type="{{86ee92a2-d863-4136-be27-82b36d84211c}}" Method="IArchivable">
                <List Name="Attributes" Type="System.Collections.ArrayList">
                  <Single Type="{{0bd120e4-5b5c-4d5c-9ba1-0ec7911a1d0f}}" Method="IArchivable">
                    <Single Name="AttributeId" Type="System.Guid">38391c6d-0000-0000-0000-000000000000</Single>
                    <Single Name="Value" Type="{{58ea2781-6587-4b38-8601-e0c8d5a246d3}}" Method="IArchivable">
                      <Single Name="Value" Type="string">{name_sid}</Single>
                    </Single>
                  </Single>
                  <Single Type="{{0bd120e4-5b5c-4d5c-9ba1-0ec7911a1d0f}}" Method="IArchivable">
                    <Single Name="AttributeId" Type="System.Guid">6844a48e-0000-0000-0000-000000000000</Single>
                    <Single Name="Value" Type="{{58ea2781-6587-4b38-8601-e0c8d5a246d3}}" Method="IArchivable">
                      <Single Name="Value" Type="string">{initial}</Single>
                    </Single>
                  </Single>
                </List>
                <Single Name="ElementList" Type="{{3b0b1e16-9d8c-4d7a-8f6e-2a4c9e7f0f42}}" Method="IArchivable">
                  <List Name="InnerList" Type="System.Collections.ArrayList" />
                </Single>
                <Single Name="Id" Type="long">{local_id}</Single>
              </Single>"""


SFC_BODY = f"""
          <Single Name="Root" Type="{{b0a0b16a-67da-45a8-95a6-ba9bb7e1b3bd}}" Method="IArchivable">
            <Single Name="ElementList" Type="{{3b0b1e16-9d8c-4d7a-8f6e-2a4c9e7f0f42}}" Method="IArchivable">
              <List Name="InnerList" Type="System.Collections.ArrayList">{_sfc_step(1, "StepIdle", "True")}
                <Single Type="{{4ecb29e8-a90a-4646-84ac-2ff54215ab29}}" Method="IArchivable">
                  <Single Name="VariableName" Type="string">xStart</Single>
                  <Single Name="Id" Type="long">2</Single>
                </Single>
                <Single Type="{{7e39ac27-154f-419a-a255-6a6cf37d5ed0}}" Method="IArchivable">
                  <List Name="Attributes" Type="System.Collections.ArrayList">
                    <Single Type="{{0bd120e4-5b5c-4d5c-9ba1-0ec7911a1d0f}}" Method="IArchivable">
                      <Single Name="AttributeId" Type="System.Guid">38391c6d-0000-0000-0000-000000000000</Single>
                      <Single Name="Value" Type="{{58ea2781-6587-4b38-8601-e0c8d5a246d3}}" Method="IArchivable">
                        <Single Name="Value" Type="string">StepIdle</Single>
                      </Single>
                    </Single>
                  </List>
                  <Single Name="Id" Type="long">3</Single>
                </Single>
              </List>
            </Single>
          </Single>
          <Single Name="EnumTemplates" Type="System.Collections.ArrayList" />"""

ST_BODY = """
          <Single Name="TextDocument" Type="{f3878285-8e4f-490b-bb1b-9acbb7eb04db}" Method="IArchivable">
            <Array Name="TextLines" Type="{a5de0b0b-1cb5-4913-ac21-9d70293ec00d}">
              <Single Type="{a5de0b0b-1cb5-4913-ac21-9d70293ec00d}" Method="IArchivable">
                <Single Name="Id" Type="long">2</Single>
                <Single Name="Text" Type="string">xPump := xStart;</Single>
              </Single>
            </Array>
          </Single>"""

ST_DECL = ["PROGRAM PUMP_ST", "VAR", " xPump : BOOL;", "END_VAR"]
LD_DECL = [
    "FUNCTION_BLOCK PUMP_LD", "VAR_INPUT", " xStart : BOOL;", "END_VAR",
    "VAR_OUTPUT", " xPump : BOOL;", "END_VAR",
]
CFC_DECL = [
    "FUNCTION_BLOCK PUMP_CFC", "VAR_INPUT", " xStart : BOOL;", "END_VAR",
    "VAR_OUTPUT", " xPump : BOOL;", "END_VAR",
]
SFC_DECL = ["PROGRAM PUMP_SFC", "VAR", " xStart : BOOL;", "END_VAR"]

EXPORT_XML = (
    f"""<?xml version="1.0" encoding="utf-8"?>
<ExportFile>
  <StructuredView Guid="{{21af5390-2942-461a-bf89-951aaf6999f1}}">
  <List2 Name="EntryList">"""
    f"""{_pou_entry("PUMP_ST", "3b83b776-fb25-43b8-99f2-3c507c9143fc", ST_BODY, ST_DECL)}"""
    f"""{_pou_entry("PUMP_LD", NWL_IMPL_TYPE, NWL_BODY, LD_DECL)}"""
    f"""{_pou_entry("PUMP_CFC", CFC_IMPL_TYPE, CFC_BODY, CFC_DECL)}"""
    f"""{_pou_entry("PUMP_CFC_PAGE", CFC_PAGE_IMPL_TYPE, CFC_BODY, CFC_DECL)}"""
    f"""{_pou_entry("PUMP_SFC", SFC_IMPL_TYPE, SFC_BODY, SFC_DECL)}
  </List2>
  </StructuredView>
</ExportFile>
"""
).encode("ascii")


class TestElementToNode:
    def test_scalar_types(self) -> None:
        root = ET.fromstring(
            '<r><Single Name="b" Type="bool">True</Single>'
            '<Single Name="i" Type="long">17</Single>'
            '<Single Name="s" Type="string">hi</Single>'
            '<Single Name="g" Type="System.Guid">{D9A99D73-B633-47DB-B876-A752ACB25871}</Single>'
            '<Null Name="n" /></r>'
        )
        node = {child.get("Name"): element_to_node(child) for child in root}
        assert node["b"] is True
        assert node["i"] == 17
        assert node["s"] == "hi"
        assert node["g"] == "d9a99d73-b633-47db-b876-a752acb25871"
        assert node["n"] is None

    def test_containers(self) -> None:
        root = ET.fromstring(
            '<r><Single Name="o" Type="{ab7dd930-0000-0000-0000-000000000001}" Method="IArchivable">'
            '<List Name="l" Type="System.Collections.ArrayList">'
            '<Single Type="int">0</Single><Single Type="string">x</Single></List></Single>'
            '<Dictionary Name="d"><Entry><Key><Single Type="string">k</Single></Key>'
            '<Value><Single Type="int">5</Single></Value></Entry></Dictionary>'
            '<Array Name="bytes" Type="byte">QUJD</Array></r>'
        )
        obj = {child.get("Name"): element_to_node(child) for child in root}
        assert obj["o"]["_type"] == "ab7dd930-0000-0000-0000-000000000001"
        assert obj["o"]["l"] == [0, "x"]
        assert obj["d"] == {"k": 5}
        assert obj["bytes"] == "<bytes:3>"


class TestGraphBodies:
    def test_st_pou(self) -> None:
        summary = parse_codesys_v3_export(EXPORT_XML, "Synthetic.export")
        pou = next(p for p in summary.pous if p.name == "PUMP_ST")
        assert pou.language == "ST"
        assert pou.st_code == "xPump := xStart;"
        assert "PROGRAM PUMP_ST" in pou.raw_decl

    def test_nwl_body_decodes_contacts_coils_rungs(self) -> None:
        summary = parse_codesys_v3_export(EXPORT_XML, "Synthetic.export")
        pou = next(p for p in summary.pous if p.name == "PUMP_LD")
        assert pou.language == "LD"
        assert pou.nwl is not None
        assert pou.nwl["mode"] == "Ld"
        assert pou.nwl["networks"] == 1
        assert pou.nwl["contacts"] == 1
        assert pou.nwl["coils"] == 1
        net = pou.nwl["network_details"][0]
        assert net["title"] == "Start pump"
        assert net["contacts"][0]["operand"] == "xStart"
        assert net["contacts"][0]["kind"] == "NO"
        assert net["coils"][0]["operand"] == "xPump"
        assert net["rungs"] == ["xPump := xStart"]

    def test_cfc_body_decodes_block_and_wire(self) -> None:
        summary = parse_codesys_v3_export(EXPORT_XML, "Synthetic.export")
        pou = next(p for p in summary.pous if p.name == "PUMP_CFC")
        assert pou.language == "CFC"
        assert pou.cfc is not None
        assert pou.cfc["inVariables"][0]["expression"] == "xStart"
        assert pou.cfc["outVariables"][0]["expression"] == "xPump"
        assert pou.cfc["wires"][0]["from_id"] == "1"
        assert pou.cfc["wires"][0]["to_id"] == "2"
        assert pou.cfc["wires"][0]["wire_id"] == "w:cfc:1->2"

    def test_cfc_page_body_decodes_as_cfc(self) -> None:
        summary = parse_codesys_v3_export(EXPORT_XML, "Synthetic.export")
        pou = next(p for p in summary.pous if p.name == "PUMP_CFC_PAGE")
        assert pou.language == "CFC"
        assert pou.cfc is not None
        assert pou.cfc["inVariables"][0]["expression"] == "xStart"
        assert pou.cfc["outVariables"][0]["expression"] == "xPump"
        assert pou.cfc["wires"][0]["wire_id"] == "w:cfc:1->2"

    def test_sfc_body_decodes_steps_and_jumps(self) -> None:
        summary = parse_codesys_v3_export(EXPORT_XML, "Synthetic.export")
        pou = next(p for p in summary.pous if p.name == "PUMP_SFC")
        assert pou.language == "SFC"
        assert pou.sfc is not None
        assert pou.sfc["steps"][0]["name"] == "StepIdle"
        assert pou.sfc["steps"][0]["initial"] is True
        assert pou.sfc["transitions"][0]["name"] == "xStart"
        assert pou.sfc["jumps"][0]["target"] == "StepIdle"

    def test_decode_is_deterministic_with_stable_node_ids(self) -> None:
        first = parse_codesys_v3_export(EXPORT_XML, "Synthetic.export")
        second = parse_codesys_v3_export(EXPORT_XML, "Synthetic.export")
        assert first == second
        for pou in first.pous:
            ids = [nid for nid, _, _ in iter_pou_nodes(pou)]
            assert len(ids) == len(set(ids))
            assert all(nid.startswith(f"n:{pou.name}:") for nid in ids)
        ld = next(p for p in first.pous if p.name == "PUMP_LD")
        tags = [t for _, t, _ in iter_pou_nodes(ld)]
        assert tags == ["nwl.contact.NO", "nwl.coil.OUT"]

    def test_decode_graph_body_requires_graphical_lang(self) -> None:
        root = ET.fromstring(EXPORT_XML)
        impl = None
        for el in root.iter("Single"):
            if el.get("Name") == "Implementation" and "25e509de" in (el.get("Type") or ""):
                impl = el
                break
        assert impl is not None
        assert decode_graph_body(impl, "ST") is None
        assert decode_graph_body(None, "NWL") is None
