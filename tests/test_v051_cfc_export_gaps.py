"""v0.5.1 Part A: native-export Transition and new CFC element regressions."""

from __future__ import annotations

from open_co3.v3 import cfc, guids
from open_co3.xml.native_export import parse_codesys_v3_export


def test_native_export_transition_child_pou() -> None:
    def entry(gid: str, parent: str, name: str, tguid: str, obj: str) -> str:
        return (
            "<Single><Single Name=\"MetaObject\">"
            f"<Single Name=\"Guid\">{gid}</Single>"
            f"<Single Name=\"ParentGuid\">{parent}</Single>"
            f"<Single Name=\"Name\">{name}</Single>"
            f"<Single Name=\"TypeGuid\">{tguid}</Single>"
            "</Single>"
            f"<Single Name=\"Object\" Type=\"{{{tguid}}}\">{obj}</Single>"
            "</Single>"
        )

    def iface(decl: str) -> str:
        return (
            '<Single Name="Interface"><Single Name="TextDocument">'
            f'<Single Name="TextBlobForSerialisation">{decl}</Single>'
            "</Single></Single>"
        )

    def impl_st(body: str) -> str:
        return (
            f'<Single Name="Implementation" Type="{{{guids.V3_IMPL_ST}}}">'
            '<Single Name="TextDocument">'
            f'<Single Name="TextBlobForSerialisation">{body}</Single>'
            "</Single></Single>"
        )

    xml = (
        '<?xml version="1.0" encoding="utf-8"?><ExportFile><StructuredView>'
        '<List2 Name="EntryList">'
        + entry(
            "e2",
            "e1",
            "NoError",
            guids.V3_TYPE_TRANSITION,
            impl_st("NOT bError;"),
        )
        + entry(
            "e1",
            "",
            "Main",
            guids.V3_TYPE_POU,
            iface("PROGRAM Main\nEND_PROGRAM") + impl_st("bError := FALSE;"),
        )
        + "</List2></StructuredView></ExportFile>"
    ).encode("ascii")
    summary = parse_codesys_v3_export(xml, "Transition.export")
    by_name = {p.name: p for p in summary.pous}
    tr = by_name["Main.NoError"]
    assert (tr.pou_type, tr.member_kind, tr.parent_pou, tr.language) == (
        "transition",
        "Transition",
        "Main",
        "ST",
    )
    assert tr.st_code == "NOT bError;"
    assert summary.meta["oop_members"] == [{"kind": "transition", "name": "NoError"}]




def test_cfc_new_element_guids_resolve_pins() -> None:
    items = [
        {
            "_type": guids.CFC_TYPE_FUNCTION_ELEMENT,
            "Id": "fn1",
            "Bounds": "10,20",
            "Inputs": {"InnerList": [{"Id": 101}]},
            "Output": {"Id": 102},
            "Texts": {"InnerList": [{"Text": "dX"}, {"Text": "SMC_POSINFO"}]},
        },
        {
            "_type": guids.CFC_TYPE_STRUCT_ELEMENT,
            "Id": "st1",
            "Bounds": "30,20",
            "Input": {"Id": 103},
            "Outputs": {"InnerList": [{"Id": 104}, {"Id": 105}]},
            "Texts": {
                "InnerList": [
                    {"Text": "SMC_POSINFO"},
                    {"Text": "dX"},
                    {"Text": "dY"},
                ]
            },
        },
        {
            "_type": guids.CFC_TYPE_OUTPUT_ELEMENT_ALT,
            "Id": "o1",
            "Bounds": "60,20",
            "Input": {"Id": 106},
            "Text": {"Text": "AddEntryJump"},
        },
        {
            "_type": guids.CFC_TYPE_OUTPUT_ELEMENT_DYN,
            "Id": "o2",
            "Bounds": "60,40",
            "Input": {"Id": 107},
            "Text": {"_type": "fff1e223-4c07-403a-8f65-ee9035c0ad4d"},
        },
        {
            "_type": guids.CFC_TYPE_TEXT_ELEMENT,
            "Id": "txt1",
            "Bounds": "10,60",
            "Text": {"Text": "AddEntryJump"},
        },
        {"_type": guids.CFC_TYPE_CONNECTION, "SourcePinId": 102, "DestPinId": 103},
        {"_type": guids.CFC_TYPE_CONNECTION, "SourcePinId": 104, "DestPinId": 106},
        {"_type": guids.CFC_TYPE_CONNECTION, "SourcePinId": 105, "DestPinId": 107},
    ]
    result = cfc.decode_cfc({"Items": {"InnerList": items}})
    blocks = {b["localId"]: b for b in result["blocks"]}
    assert blocks["fn1"]["typeName"] == "SMC_POSINFO"
    assert blocks["fn1"]["inputs"] == ["dX"]
    assert blocks["st1"]["typeName"] == "SMC_POSINFO"
    assert blocks["st1"]["outputs"] == ["dX", "dY"]
    assert [v["expression"] for v in result["outVariables"]] == ["AddEntryJump", ""]
    assert "AddEntryJump" in result["comments"]
    assert result["wires"] == [
        {
            "from_id": "fn1",
            "from_pin": "OUT",
            "to_id": "st1",
            "to_pin": "IN",
            "wire_id": "w:cfc:fn1->st1",
        },
        {
            "from_id": "st1",
            "from_pin": "dX",
            "to_id": "o1",
            "to_pin": "IN",
            "wire_id": "w:cfc:st1->o1",
        },
        {
            "from_id": "st1",
            "from_pin": "dY",
            "to_id": "o2",
            "to_pin": "IN",
            "wire_id": "w:cfc:st1->o2",
        },
    ]


