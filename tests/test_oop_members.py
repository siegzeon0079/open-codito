"""CD3.27a: OOP / Interface child-POU decoding in V3 binary and export."""

from __future__ import annotations

import io
import json
import xml.sax.saxutils as saxutils
import zipfile
from typing import Any

from open_co3.ir.models import PouInfo
from open_co3.ir.serialize import summary_to_dict
from open_co3.v3 import guids, zip_project
from open_co3.xml.native_export import parse_codesys_v3_export

POU = guids.V3_TYPE_POU
ITF = guids.V3_TYPE_INTERFACE
METHOD = guids.V3_TYPE_METHOD
ACTION = guids.V3_TYPE_ACTION
PROPERTY = guids.V3_TYPE_PROPERTY
ACCESSOR = guids.V3_TYPE_PROP_ACCESSOR
ITF_METHOD = guids.V3_TYPE_ITF_METHOD
ITF_ACCESSOR = guids.V3_TYPE_ITF_PROP_ACCESSOR
DECL_KEY = "{a9ed5b7e-75c5-4651-af16-d2c27e98cb94}"
TEXT_KEY = "{f3878285-8e4f-490b-bb1b-9acbb7eb04db}"
ST_TEXT = {"TextBlobForSerialisation": "x := TRUE;"}
CFC_IMPL = {
    "_type": guids.V3_IMPL_CFC, "CanvasWidth": 400, "CanvasHeight": 300,
    "Items": {"InnerList": [
        {"_type": guids.CFC_TYPE_INPUT_ELEMENT, "Id": "i1", "Text": {"Text": "xStart"},
         "Output": {"Id": 101}, "Bounds": "10,20"},
        {"_type": guids.CFC_TYPE_OUTPUT_ELEMENT, "Id": "o1", "Text": {"Text": "xRun"},
         "Input": {"Id": 102}, "Bounds": "30,20"},
        {"_type": guids.CFC_TYPE_CONNECTION, "SourcePinId": 101, "DestPinId": 102},
    ]},
}
LD2_IMPL = {
    "_type": guids.V3_IMPL_LD2,
    "ModelJson": json.dumps(
        {
            "$type": "LadderDataModel",
            "Networks": [
                {
                    "Sequence": {
                        "Elements": [
                            {"$type": "Contact", "VariableName": "xStart"},
                            {"$type": "Coil", "VariableName": "xRun"},
                        ]
                    }
                }
            ],
        }
    ),
}
NWL_IMPL = {
    "_type": guids.V3_IMPL_NWL,
    "DefaultViewMode": "Ld",
    "NetworkList": [
        {
            "Id": 1,
            "Title": "Net1",
            "NetworkItems": [
                {
                    "_type": guids.NWL_TYPE_ASSIGN,
                    "RValue": {
                        "_type": guids.NWL_TYPE_OPERAND_REF,
                        "Operand": {
                            "Operand": "xStart",
                            "Boolean": True,
                            "Type": "BOOL",
                            "Flags": 0,
                            "Id": 1,
                        },
                    },
                    "OutputItems": {
                        "OutputItems": [
                            {
                                "Operand": "xRun",
                                "Boolean": False,
                                "Type": "BOOL",
                                "Flags": 0,
                                "Id": 2,
                            }
                        ]
                    },
                    "Id": 3,
                }
            ],
        }
    ],
    "BranchCounter": 0,
}


