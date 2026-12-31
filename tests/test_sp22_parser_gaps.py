"""Focused CODESYS V3.5 SP22 parser regressions."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

from open_co3.detect import language_from_embedded, language_from_impl
from open_co3.iec_decl import parse_iec_var_decls
from open_co3.safe_io import MAX_NATIVE_EXPORT_XML_BYTES
from open_co3.v3 import guids, ld2
from open_co3.xml.helpers import reject_unsafe_xml
from open_co3.xml.native_export import export_extract_textdoc, parse_codesys_v3_export


def test_ld2_model_json_and_guid_detection() -> None:
    model = {
        "$type": "LadderDataModel",
        "Networks": [
            {
                "Id": 4,
                "Title": "Motor",
                "Sequence": {
                    "Elements": [
                        {"$type": "ContactNormallyClosed", "VariableName": "xStop"},
                        {"$type": "Contact", "VariableName": "xStart"},
                        {"$type": "CoilSet", "VariableName": "xRun"},
                        {"$type": "FunctionBlock", "TypeName": "TON", "InstanceName": "timer"},
                        {"$type": "ParallelBranch", "Mode": "Parallel"},
                        {"$type": "Comment", "Text": "motor rung"},
                    ]
                },
            }
        ],
    }
    impl = {"_type": guids.V3_IMPL_LD2, "ModelJson": json.dumps(model)}
    assert guids.V3_IMPL_LANGUAGE_GUIDS["LD"] == guids.V3_IMPL_LD2
    assert language_from_impl(impl, guids.V3_IMPL_LANGUAGE_GUIDS) == "LD"
    assert language_from_embedded([guids.V3_IMPL_LD2], guids.V3_IMPL_LANGUAGE_GUIDS) == "LD"

    graph = ld2.summarize(impl)
    assert graph["mode"] == "LD"
    assert graph["networks"] == 1
    network = graph["network_details"][0]
    assert [item["operand"] for item in network["contacts"]] == ["xStop", "xStart"]
    assert network["contacts"][0]["kind"] == "NC"
    assert network["coils"][0]["kind"] == "S"
    assert network["boxes"][0]["box_type"] == "TON"
    assert len(network["parallel_branches"]) == 1
    assert network["comments"] == ["motor rung"]
    assert ld2.summarize({"ModelJson": "not-json"})["networks"] == 0
    model_json = json.dumps(model)
    xml = f"""<ExportFile><List Name="EntryList"><Single>
      <Single Name="MetaObject">
        <Single Name="Guid">bbbbbbbb-0000-0000-0000-000000000001</Single>
        <Single Name="Name">Main</Single>
        <Single Name="TypeGuid">{guids.V3_TYPE_POU}</Single>
      </Single>
      <Single Name="Object">
        <Single Name="Interface"><Single Name="Text">PROGRAM Main</Single></Single>
        <Single Name="Implementation" Type="{{{guids.V3_IMPL_LD2}}}">
          <Single Name="ModelJson" Type="string">{model_json}</Single>
        </Single>
      </Single>
    </Single></List></ExportFile>""".encode()
    pou = parse_codesys_v3_export(xml, "LD2.export").pous[0]
    assert pou.language == "LD"
    assert pou.nwl is not None
    assert pou.nwl["network_details"][0]["contacts"][0]["operand"] == "xStop"


def test_var_declarations_support_lists_and_single_line_scope() -> None:
    decls = parse_iec_var_decls(
        "VAR_INPUT RETAIN in : REAL; lo : REAL; hi : REAL; END_VAR\n"
        "bFw, bBw : BOOL; // paired direction\n"
        "a1,a2,a3,a4 : ARRAY[0..7] OF BOOL := [FALSE, TRUE];"
    )
    assert [(v.name, v.data_type, v.scope) for v in decls[:3]] == [
        ("in", "REAL", "VAR_INPUT"),
        ("lo", "REAL", "VAR_INPUT"),
        ("hi", "REAL", "VAR_INPUT"),
    ]
    assert [(v.name, v.data_type, v.initial) for v in decls[3:5]] == [
        ("bFw", "BOOL", ""),
        ("bBw", "BOOL", ""),
    ]
    assert all(v.comment == "paired direction" for v in decls[3:5])
    assert [(v.name, v.initial) for v in decls[5:]] == [
        ("a1", "[FALSE, TRUE]"),
        ("a2", "[FALSE, TRUE]"),
        ("a3", "[FALSE, TRUE]"),
        ("a4", "[FALSE, TRUE]"),
    ]
    assert all(v.data_type == "ARRAY[0..7] OF BOOL" for v in decls[5:])


def test_native_export_text_blob_and_size_override(monkeypatch) -> None:
    textdoc = ET.fromstring(
        "<Single><Single Name='Text'>legacy line</Single>"
        "<Single Name='TextBlobForSerialisation'>  first\r\nsecond  </Single></Single>"
    )
    assert export_extract_textdoc(textdoc) == "first\nsecond"
    assert export_extract_textdoc(ET.fromstring("<Single><Single Name='Text'>old</Single></Single>")) == "old"
    assert MAX_NATIVE_EXPORT_XML_BYTES == 96 * 1024 * 1024
    assert reject_unsafe_xml(b"<root/>", "small.xml", max_bytes=6)
    assert reject_unsafe_xml(b"<root/>", "small.xml", max_bytes=7) == ""
    monkeypatch.setattr("open_co3.xml.native_export.MAX_NATIVE_EXPORT_XML_BYTES", 5)
    summary = parse_codesys_v3_export(b"<ExportFile/>", "limited.export")
    assert "size cap" in summary.warnings[0]


def test_native_export_recognizes_new_gvl_types() -> None:
    entries = []
    for idx, (name, type_guid) in enumerate(
        (
            ("Persistent", guids.V3_TYPE_PERSISTENT_VARS),
            ("TaskLocal", guids.V3_TYPE_TASK_LOCAL_GVL),
        ),
        start=1,
    ):
        entries.append(
            f"""<Single><Single Name="MetaObject">
              <Single Name="Guid">aaaaaaaa-0000-0000-0000-00000000000{idx}</Single>
              <Single Name="ParentGuid" />
              <Single Name="Name">{name}</Single>
              <Single Name="TypeGuid">{type_guid}</Single>
            </Single><Single Name="Object"><Single Name="Interface">
              <Single Name="Text">VAR_GLOBAL</Single>
              <Single Name="Text">g{idx} : BOOL;</Single>
              <Single Name="Text">END_VAR</Single>
            </Single></Single></Single>"""
        )
    xml = f"<ExportFile><List Name='EntryList'>{''.join(entries)}</List></ExportFile>".encode()
    summary = parse_codesys_v3_export(xml, "gvl.export")
    assert {name: vars_[0].name for name, vars_ in summary.gvls.items()} == {
        "Persistent": "g1",
        "TaskLocal": "g2",
    }


def test_native_export_records_pou_action_as_oop_member() -> None:
    xml = f"""<ExportFile><List Name="EntryList"><Single>
      <Single Name="MetaObject">
        <Single Name="Guid">cccccccc-0000-0000-0000-000000000001</Single>
        <Single Name="ParentGuid" />
        <Single Name="Name">Reset</Single>
        <Single Name="TypeGuid">{guids.V3_TYPE_ACTION}</Single>
      </Single>
    </Single></List></ExportFile>""".encode()
    summary = parse_codesys_v3_export(xml, "action.export")
    assert summary.meta["oop_members"] == [{"kind": "action", "name": "Reset"}]
