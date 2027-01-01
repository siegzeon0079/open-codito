"""CD3.30a: LD2 pin wiring/fbd_tree, sfc_to_st lowering, FBS xml.v3 fallback."""

from __future__ import annotations

import json
import pathlib
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import pytest

from open_co3.fbs import parse_fbs_folder
from open_co3.inspect import inspect_path
from open_co3.ir.models import PouInfo
from open_co3.ir.serialize import json_payload
from open_co3.render import (
    nwl_to_il,
    nwl_to_st,
    render_fbd_flow_svg,
    render_fbd_svg,
    render_nwl_svg,
    sfc_to_st,
)
from open_co3.v3 import guids, ld2

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMOS = ROOT / "web" / "demos"
SAMPLES = ROOT / "Samples"
LD2_ARCHIVES = (
    SAMPLES / "archives" / "cds-text-sync-reference-project.zip",
    SAMPLES / "archives" / "Turck_TBEN_Lx_PLC_1x_Tutorial01.zip",
)


def _ld2_pous(path: pathlib.Path) -> list[PouInfo]:
    found: list[PouInfo] = []
    for summary in inspect_path(path):
        for pou in summary.pous:
            nwl = pou.nwl or {}
            if any("boxes" in net for net in nwl.get("network_details") or []):
                found.append(pou)
    return found


def _synthetic_ld2_model() -> dict:
    return {
        "$type": "LadderDataModel",
        "Networks": [
            {
                "Id": "n1",
                "Sequence": {
                    "$type": "Sequence",
                    "Elements": [
                        {
                            "$type": "Contact",
                            "Operand": {
                                "$type": "Operand",
                                "Expression": "xEnable",
                                "Modifier": {"$type": "Modifier", "Negation": True},
                            },
                        },
                        {
                            "$type": "Block",
                            "BlockType": "TON",
                            "Instance": {"$type": "Operand", "Expression": "fbTimer"},
                            "CallType": 2,
                            "En": True,
                            "Eno": True,
                            "Inputs": [
                                {"$type": "Input", "Pin": {"$type": "Pin", "Name": "IN"},
                                 "Sequence": {"$type": "Sequence"}},
                                {"$type": "Input", "Pin": {"$type": "Pin", "Name": "PT"},
                                 "Sequence": {"$type": "Sequence", "Elements": [
                                     {"$type": "InVariable",
                                      "Operand": {"$type": "Operand", "Expression": "T#500ms"}}
                                 ]}},
                            ],
                            "Outputs": [
                                {"$type": "Output", "Pin": {"$type": "Pin", "Name": "Q"},
                                 "OutVariable": {"$type": "OutVariable",
                                                 "Operand": {"$type": "Operand", "Expression": "xDone"}}},
                            ],
                        },
                        {"$type": "Coil", "Operand": {"$type": "Operand", "Expression": "xLamp"}},
                    ],
                },
            },
            {
                "Id": "n2",
                "Sequence": {
                    "$type": "Sequence",
                    "Elements": [
                        {"$type": "Contact", "Operand": {"$type": "Operand", "Expression": "xA"}},
                        {
                            "$type": "ParallelOpen",
                            "Branches": [
                                {"$type": "Sequence", "Elements": [
                                    {"$type": "Contact", "Operand": {"$type": "Operand", "Expression": "xB"}},
                                    {"$type": "Coil", "Operand": {"$type": "Operand", "Expression": "yB"}},
                                ]},
                                {"$type": "Sequence", "Elements": [
                                    {"$type": "Contact", "Operand": {"$type": "Operand", "Expression": "xC"}},
                                    {"$type": "Coil", "Operand": {"$type": "Operand", "Expression": "yC"}},
                                ]},
                            ],
                        },
                    ],
                },
            },
        ],
    }