def _build_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("__shared_data_storage_string_table__.auxiliary", b"\x00")
        zf.writestr("__shared_data_storage_schema_table__.auxiliary", b"\x00")
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _binary_fixture() -> tuple[bytes, dict[bytes, Any]]:
    payloads: dict[bytes, Any] = {}
    files: dict[str, bytes] = {}

    def add(guid: str, name: str, tguid: str, parent: str, obj: dict[str, Any] | None) -> None:
        meta = {"Name": name, "TypeGuid": tguid, "ParentGuid": parent}
        mraw = ("meta:" + guid).encode()
        payloads[mraw] = meta
        files[guid + ".meta"] = mraw
        if obj is not None:
            oraw = ("obj:" + guid).encode()
            payloads[oraw] = obj
            files[guid + ".object"] = oraw

    add("0001", "FB_Test", POU, "", {
        "Interface": {"TextDocument": {"TextBlobForSerialisation": "FUNCTION_BLOCK FB_Test\nVAR\n x : BOOL;\nEND_VAR"}},
        "Implementation": {"_type": guids.V3_IMPL_ST, "TextDocument": ST_TEXT},
    })
    add("0002", "Calc", METHOD, "0001", {
        "Interface": {"TextDocument": {"TextBlobForSerialisation":
            "METHOD Calc : BOOL\nVAR_INPUT\n x : BOOL;\nEND_VAR"}},
        "Implementation": {"_type": guids.V3_IMPL_ST, "TextBlobForSerialisation": "Calc := x;"},
    })
    add("0003", "Run", ACTION, "0001", {
        "Implementation": {"_type": guids.V3_IMPL_ST, "TextBlobForSerialisation": "x := TRUE;"},
    })
    add("0004", "Net1", ACTION, "0001", {"Implementation": NWL_IMPL})
    add("0005", "Ld1", ACTION, "0001", {"Implementation": LD2_IMPL})
    add("0006", "Cfc1", ACTION, "0001", {"Implementation": CFC_IMPL})
    add("0007", "Status", PROPERTY, "0001", {
        "Interface": {"TextDocument": {"TextBlobForSerialisation": "PROPERTY Status : INT"}},
    })
    add("0008", "Get", ACCESSOR, "0007", {
        "Interface": {"TextDocument": {"TextBlobForSerialisation": "VAR\nEND_VAR"}},
        "Implementation": {"_type": guids.V3_IMPL_ST, "TextBlobForSerialisation": "Status := _i;"},
        "IsGet": True,
    })
    add("0009", "Set", ACCESSOR, "0007", {
        "Interface": {"TextDocument": {"TextBlobForSerialisation": "VAR\nEND_VAR"}},
        "Implementation": {"_type": guids.V3_IMPL_ST, "TextBlobForSerialisation": "_i := Status;"},
        "IsGet": False,
    })
    add("000a", "ITest", ITF, "", {
        "Interface": {"TextDocument": {"TextBlobForSerialisation": "INTERFACE ITest EXTENDS IBase"}},
    })
    add("000b", "Check", ITF_METHOD, "000a", {
        "Interface": {"TextDocument": {"TextBlobForSerialisation": "METHOD Check : BOOL\nVAR_INPUT\nEND_VAR"}},
    })
    add("000c", "Value", PROPERTY, "000a", {
        "Interface": {"TextDocument": {"TextBlobForSerialisation": "PROPERTY Value : BOOL"}},
    })
    add("000d", "Get", ITF_ACCESSOR, "000c", {
        "Interface": {"TextDocument": {"TextBlobForSerialisation": ""}},
        "IsGet": True,
    })
    return _build_zip(files), payloads


def _patch_binary(monkeypatch, payloads: dict[bytes, Any]) -> None:
    def fake_deserialize(raw: bytes, schemas: Any, st: Any) -> Any:
        if raw in payloads:
            return payloads[raw]
        raise ValueError("unexpected test payload")

    monkeypatch.setattr(zip_project, "deserialize", fake_deserialize)


