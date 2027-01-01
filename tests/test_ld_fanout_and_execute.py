"""Tests for LD fan-out branch trees, EXECUTE EN/ENO pins, and uniform right rails."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

from open_co3.ir.models import PouInfo
from open_co3.render.svg_nwl import render_nwl_svg
from open_co3.v3.ld2 import summarize as summarize_ld2

SVG_NS = "{http://www.w3.org/2000/svg}"
SVG_TEXT = f"{SVG_NS}text"
SVG_LINE = f"{SVG_NS}line"
SVG_RECT = f"{SVG_NS}rect"

_ARM_PAIRS = [
    ("GVL.Port00_IN[3].0", "_Port1INPUTData.OSS1"),
    ("GVL.Port00_IN[3].1", "_Port1INPUTData.OSS2"),
    ("GVL.Port00_IN[3].2", "_Port1INPUTData.TSS"),
    ("GVL.Port00_IN[3].3", "_Port1INPUTData.SSC1"),
]


def _fanout_pou(*, ld2_flat: bool) -> PouInfo:
    contacts = [{"operand": "_IOPortOK[0]", "kind": "NO", "type": "BOOL"}]
    coils = []
    targets = []
    for bit, coil in _ARM_PAIRS:
        contacts.append({"operand": bit, "kind": "NO", "type": "BOOL"})
        coils.append({"operand": coil, "kind": "OUT", "type": "BOOL", "condition": f"_IOPortOK[0] AND {bit}"})
        first_in = (
            {"kind": "operand", "name": "_IOPortOK[0]", "negated": False, "edge": ""}
            if ld2_flat
            else {"kind": "branch_ref", "var_id": 0}
        )
        targets.append({
            "kind": "assign",
            "target": coil,
            "op": "",
            "negated": False,
            "edge": "",
            "input": {
                "kind": "gate",
                "op": "&",
                "negated": False,
                "inputs": [first_in, {"kind": "operand", "name": bit, "negated": False, "edge": ""}],
            },
        })
    fbd_tree = (
        targets
        if ld2_flat
        else [{
            "kind": "branch",
            "var_id": 0,
            "input": {"kind": "operand", "name": "_IOPortOK[0]", "negated": False, "edge": ""},
            "targets": targets,
        }]
    )
    net = {
        "index": 7,
        "title": "",
        "out_commented": False,
        "contacts": contacts,
        "coils": coils,
        "fb_calls": [],
        "operations": [],
        "parallel_branches": [
            {
                "mode": "Parallel" if ld2_flat else "FanOut",
                "input": "_IOPortOK[0]",
                "branches": [f"{coil} := _IOPortOK[0] AND {bit}" for bit, coil in _ARM_PAIRS],
                "id": None,
            }
        ],
        "fbd_tree": fbd_tree,
    }
    return PouInfo(name="p.Port00", pou_type="program", language="LD", nwl={"mode": "LD", "network_details": [net]})


def _assert_fanout_layout(svg: str) -> None:
    root = ET.fromstring(svg)
    texts = {
        el.text: (float(el.attrib["x"]), float(el.attrib["y"]))
        for el in root.iter(SVG_TEXT)
        if el.text
    }
    assert not any((el.text or "").startswith("parallel:") for el in root.iter(SVG_TEXT))

    trunk_x, trunk_y = texts["_IOPortOK[0]"]
    arm_contact_xs = [texts[bit][0] for bit, _ in _ARM_PAIRS]
    arm_coil_xs = [texts[coil][0] for _, coil in _ARM_PAIRS]

    assert max(arm_contact_xs) - min(arm_contact_xs) < 0.5
    assert arm_contact_xs[0] > trunk_x + 80.0
    assert max(arm_coil_xs) - min(arm_coil_xs) < 0.5
    assert arm_coil_xs[0] > arm_contact_xs[0] + 100.0
    for row_idx, (bit, coil) in enumerate(_ARM_PAIRS):
        expected_y = trunk_y + row_idx * 48.0
        assert abs(texts[bit][1] - expected_y) < 0.5
        assert abs(texts[coil][1] - expected_y) < 0.5

    node_ids = [el.attrib["data-sim-node-id"] for el in root.iter() if "data-sim-node-id" in el.attrib]
    assert len(node_ids) == 9


def test_ld2_flat_multi_assign_fanout_renders_parallel_arms() -> None:
    _assert_fanout_layout(render_nwl_svg(_fanout_pou(ld2_flat=True)))


def test_nwl_branch_var_fanout_renders_parallel_arms() -> None:
    _assert_fanout_layout(render_nwl_svg(_fanout_pou(ld2_flat=False)))


def test_ld_execute_box_renders_en_eno_and_bottom_padding() -> None:
    snippet = "_Port1INPUTData.MeasureValue :=\n\t(TO_LREAL(_TempWORD)/16384.0)*110;"
    net = {
        "index": 6,
        "title": "",
        "out_commented": False,
        "contacts": [],
        "coils": [],
        "fb_calls": [],
        "operations": [
            {
                "box_type": "EXECUTE",
                "call_type": "Execute",
                "instance": "",
                "en": False,
                "eno": False,
                "inputs": {},
                "outputs": {},
                "st_snippet": snippet,
            }
        ],
        "parallel_branches": [],
    }
    pou = PouInfo(name="p.Port00", pou_type="program", language="LD", nwl={"mode": "LD", "network_details": [net]})
    root = ET.fromstring(render_nwl_svg(pou))
    group = next(el for el in root.iter() if el.attrib.get("data-sim-tag") == "nwl.operation.EXECUTE")
    labels = [el.text or "" for el in group.iter(SVG_TEXT)]
    assert "EN" in labels and "ENO" in labels
    assert not any("\t" in lbl for lbl in labels)

    outer_rect = next(el for el in group.iter(SVG_RECT))
    box_bottom = float(outer_rect.attrib["y"]) + float(outer_rect.attrib["height"])
    last_text_y = max(float(el.attrib["y"]) for el in group.iter(SVG_TEXT))
    assert box_bottom - last_text_y >= 10.0


def test_ld_combined_svg_aligns_right_power_rails_across_networks() -> None:
    n1 = {
        "index": 1,
        "title": "",
        "out_commented": False,
        "contacts": [{"operand": "xRun", "kind": "NO", "type": "BOOL"}],
        "coils": [{"operand": "yLamp", "kind": "OUT", "type": "BOOL"}],
        "fb_calls": [],
        "operations": [],
        "parallel_branches": [],
    }
    n2 = {
        "index": 2,
        "title": "",
        "out_commented": False,
        "contacts": [
            {"operand": "Glob_Var.rDoorOpen", "kind": "NO", "type": "BOOL", "order": 0},
            {"operand": "ton_1.Q", "kind": "NO", "type": "BOOL", "order": 3},
            {"operand": "Glob_Var.rDoorOpen", "kind": "NO", "type": "BOOL", "order": 4},
        ],
        "coils": [{"operand": "Glob_Var.bSignal", "kind": "OUT", "type": "BOOL"}],
        "fb_calls": [
            {
                "box_type": "TON",
                "instance": "TON_1",
                "inputs": {"IN": "Glob_Var.rDoorOpen", "PT": "Glob_Var.timDoorOpenThreshold"},
                "outputs": {},
                "output_pins": ["Q"],
                "order": 1,
            },
            {
                "box_type": "blink",
                "instance": "BLINK_0",
                "inputs": {"ENABLE": "TON_1", "TIMELOW": "timSignalTime", "TIMEHIGH": "timSignalTime"},
                "outputs": {},
                "output_pins": ["OUT"],
                "order": 2,
            },
        ],
        "operations": [],
        "parallel_branches": [],
    }
    pou = PouInfo(name="Signals", pou_type="program", language="LD", nwl={"mode": "Ld", "network_details": [n1, n2]})
    root = ET.fromstring(render_nwl_svg(pou))
    right_rails = [
        float(el.attrib["x1"])
        for el in root.iter(SVG_LINE)
        if el.attrib.get("stroke-width") == "2.5"
        and el.attrib.get("x1") == el.attrib.get("x2")
        and float(el.attrib["x1"]) > 100.0
    ]
    assert len(right_rails) == 2
    assert abs(right_rails[0] - right_rails[1]) < 0.5
    assert right_rails[0] > 1000.0


def test_ld2_non_en_pin_subrung_does_not_leak_onto_en_rail_and_preserves_output_pins() -> None:
    model = {
        "$type": "LadderDataModel",
        "Networks": [
            {
                "Id": "n1",
                "Sequence": {
                    "Elements": [
                        {
                            "$type": "BoxElement",
                            "Id": "b1",
                            "BlockType": "TON",
                            "CallType": "FunctionBlock",
                            "Instance": "TONs[0]",
                            "En": True,
                            "Eno": True,
                            "Inputs": [
                                {
                                    "Pin": {"Name": "IN"},
                                    "Sequence": {
                                        "Elements": [
                                            {
                                                "$type": "ContactElement",
                                                "Id": "c1",
                                                "Operand": {
                                                    "Expression": "TONs[1].Q",
                                                    "Modifier": {"Negated": True},
                                                },
                                            }
                                        ]
                                    },
                                },
                                {
                                    "Pin": {"Name": "PT"},
                                    "Sequence": {"Elements": [{"Expression": "T#1s"}]},
                                },
                            ],
                            "Outputs": [
                                {"Pin": {"Name": "Q"}},
                                {"Pin": {"Name": "ET"}},
                            ],
                        }
                    ]
                },
            }
        ],
    }
    nwl = summarize_ld2({"ModelJson": json.dumps(model)})
    net = nwl["network_details"][0]
    assert net["contacts"] == []
    fb = net["fb_calls"][0]
    assert fb["inputs"] == {"IN": "NOT TONs[1].Q", "PT": "T#1s"}
    assert fb["output_pins"] == ["Q", "ET"]

    pou = PouInfo(name="p.Unity", pou_type="action", language="LD", nwl=nwl)
    root = ET.fromstring(render_nwl_svg(pou))
    tags = [el.attrib.get("data-sim-tag", "") for el in root.iter()]
    assert not any(t.startswith("nwl.contact.") for t in tags)
    labels = [el.text or "" for el in root.iter(SVG_TEXT)]
    for expected in ("EN", "IN", "PT", "ENO", "Q", "ET", "NOT TONs[1].Q", "T#1s"):
        assert expected in labels


def test_ld2_box_without_en_keeps_first_pin_contact_on_main_rail() -> None:
    model = {
        "$type": "LadderDataModel",
        "Networks": [
            {
                "Id": "n1",
                "Sequence": {
                    "Elements": [
                        {
                            "$type": "BoxElement",
                            "Id": "b1",
                            "BlockType": "TON",
                            "CallType": "FunctionBlock",
                            "Instance": "TON_0",
                            "En": False,
                            "Eno": False,
                            "Inputs": [
                                {
                                    "Pin": {"Name": "IN"},
                                    "Sequence": {
                                        "Elements": [
                                            {
                                                "$type": "ContactElement",
                                                "Id": "c1",
                                                "Operand": {"Expression": "xRun"},
                                            }
                                        ]
                                    },
                                },
                                {
                                    "Pin": {"Name": "PT"},
                                    "Sequence": {"Elements": [{"Expression": "T#1s"}]},
                                },
                            ],
                            "Outputs": [{"Pin": {"Name": "Q"}}],
                        }
                    ]
                },
            }
        ],
    }
    nwl = summarize_ld2({"ModelJson": json.dumps(model)})
    assert [c["operand"] for c in nwl["network_details"][0]["contacts"]] == ["xRun"]