def test_ld2_synthetic_pin_wiring_and_fbd_tree() -> None:
    graph = ld2.summarize({"ModelJson": json.dumps(_synthetic_ld2_model())})
    assert graph["networks"] == 2 and graph["boxes"] == 1
    assert graph["contacts"] == 4 and graph["nc_contacts"] == 1
    assert graph["coils"] == 3 and graph["branches"] == 1 and graph["fb_calls"] == 1

    net1 = graph["network_details"][0]
    box = net1["fb_calls"][0]
    assert box["box_type"] == "TON" and box["instance"] == "fbTimer"
    assert box["inputs"] == {"IN": "NOT xEnable", "PT": "T#500ms"}
    assert box["outputs"] == {"Q": "xDone"}
    root = net1["fbd_tree"][0]
    assert root["kind"] == "assign" and root["target"] == "xLamp"
    tree_box = root["input"]
    assert tree_box["kind"] == "box" and tree_box["name"] == "TON"
    assert [p["pin"] for p in tree_box["inputs"]] == ["IN", "PT"]
    assert tree_box["inputs"][0]["node"]["negated"] is True
    assert tree_box["outputs"] == [{"pin": "Q", "target": "xDone", "negated": False}]

    net2 = graph["network_details"][1]
    assert len(net2["parallel_branches"]) == 1
    assert len(net2["parallel_branches"][0]["branches"]) == 2
    assert [r["target"] for r in net2["fbd_tree"]] == ["yB", "yC"]
    assert all(r["input"]["kind"] == "gate" for r in net2["fbd_tree"])


@pytest.mark.skipif(not all(p.is_file() for p in LD2_ARCHIVES), reason="Samples corpus absent")
def test_ld2_real_corpus_wiring_fbd_tree_and_rendering() -> None:
    pous: list[PouInfo] = []
    for archive in LD2_ARCHIVES:
        pous.extend(_ld2_pous(archive))
    names = {p.name for p in pous}
    assert {"LD2_PROGRAMM", "p.Port02", "p.Unity", "p.Port14"} <= names

    non_empty_boxes = 0
    for pou in pous:
        assert pou.language == "LD" and isinstance(pou.nwl, dict)
        for net in pou.nwl["network_details"]:
            assert "boxes" in net
            if net["contacts"] or net["coils"] or net["boxes"]:
                assert net["fbd_tree"]
            for box in net["boxes"]:
                if box["inputs"] or box["outputs"]:
                    non_empty_boxes += 1
        for renderer in (render_fbd_flow_svg, render_fbd_svg, render_nwl_svg):
            svg = renderer(pou)
            ET.fromstring(svg)
            assert svg.strip()
        assert nwl_to_st(pou).strip()
        assert nwl_to_il(pou.nwl).strip()
    assert non_empty_boxes >= 10

    ref = {p.name: p for p in pous}
    ton = next(b for n in ref["LD2_PROGRAMM"].nwl["network_details"] for b in n["boxes"]
               if b["box_type"] == "TON")
    assert ton["inputs"]["IN"] == "xStart" and ton["inputs"]["PT"] == "T#2s"


def test_sfc_to_st_packaging_line_and_conveyor_demo() -> None:
    packaging = inspect_path(DEMOS / "packaging_line.export")[0]
    batch = next(p for p in packaging.pous if p.name == "BatchCycle")
    st = sfc_to_st(batch.sfc, batch.name)
    for token in (
        "CASE _sfc_step OF", "Idle:", "Fill:", "Mix:", "Drain:",
        "FillValve();", "IF xBatchRunning THEN", "_sfc_step := Fill;",
        "IF xDrained THEN", "_sfc_step := Idle;", "END_CASE;",
    ):
        assert token in st
    payload = json_payload([packaging])
    batch_dict = next(p for p in payload["projects"][0]["pous"] if p["name"] == "BatchCycle")
    assert batch_dict["language"] == "SFC"
    assert batch_dict["sfc_st"] == st

    conveyor = inspect_path(DEMOS / "conveyor_demo.xml")[0]
    sequence = next(p for p in conveyor.pous if p.name == "FB_Sequence")
    seq_st = sfc_to_st(sequence.sfc, sequence.name)
    for token in (
        "CASE _sfc_step OF", "Idle:", "Running:", "DoRun();",
        "IF xStart THEN", "_sfc_step := Running;", "IF xDone THEN", "_sfc_step := Idle;",
    ):
        assert token in seq_st
    conv_payload = json_payload([conveyor])
    seq_dict = next(p for p in conv_payload["projects"][0]["pous"] if p["name"] == "FB_Sequence")
    assert seq_dict["sfc_st"] == seq_st