def test_binary_child_pous_and_oop_compat(monkeypatch) -> None:
    data, payloads = _binary_fixture()
    _patch_binary(monkeypatch, payloads)
    summary = zip_project.parse_v3_zip_project(data, "Synthetic.project")
    assert summary.warnings == []
    names = [p.name for p in summary.pous]
    assert names[:9] == [
        "FB_Test", "FB_Test.Calc", "FB_Test.Run", "FB_Test.Net1",
        "FB_Test.Ld1", "FB_Test.Cfc1", "FB_Test.Status",
        "FB_Test.Status.Get", "FB_Test.Status.Set",
    ]
    assert names[9:] == [
        "ITest", "ITest.Check", "ITest.Value", "ITest.Value.Get",
    ]
    assert len(summary.meta["oop_members"]) == 12
    assert {"name": "Status", "kind": "property", "parent": "FB_Test"} in summary.meta["oop_members"]
    assert {"name": "ITest", "kind": "interface", "parent": ""} in summary.meta["oop_members"]
    by_name = {p.name: p for p in summary.pous}
    method = by_name["FB_Test.Calc"]
    assert (method.pou_type, method.language, method.parent_pou, method.member_kind) == (
        "method", "ST", "FB_Test", "Method"
    )
    assert method.st_code == "Calc := x;"
    assert "METHOD Calc : BOOL" in method.raw_decl
    assert method.variables[0].name == "x"

    action = by_name["FB_Test.Run"]
    assert (action.pou_type, action.language, action.member_kind) == ("action", "ST", "Action")
    assert action.raw_decl == "" and action.st_code == "x := TRUE;"

    assert by_name["FB_Test.Net1"].language == "LD"
    assert by_name["FB_Test.Net1"].nwl["contacts"] == 1
    assert by_name["FB_Test.Ld1"].language == "LD"
    assert by_name["FB_Test.Ld1"].nwl["contacts"] == 1
    assert by_name["FB_Test.Cfc1"].language == "CFC"
    assert len(by_name["FB_Test.Cfc1"].cfc["wires"]) == 1

    prop = by_name["FB_Test.Status"]
    assert (prop.pou_type, prop.language, prop.member_kind) == ("property", "ST", "Property")
    assert prop.raw_decl == "PROPERTY Status : INT"
    get = by_name["FB_Test.Status.Get"]
    assert (get.pou_type, get.parent_pou, get.member_kind) == (
        "property_get", "FB_Test", "PropertyGet"
    )
    assert get.st_code == "Status := _i;"
    set_ = by_name["FB_Test.Status.Set"]
    assert (set_.pou_type, set_.member_kind) == ("property_set", "PropertySet")
    assert set_.st_code == "_i := Status;"

    itf = by_name["ITest"]
    assert (itf.pou_type, itf.parent_pou, itf.member_kind, itf.language) == (
        "interface", "", "Interface", "ST"
    )
    itf_method = by_name["ITest.Check"]
    assert (itf_method.pou_type, itf_method.parent_pou, itf_method.member_kind) == (
        "method", "ITest", "InterfaceMethod"
    )
    assert "METHOD Check" in itf_method.raw_decl
    assert by_name["ITest.Value"].member_kind == "InterfaceProperty"
    assert by_name["ITest.Value.Get"].parent_pou == "ITest"
    assert by_name["ITest.Value.Get"].member_kind == "PropertyGet"

    d = summary_to_dict(summary)
    row = next(p for p in d["pous"] if p["name"] == "FB_Test.Calc")
    assert row["parent_pou"] == "FB_Test" and row["member_kind"] == "Method"
    assert method.to_dict()["member_kind"] == "Method"


def test_binary_accessor_isget_fallback_by_name(monkeypatch) -> None:
    payloads: dict[bytes, Any] = {}
    files: dict[str, bytes] = {}

    def add(guid: str, name: str, tguid: str, parent: str, obj: dict[str, Any] | None) -> None:
        mraw = ("meta:" + guid).encode()
        payloads[mraw] = {"Name": name, "TypeGuid": tguid, "ParentGuid": parent}
        files[guid + ".meta"] = mraw
        if obj is not None:
            oraw = ("obj:" + guid).encode()
            payloads[oraw] = obj
            files[guid + ".object"] = oraw

    def doc(text: str) -> dict[str, Any]:
        return {"Interface": {"TextDocument": {"TextBlobForSerialisation": text}}}

    add("1000", "FB", POU, "", doc("FUNCTION_BLOCK FB"))
    add("1001", "P", PROPERTY, "1000", doc("PROPERTY P : INT"))
    add("1002", "Get", ACCESSOR, "1001", doc("VAR\nEND_VAR"))
    _patch_binary(monkeypatch, payloads)
    summary = zip_project.parse_v3_zip_project(_build_zip(files), "Fallback.project")
    get = next(p for p in summary.pous if p.name == "FB.P.Get")
    assert get.member_kind == "PropertyGet" and get.pou_type == "property_get"


