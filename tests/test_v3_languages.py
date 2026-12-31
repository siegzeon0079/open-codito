"""V3 language decoders: NWL, CFC, SFC + compiled-library metadata (synthetic)."""

from __future__ import annotations

import io
import zipfile

from open_co3.detect import language_from_embedded, language_from_impl
from open_co3.ir.graphs import iter_pou_nodes, node_id, sanitize, tag, wire_id
from open_co3.ir.models import PouInfo
from open_co3.v3 import cfc, compiled_lib, guids, nwl, sfc


def operand(name: str, flags: int = 0) -> dict:
    return {"Operand": name, "Boolean": True, "Type": "BOOL", "Flags": flags, "Id": 7}


class TestLanguageDetection:
    def test_impl_by_shape(self) -> None:
        g = guids.V3_IMPL_LANGUAGE_GUIDS
        assert language_from_impl({"TextDocument": {}}, g) == "ST"
        assert language_from_impl({"_type": g["ST"]}, g) == "ST"
        assert language_from_impl({"NetworkList": []}, g) == "NWL"
        assert language_from_impl({"Items": {}, "CanvasWidth": 10}, g) == "CFC"
        assert (
            language_from_impl(
                {"_type": guids.V3_IMPL_CFC_PAGE},
                g,
                guids.V3_IMPL_LANGUAGE_GUID_ALIASES,
            )
            == "CFC"
        )
        assert language_from_impl({"Root": {}, "EnumTemplates": []}, g) == "SFC"
        assert language_from_impl({"_type": g["SFC"]}, g) == "SFC"
        assert language_from_impl({}, g) == "UNKNOWN"
        assert language_from_impl("garbage", g) == "UNKNOWN"

    def test_embedded_guids(self) -> None:
        g = guids.V3_IMPL_LANGUAGE_GUIDS
        assert language_from_embedded([g["CFC"]], g) == "CFC"
        assert (
            language_from_embedded(
                [guids.V3_IMPL_CFC_PAGE],
                g,
                guids.V3_IMPL_LANGUAGE_GUID_ALIASES,
            )
            == "CFC"
        )
        assert language_from_embedded([], g) == "LIB"


class TestNwl:
    def test_contact_and_coil_rung(self) -> None:
        start = {"_type": guids.NWL_TYPE_OPERAND_REF, "Operand": operand("xStart")}
        assign = {
            "_type": guids.NWL_TYPE_ASSIGN,
            "RValue": start,
            "OutputItems": {"OutputItems": [operand("xRun")]},
        }
        net = {"Id": 1, "Title": "Start motor", "NetworkItems": [assign]}
        summary = nwl.summarize({"DefaultViewMode": "Ld", "NetworkList": [net]})

        assert summary["mode"] == "Ld"
        assert summary["networks"] == 1
        assert summary["contacts"] == 1
        assert summary["contacts"] and summary["nc_contacts"] == 0
        assert summary["coils"] == 1
        assert summary["network_details"][0]["rungs"] == ["xRun := xStart"]
        assert summary["network_details"][0]["contacts"][0]["operand"] == "xStart"
        assert summary["network_details"][0]["coils"][0]["kind"] == "OUT"
        assert summary["titles"] == ["Start motor"]

    def test_nc_contact_negates(self) -> None:
        stop = {"_type": guids.NWL_TYPE_OPERAND_REF, "Operand": operand("xStop", flags=0x01)}
        net = {"Id": 2, "NetworkItems": [stop]}
        dn = nwl.decode_network(net, 1)
        assert dn["contacts"][0]["kind"] == "NC"
        assert dn["rungs"] == ["NOT xStop"]

    def test_and_box_combinator(self) -> None:
        a = {"_type": guids.NWL_TYPE_OPERAND_REF, "Operand": operand("xA")}
        b = {"_type": guids.NWL_TYPE_OPERAND_REF, "Operand": operand("xB")}
        box = {
            "_type": guids.NWL_TYPE_BOX,
            "BoxType": "AND",
            "CallType": "And",
            "InputItems": [a, b],
            "OutputItems": {},
        }
        dn = nwl.decode_network({"Id": 3, "NetworkItems": [box]}, 1)
        assert dn["rungs"] == ["(xA AND xB)"]


class TestCfc:
    def test_box_with_input_and_wire(self) -> None:
        items = [
            {"_type": guids.CFC_TYPE_INPUT_ELEMENT, "Id": "i1", "Text": {"Text": "xVal"}, "Output": {"Id": 31}},
            {
                "_type": guids.CFC_TYPE_BOX_ELEMENT,
                "Id": "b1",
                "Bounds": "10,20",
                "KindOfCall": "Function",
                "EnEno": False,
                "Inputs": {"InnerList": [{"Id": 11}]},
                "Outputs": {"InnerList": [{"Id": 21}]},
                "Texts": {"InnerList": [{"Text": "IN1"}, {"Text": "OUT"}, {"Text": "ADD"}, {"Text": "instAdd"}]},
            },
            {"_type": guids.CFC_TYPE_CONNECTION, "SourcePinId": 31, "DestPinId": 11},
        ]
        result = cfc.decode_cfc({"Items": {"InnerList": items}})
        assert result["blocks"][0]["typeName"] == "ADD"
        assert result["blocks"][0]["instanceName"] == "instAdd"
        assert result["blocks"][0]["pos"] == (10, 20)
        assert result["inVariables"][0]["expression"] == "xVal"
        assert result["wires"][0]["from_id"] == "i1"
        assert result["wires"][0]["from_pin"] == "xVal"
        assert result["wires"][0]["to_id"] == "b1"
        assert result["wires"][0]["to_pin"] == "IN1"
        # deterministic wire_id seam
        assert result["wires"][0]["wire_id"] == wire_id("cfc", "i1", "b1")