def test_sfc_to_st_preserves_qualifiers_and_branches() -> None:
    sfc = {
        "steps": [
            {"localId": "1", "name": "Init", "initial": True, "actions": []},
            {"localId": "2", "name": "Work", "initial": False, "actions": [
                {"qualifier": q, "duration": "T#2s" if q == "L" else "", "target": f"Act{q}"}
                for q in ("N", "S", "R", "P0", "P1", "L", "D")
            ]},
        ],
        "transitions": [
            {"localId": "3", "from": "1", "condition": "xBlue"},
            {"localId": "4", "from": "1", "condition": "xRed"},
            {"localId": "5", "from": "2", "condition": "xDone"},
        ],
        "jumps": [{"localId": "6", "from": "2", "target": "Init"}],
    }
    st = sfc_to_st(sfc, "BranchDemo")
    for token in ("CASE _sfc_step OF", "IF xBlue THEN", "IF xRed THEN",
                  "(* S: ActS *)", "(* R: ActR *)", "(* P0: ActP0 *)",
                  "(* P1: ActP1 *)", "(* L [T#2s]: ActL *)", "(* D: ActD *)",
                  "_sfc_step := Init;"):
        assert token in st


def _xml_pou(name: str, impl_type: str, decl: str, body: str) -> str:
    return f"""<Single Type="{{6198ad31-4b98-445c-927f-3258a0e82fe3}}">
  <Single Name="MetaObject">
    <Single Name="Name" Type="string">{escape(name)}</Single>
    <Single Name="TypeGuid" Type="System.Guid">{guids.V3_TYPE_POU}</Single>
    <Array Name="EmbeddedTypeGuids" Type="System.Guid">
      <Single Type="System.Guid">{impl_type}</Single>
    </Array>
  </Single>
  <Single Name="Object">
    <Single Name="Interface">
      <Single Name="Text">{escape(decl)}</Single>
    </Single>
    <Single Name="Implementation" Type="{{{impl_type}}}">{body}</Single>
  </Single>
</Single>"""


def test_fbs_xml_v3_graphical_pou_fallback(tmp_path: pathlib.Path) -> None:
    fbs = tmp_path / "Graphical.fbsproj"
    fbs.mkdir()
    (fbs / "ProjectInfo.json").write_text(json.dumps({"Title": "Graphical FBS"}), encoding="ascii")
    ld2_body = (
        '<Single Name="ModelJson" Type="string">'
        + escape(json.dumps(_synthetic_ld2_model()))
        + "</Single>"
    )
    (fbs / "MotorLD.prg.xml.v3").write_text(
        _xml_pou("MotorLD", guids.V3_IMPL_LD2, "PROGRAM MotorLD", ld2_body), encoding="ascii"
    )
    fbd_body = """
      <Single Name="DefaultViewMode" Type="string">Fbd</Single>
      <List Name="NetworkList" Type="System.Collections.ArrayList">
        <Single Type="{d9a99d73-b633-47db-b876-a752acb25871}">
          <Single Name="Id" Type="long">1</Single>
          <Single Name="Title" Type="string">Lamp</Single>
          <List Name="NetworkItems" Type="System.Collections.ArrayList" />
        </Single>
      </List>"""
    (fbs / "LampCtrl.fb.xml.v3").write_text(
        _xml_pou("LampCtrl", guids.V3_IMPL_NWL, "FUNCTION_BLOCK LampCtrl", fbd_body), encoding="ascii"
    )
    (fbs / "Broken.xml.v3").write_text("<Single><Broken>", encoding="ascii")
    (fbs / "Device.device.xml.v3").write_text("<opaque/>", encoding="ascii")

    summary = parse_fbs_folder(fbs, fbs.name)
    by_name = {p.name: p for p in summary.pous}
    assert set(by_name) == {"MotorLD", "LampCtrl"}
    motor = by_name["MotorLD"]
    assert motor.language == "LD" and motor.pou_type == "program"
    assert motor.nwl is not None and motor.nwl["boxes"] == 1
    assert motor.nwl["network_details"][0]["fb_calls"][0]["inputs"]["PT"] == "T#500ms"
    lamp = by_name["LampCtrl"]
    assert lamp.language == "FBD" and lamp.pou_type == "function_block"
    assert lamp.nwl is not None and lamp.nwl["mode"].lower() == "fbd"
    assert "xml_v3_fallback_objects" in summary.meta