def _entry(gid: str, parent: str, name: str, tguid: str, obj: str) -> str:
    return f"""<Single>
      <Single Name="MetaObject">
        <Single Name="Guid">{gid}</Single>
        <Single Name="ParentGuid">{parent}</Single>
        <Single Name="Name">{name}</Single>
        <Single Name="TypeGuid">{tguid}</Single>
      </Single>
      <Single Name="Object" Type="{{{tguid}}}">{obj}</Single>
    </Single>"""


def _iface(decl: str, *, blob: bool = False) -> str:
    tag = "TextBlobForSerialisation" if blob else "Text"
    text = f'<Single Name="{tag}">{saxutils.escape(decl)}</Single>'
    return (f'<Single Name="Interface" Type="{DECL_KEY}">'
            f'<Single Name="TextDocument" Type="{TEXT_KEY}">{text}</Single></Single>')


def _impl_st(body: str) -> str:
    return (
        f'<Single Name="Implementation" Type="{{{guids.V3_IMPL_ST}}}">'
        f'<Single Name="TextDocument" Type="{TEXT_KEY}"><Single Name="Text">{saxutils.escape(body)}</Single>'
        '</Single></Single>'
    )


def _impl_nwl() -> str:
    return (
        f'<Single Name="Implementation" Type="{{{guids.V3_IMPL_NWL}}}">'
        '<Single Name="DefaultViewMode" Type="string">Ld</Single>'
        '<List Name="NetworkList" Type="System.Collections.ArrayList">'
        f'<Single Type="{{{guids.NWL_TYPE_NETWORK}}}">'
        '<Single Name="Title" Type="string">Net1</Single>'
        '<List Name="NetworkItems" Type="System.Collections.ArrayList">'
        f'<Single Type="{{{guids.NWL_TYPE_ASSIGN}}}">'
        f'<Single Name="RValue" Type="{{{guids.NWL_TYPE_OPERAND_REF}}}">'
        '<Single Name="Operand" Type="string">xStart</Single>'
        '<Single Name="Type" Type="string">BOOL</Single>'
        '<Single Name="Boolean" Type="bool">True</Single>'
        '<Single Name="Id" Type="long">1</Single></Single>'
        '<Single Name="OutputItems" Type="{f40d3e09-c02c-4522-a88c-dac23558cfc4}">'
        '<List Name="OutputItems" Type="System.Collections.ArrayList">'
        '<Single Type="{c9b2f165-48a2-4a45-8326-3952d8a3d708}">'
        '<Single Name="Operand" Type="string">xRun</Single>'
        '<Single Name="Type" Type="string">BOOL</Single>'
        '<Single Name="Boolean" Type="bool">False</Single>'
        '<Single Name="Id" Type="long">2</Single></Single>'
        '</List></Single><Single Name="Id" Type="long">3</Single></Single>'
        '</List></Single></List></Single>'
    )


def _impl_ld2() -> str:
    model = json.dumps({"$type": "LadderDataModel", "Networks": [{"Sequence": {"Elements": [
        {"$type": "Contact", "VariableName": "xStart"},
        {"$type": "Coil", "VariableName": "xRun"},
    ]}}]})
    return (
        f'<Single Name="Implementation" Type="{{{guids.V3_IMPL_LD2}}}">'
        f'<Single Name="ModelJson" Type="string">{saxutils.escape(model)}</Single></Single>'
    )


def _impl_cfc() -> str:
    return (
        f'<Single Name="Implementation" Type="{{{guids.V3_IMPL_CFC}}}">'
        '<Single Name="CanvasWidth" Type="int">400</Single>'
        '<Single Name="Items" Type="{e5a377d3-6819-4b48-b29f-34ba5c5b1b34}">'
        '<List Name="InnerList" Type="System.Collections.ArrayList" /></Single></Single>'
    )