class TestSfc:
    def test_step_action_transition_jump(self) -> None:
        root = {
            "ElementList": {
                "InnerList": [
                    {
                        "_type": guids.SFC_TYPE_STEP,
                        "Id": "s1",
                        "Attributes": [
                            {"AttributeId": "38391c6d-0000-0000-0000-000000000000", "Value": {"Value": "Init"}},
                            {"AttributeId": "6844a48e-0000-0000-0000-000000000000", "Value": {"Value": "TRUE"}},
                        ],
                        "ElementList": {
                            "InnerList": [
                                {
                                    "_type": guids.SFC_TYPE_STEP_ACTION,
                                    "Attributes": [
                                        {"AttributeId": "38391c6d-0000", "Value": {"Value": "doInit"}},
                                        {"AttributeId": "e174fc0d-0000", "Value": {"Value": "N T#2s"}},
                                    ],
                                }
                            ]
                        },
                    },
                    {
                        "_type": guids.SFC_TYPE_TRANSITION,
                        "Id": "t1",
                        "VariableName": "trans1",
                        "Attributes": [
                            {"AttributeId": "38391c6d-0000", "Value": {"Value": "xDone"}}
                        ],
                    },
                    {
                        "_type": guids.SFC_TYPE_JUMP,
                        "Id": "j1",
                        "Attributes": [{"AttributeId": "38391c6d-0000", "Value": {"Value": "Init"}}],
                    },
                ]
            }
        }
        result = sfc.decode_sfc({"Root": root})
        assert result["steps"][0]["name"] == "Init"
        assert result["steps"][0]["initial"] is True
        assert result["steps"][0]["actions"] == [{"qualifier": "N", "duration": "T#2s", "target": "doInit"}]
        assert result["transitions"][0]["name"] == "trans1"
        assert result["transitions"][0]["condition"] == "xDone"
        assert result["jumps"][0]["target"] == "Init"


class TestCompiledLib:
    def test_lmd_docs(self) -> None:
        html = (
            "<html><body><h1>Foo (FB)</h1>"
            "<table><tr><th>Scope</th><th>Name</th><th>Type</th></tr>"
            "<tr><td>input</td><td>xIn</td><td>INT</td></tr></table>"
            "</body></html>"
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("Foo_FB.html", html)
        docs = compiled_lib.parse_lmd_html_docs(buf.getvalue())
        assert docs["Foo"]["kind"] == "function_block"
        assert docs["Foo"]["variables"][0].scope == "VAR_INPUT"
        assert docs["Foo"]["variables"][0].name == "xIn"

    def test_is_compiled_library(self) -> None:
        assert compiled_lib.is_compiled_library({"__languagemodel.auxiliary"}, "x.project") is True
        assert compiled_lib.is_compiled_library(set(), "StdLib.compiled-library") is True
        assert compiled_lib.is_compiled_library(set(), "x.project") is False

    def test_profile_and_language_model(self) -> None:
        profile = "CODESYS V3.5 SP14".encode("utf-16-le")
        assert compiled_lib.profile_ide_version(profile) == "CODESYS V3.5 SP14"
        assert compiled_lib.profile_ide_version(b"\x00" * 16) == ""
        meta = compiled_lib.language_model_meta(bytes(16))
        assert meta["languagemodel_bytes"] == 16
        assert meta["languagemodel_guid"] == "00000000-0000-0000-0000-000000000000"


class TestGraphSeams:
    def test_deterministic_ids(self) -> None:
        assert node_id("PLC_PRG", "nwl.contact", 1) == "n:PLC_PRG:nwl.contact:0001"
        assert node_id("PLC_PRG", "nwl.contact", 1) == node_id("PLC_PRG", "nwl.contact", 1)
        assert wire_id("cfc", "i1", "b1") == "w:cfc:i1->b1"
        assert tag("nwl", "coil", "S") == "nwl.coil.S"
        assert sanitize("PLC/PRG main") == "PLC-PRG-main"

    def test_iter_pou_nodes(self) -> None:
        pou = PouInfo(
            name="PLC_PRG",
            pou_type="program",
            language="LD",
            nwl={"network_details": [{"contacts": [{"operand": "x", "kind": "NO"}], "coils": []}]},
        )
        nodes = list(iter_pou_nodes(pou))
        assert len(nodes) == 1
        nid, ntag, rec = nodes[0]
        assert nid == "n:PLC_PRG:nwl.contact:0001"
        assert ntag == "nwl.contact.NO"
        assert rec["operand"] == "x"
        # stable across repeated runs
        assert next(iter(iter_pou_nodes(pou)))[0] == nid