def _export_fixture() -> bytes:
    entries = [
        _entry("e0002", "e0001", "Calc", METHOD,
               _iface("METHOD Calc : BOOL\nVAR_INPUT\n x : BOOL;\nEND_VAR", blob=True)
               + _impl_st("Calc := x;")),
        _entry("e0001", "", "FB_Export", POU,
               _iface("FUNCTION_BLOCK FB_Export\nVAR\n x : BOOL;\nEND_VAR") + _impl_st("x := TRUE;")),
        _entry("e0003", "e0001", "Status", PROPERTY,
               _iface("PROPERTY Status : INT")),
        _entry("e0004", "e0003", "Get", ACCESSOR,
               _iface("VAR\nEND_VAR") + _impl_st("Status := _i;") + '<Single Name="IsGet" Type="bool">True</Single>'),
        _entry("e0005", "e0003", "Set", ACCESSOR,
               _iface("VAR\nEND_VAR") + _impl_st("_i := Status;") + '<Single Name="IsGet" Type="bool">False</Single>'),
        _entry("e0006", "e0001", "RunST", ACTION, _impl_st("x := TRUE;")),
        _entry("e0007", "e0001", "RunNWL", ACTION, _impl_nwl()),
        _entry("e0008", "e0001", "RunLD", ACTION, _impl_ld2()),
        _entry("e0009", "e0001", "RunCFC", ACTION, _impl_cfc()),
        _entry("e000a", "", "ITF_Export", ITF, _iface("INTERFACE ITF_Export", blob=True)),
        _entry("e000b", "e000a", "Check", ITF_METHOD, _iface("METHOD Check : BOOL\nVAR_INPUT\nEND_VAR")),
    ]
    return (
        '<?xml version="1.0" encoding="utf-8"?><ExportFile><StructuredView><List2 Name="EntryList">'
        + "".join(entries)
        + "</List2></StructuredView></ExportFile>"
    ).encode("ascii")


def test_export_child_pous_and_oop_compat() -> None:
    summary = parse_codesys_v3_export(_export_fixture(), "OOPS.export")
    names = [p.name for p in summary.pous]
    assert names == [
        "FB_Export", "FB_Export.Calc", "FB_Export.Status",
        "FB_Export.Status.Get", "FB_Export.Status.Set",
        "FB_Export.RunST", "FB_Export.RunNWL", "FB_Export.RunLD", "FB_Export.RunCFC",
        "ITF_Export", "ITF_Export.Check",
    ]
    assert len(summary.meta["oop_members"]) == 10
    assert summary.meta["oop_members"][0] == {"kind": "method", "name": "Calc"}
    by_name = {p.name: p for p in summary.pous}
    calc = by_name["FB_Export.Calc"]
    assert (calc.pou_type, calc.language, calc.parent_pou, calc.member_kind) == (
        "method", "ST", "FB_Export", "Method"
    )
    assert calc.st_code == "Calc := x;" and "METHOD Calc" in calc.raw_decl
    get = by_name["FB_Export.Status.Get"]
    assert (get.pou_type, get.member_kind, get.st_code) == (
        "property_get", "PropertyGet", "Status := _i;"
    )
    set_ = by_name["FB_Export.Status.Set"]
    assert (set_.pou_type, set_.member_kind) == ("property_set", "PropertySet")
    assert by_name["FB_Export.RunNWL"].language == "LD"
    assert by_name["FB_Export.RunNWL"].nwl["networks"] == 1
    assert by_name["FB_Export.RunLD"].language == "LD"
    assert by_name["FB_Export.RunLD"].nwl["contacts"] == 1
    assert by_name["FB_Export.RunCFC"].language == "CFC"
    assert by_name["FB_Export.RunCFC"].cfc is not None
    itf = by_name["ITF_Export"]
    assert (itf.pou_type, itf.member_kind, itf.parent_pou) == ("interface", "Interface", "")
    itf_m = by_name["ITF_Export.Check"]
    assert (itf_m.pou_type, itf_m.member_kind, itf_m.parent_pou) == (
        "method", "InterfaceMethod", "ITF_Export"
    )
    assert isinstance(calc, PouInfo)
