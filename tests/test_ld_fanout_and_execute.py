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
        targets.append(
            {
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
            }
        )
    fbd_tree = (
        targets
        if ld2_flat
        else [
            {
                "kind": "branch",
                "var_id": 0,
                "input": {"kind": "operand", "name": "_IOPortOK[0]", "negated": False, "edge": ""},
                "targets": targets,
            }
        ]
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
    texts = {el.text: (float(el.attrib["x"]), float(el.attrib["y"])) for el in root.iter(SVG_TEXT) if el.text}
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


def _box_rects(root: ET.Element) -> list[tuple[float, float, float, float]]:
    out: list[tuple[float, float, float, float]] = []
    for el in root.iter(SVG_RECT):
        if el.attrib.get("stroke-width") == "1.5":
            x, y = float(el.attrib["x"]), float(el.attrib["y"])
            out.append((x, y, x + float(el.attrib["width"]), y + float(el.attrib["height"])))
    return out


def _assert_no_box_overlap(rects: list[tuple[float, float, float, float]]) -> None:
    for i, a in enumerate(rects):
        for b in rects[i + 1 :]:
            assert not (a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]), f"Overlap: {a} vs {b}"


def test_nwl_box_chain_fanout_stacks_arms_without_overlap() -> None:
    """Box trunk fanning out to parallel box chains stacks arms vertically with zero overlap."""
    net = {
        "index": 6,
        "title": "State 12",
        "out_commented": False,
        "branch_defs": {34: "(State = 12)"},
        "contacts": [{"operand": "CmdOn.Q", "kind": "NO", "type": "BOOL"}],
        "coils": [],
        "fb_calls": [],
        "operations": [
            {
                "box_type": "EQ",
                "instance": "",
                "en": True,
                "eno": False,
                "inputs": {"IN1": "State", "IN2": "12"},
                "outputs": {},
            },
            {
                "box_type": "MOVE",
                "instance": "",
                "en": True,
                "eno": True,
                "inputs": {"IN": "16#4856"},
                "outputs": {"OUT": "Out[9]"},
            },
            {
                "box_type": "MOVE",
                "instance": "",
                "en": True,
                "eno": True,
                "inputs": {"IN": "13"},
                "outputs": {"OUT": "State"},
            },
        ],
        "parallel_branches": [{"mode": "FanOut", "input": "(State = 12)", "branches": ["arm1", "arm2"], "var_id": 34}],
        "fbd_tree": [
            {
                "kind": "branch",
                "var_id": 34,
                "input": {
                    "kind": "box",
                    "name": "EQ",
                    "instance": "",
                    "en": True,
                    "eno": False,
                    "inputs": [
                        {"pin": "EN", "node": None},
                        {"pin": "IN1", "node": {"kind": "operand", "name": "State"}},
                    ],
                    "outputs": [],
                },
                "targets": [
                    {
                        "kind": "box",
                        "name": "MOVE",
                        "instance": "",
                        "en": True,
                        "eno": True,
                        "inputs": [
                            {"pin": "EN", "node": {"kind": "branch_ref", "var_id": 34}},
                            {"pin": "IN", "node": {"kind": "operand", "name": "16#4856"}},
                        ],
                        "outputs": [{"pin": "OUT", "target": "Out[9]"}],
                    },
                    {
                        "kind": "box",
                        "name": "MOVE",
                        "instance": "",
                        "en": True,
                        "eno": True,
                        "inputs": [
                            {
                                "pin": "EN",
                                "node": {
                                    "kind": "gate",
                                    "op": "&",
                                    "negated": False,
                                    "inputs": [
                                        {"kind": "branch_ref", "var_id": 34},
                                        {"kind": "operand", "name": "CmdOn.Q", "negated": False},
                                    ],
                                },
                            },
                            {"pin": "IN", "node": {"kind": "operand", "name": "13"}},
                        ],
                        "outputs": [{"pin": "OUT", "target": "State"}],
                    },
                ],
            }
        ],
    }
    pou = PouInfo(name="Homing", pou_type="function_block", language="LD", nwl={"mode": "Ld", "network_details": [net]})
    svg = render_nwl_svg(pou)
    root = ET.fromstring(svg)
    assert not any((el.text or "").startswith("parallel:") for el in root.iter(SVG_TEXT))
    rects = _box_rects(root)
    assert len(rects) == 3
    _assert_no_box_overlap(rects)
    # Arm 2 MOVE sits cleanly below Arm 1 MOVE rather than chained horizontally.
    assert rects[2][1] > rects[1][3]


def test_nwl_nested_two_root_fanout_and_or_subbranch() -> None:
    """Nested 2-root NWL fan-out renders shared trunk once and stacks all 3 MOVE arms."""
    rtrig_ast = {
        "kind": "box",
        "name": "R_TRIG",
        "instance": "R_TRIG_0",
        "en": False,
        "eno": False,
        "inputs": [{"pin": "CLK", "node": {"kind": "operand", "name": "Start", "negated": False}}],
        "outputs": [{"pin": "Q", "target": ""}],
    }
    net = {
        "index": 4,
        "title": "Trigger",
        "out_commented": False,
        "branch_defs": {11: "R_TRIG_0:R_TRIG(CLK:=Start)", 12: "(B11 AND NOT Ready)"},
        "contacts": [
            {"operand": "Start", "kind": "NO", "type": "BOOL"},
            {"operand": "Ready", "kind": "NC", "type": "BOOL"},
            {"operand": "Ready", "kind": "NO", "type": "BOOL"},
        ],
        "coils": [],
        "fb_calls": [
            {
                "box_type": "R_TRIG",
                "instance": "R_TRIG_0",
                "en": False,
                "eno": False,
                "inputs": {"CLK": "Start"},
                "outputs": {},
            }
        ],
        "operations": [
            {
                "box_type": "MOVE",
                "instance": "",
                "en": True,
                "eno": True,
                "inputs": {"IN": "0"},
                "outputs": {"OUT": "Out[0]"},
            },
            {
                "box_type": "MOVE",
                "instance": "",
                "en": True,
                "eno": True,
                "inputs": {"IN": "11"},
                "outputs": {"OUT": "State"},
            },
            {
                "box_type": "MOVE",
                "instance": "",
                "en": True,
                "eno": True,
                "inputs": {"IN": "10"},
                "outputs": {"OUT": "State"},
            },
        ],
        "parallel_branches": [{"mode": "FanOut", "input": "R_TRIG_0", "branches": ["a", "b"], "var_id": 11}],
        "fbd_tree": [
            {
                "kind": "branch",
                "var_id": 12,
                "input": {
                    "kind": "gate",
                    "op": "&",
                    "negated": False,
                    "inputs": [
                        {"kind": "branch_ref", "var_id": 11},
                        {"kind": "operand", "name": "Ready", "negated": True},
                    ],
                },
                "targets": [
                    {
                        "kind": "box",
                        "name": "MOVE",
                        "instance": "",
                        "en": True,
                        "eno": True,
                        "inputs": [
                            {"pin": "EN", "node": {"kind": "branch_ref", "var_id": 12}},
                            {"pin": "IN", "node": {"kind": "operand", "name": "0"}},
                        ],
                        "outputs": [{"pin": "OUT", "target": "Out[0]"}],
                    },
                    {
                        "kind": "box",
                        "name": "MOVE",
                        "instance": "",
                        "en": True,
                        "eno": True,
                        "inputs": [
                            {"pin": "EN", "node": {"kind": "branch_ref", "var_id": 12}},
                            {"pin": "IN", "node": {"kind": "operand", "name": "11"}},
                        ],
                        "outputs": [{"pin": "OUT", "target": "State"}],
                    },
                ],
            },
            {
                "kind": "box",
                "name": "MOVE",
                "instance": "",
                "en": True,
                "eno": True,
                "inputs": [
                    {
                        "pin": "EN",
                        "node": {
                            "kind": "gate",
                            "op": "&",
                            "negated": False,
                            "inputs": [rtrig_ast, {"kind": "operand", "name": "Ready", "negated": False}],
                        },
                    },
                    {"pin": "IN", "node": {"kind": "operand", "name": "10"}},
                ],
                "outputs": [{"pin": "OUT", "target": "State"}],
            },
        ],
    }
    pou = PouInfo(name="Homing", pou_type="function_block", language="LD", nwl={"mode": "Ld", "network_details": [net]})
    root = ET.fromstring(render_nwl_svg(pou))
    rects = _box_rects(root)
    assert len(rects) == 4
    _assert_no_box_overlap(rects)
    # The 3 MOVE boxes occupy 3 distinct vertical rows.
    move_ys = sorted({round(r[1], 1) for r in rects[1:]})
    assert len(move_ys) == 3


def test_ld_box_only_rung_sorts_operations_before_fb_calls_by_order() -> None:
    """Rungs with zero contacts still sort operations and fb_calls by topological order."""
    net = {
        "index": 2,
        "title": "",
        "out_commented": False,
        "contacts": [],
        "coils": [],
        "fb_calls": [
            {
                "box_type": "TON",
                "instance": "Loc_CmdOFF_Timer",
                "en": False,
                "eno": False,
                "inputs": {"IN": "(Output[0] = 0)", "PT": "Loc_CmdOFF_Timer.PT"},
                "outputs": {"Q": "", "ET": ""},
                "order": 1,
            }
        ],
        "operations": [
            {
                "box_type": "EQ",
                "instance": "",
                "en": True,
                "eno": False,
                "inputs": {"EN": "RAIL", "IN1": "Output[0]", "IN2": "0"},
                "outputs": {},
                "order": 0,
            }
        ],
        "parallel_branches": [],
    }
    pou = PouInfo(name="Homing", pou_type="function_block", language="LD", nwl={"mode": "Ld", "network_details": [net]})
    root = ET.fromstring(render_nwl_svg(pou))
    xs = {el.text: float(el.attrib["x"]) for el in root.iter(SVG_TEXT) if el.text in ("EQ", "TON")}
    assert xs["EQ"] < xs["TON"]
    assert not any(el.text == "(Output[0] = 0)" for el in root.iter(SVG_TEXT))


def test_ld_single_root_or_of_boxes_stacks_vertically_into_coil() -> None:
    """Single-root assign with IEC >=1 OR of two EQ boxes stacks them vertically into the coil."""
    net = {
        "index": 34,
        "title": "",
        "out_commented": False,
        "contacts": [],
        "coils": [{"operand": "Error", "kind": "OUT", "type": "BOOL"}],
        "fb_calls": [],
        "operations": [
            {
                "box_type": "EQ",
                "instance": "",
                "en": True,
                "eno": False,
                "inputs": {"IN1": "State", "IN2": "10"},
                "outputs": {},
                "order": 0,
            },
            {
                "box_type": "EQ",
                "instance": "",
                "en": True,
                "eno": False,
                "inputs": {"IN1": "State", "IN2": "80"},
                "outputs": {},
                "order": 1,
            },
        ],
        "parallel_branches": [{"mode": "Sequential", "input": "RAIL", "branches": ["(State = 10)", "(State = 80)"]}],
        "fbd_tree": [
            {
                "kind": "assign",
                "target": "Error",
                "input": {
                    "kind": "gate",
                    "op": ">=1",
                    "negated": False,
                    "inputs": [
                        {
                            "kind": "box",
                            "name": "EQ",
                            "instance": "",
                            "en": True,
                            "eno": False,
                            "inputs": [
                                {"pin": "EN", "node": None},
                                {"pin": "IN1", "node": {"kind": "operand", "name": "State"}},
                                {"pin": "IN2", "node": {"kind": "operand", "name": "10"}},
                            ],
                            "outputs": [],
                        },
                        {
                            "kind": "box",
                            "name": "EQ",
                            "instance": "",
                            "en": True,
                            "eno": False,
                            "inputs": [
                                {"pin": "EN", "node": None},
                                {"pin": "IN1", "node": {"kind": "operand", "name": "State"}},
                                {"pin": "IN2", "node": {"kind": "operand", "name": "80"}},
                            ],
                            "outputs": [],
                        },
                    ],
                },
            }
        ],
    }
    pou = PouInfo(name="Homing", pou_type="function_block", language="LD", nwl={"mode": "Ld", "network_details": [net]})
    root = ET.fromstring(render_nwl_svg(pou))
    assert not any((el.text or "").startswith("parallel:") for el in root.iter(SVG_TEXT))
    rects = _box_rects(root)
    assert len(rects) == 2
    _assert_no_box_overlap(rects)
    assert abs(rects[0][0] - rects[1][0]) < 0.5
    assert rects[1][1] > rects[0][3]



def test_ld_nested_branchvar_and_inline_mid_rung_coil() -> None:
    """Multi-level BranchVars group iteratively into one tree, and mid-rung coils render inline before MOVE."""
    from open_co3.v3.guids import (
        NWL_TYPE_ASSIGN,
        NWL_TYPE_BOX,
        NWL_TYPE_BRANCH_VAR,
        NWL_TYPE_OPERAND,
        NWL_TYPE_OPERAND_REF,
    )
    from open_co3.v3.nwl import summarize

    def op(name: str, *, flags: int = 0, boolean: bool = True, lval: bool = False, oid: int = 1) -> dict:
        return {
            "_type": NWL_TYPE_OPERAND,
            "Operand": name,
            "Type": "BOOL" if boolean or lval else "INT",
            "Flags": {"Flags": flags},
            "LValue": lval,
            "Boolean": boolean,
            "IsInstance": False,
            "Id": oid,
        }

    def opref(name: str, *, flags: int = 0, boolean: bool = True, oid: int = 1) -> dict:
        return {"_type": NWL_TYPE_OPERAND_REF, "Operand": op(name, flags=flags, boolean=boolean, oid=oid), "Id": oid}

    def bdef(vid: int, inp: dict) -> dict:
        return {"_type": NWL_TYPE_BRANCH_VAR, "VarId": vid, "Input": inp, "Id": 900 + vid}

    def bref(vid: int) -> dict:
        return {"_type": NWL_TYPE_BRANCH_VAR, "VarId": vid, "Input": None, "Id": 950 + vid}

    def box(
        btype: str,
        ctype: str,
        ins: list[dict],
        *,
        in_names: list[str] = (),
        out_names: list[str] = (),
        out_items: list[dict | None] = (),
        en: bool = True,
        eno: bool = True,
        bid: int = 10,
    ) -> dict:
        return {
            "_type": NWL_TYPE_BOX,
            "BoxType": btype,
            "CallType": ctype,
            "Instance": {"Operand": None},
            "InputParam": {"Names": list(in_names)},
            "InputItems": ins,
            "OutputParam": {"Names": list(out_names)},
            "OutputItems": {"OutputItems": list(out_items)},
            "Flags": {"Flags": 0},
            "EN": en,
            "ENO": eno,
            "Id": bid,
        }

    eq_box = box(
        "EQ", "Eq",
        [opref("SeqRun", oid=1), opref("Step", boolean=False, oid=2), opref("1", boolean=False, oid=3)],
        in_names=["EN", "IN1", "IN2"], eno=False, bid=10,
    )
    move_a = box(
        "MOVE", "Move", [bref(2), opref("10", boolean=False, oid=11)],
        in_names=["EN", "IN"], out_names=["ENO", "OUT"],
        out_items=[None, op("OutX", boolean=False, lval=True, oid=12)], bid=20,
    )
    move_b = box(
        "MOVE", "Move", [bref(2), opref("20", boolean=False, oid=13)],
        in_names=["EN", "IN"], out_names=["ENO", "OUT"],
        out_items=[None, op("OutY", boolean=False, lval=True, oid=14)], bid=21,
    )
    mid_reset = {
        "_type": NWL_TYPE_ASSIGN,
        "OutputItems": {"OutputItems": [op("StepDone", flags=3, boolean=True, lval=True, oid=30)]},
        "Flags": {"Flags": 0},
        "RValue": box("AND", "And", [bref(1), opref("Ack", oid=31)], en=False, eno=False, bid=22),
    }
    move_next = box(
        "MOVE", "Move", [mid_reset, opref("2", boolean=False, oid=32)],
        in_names=["EN", "IN"], out_names=["ENO", "OUT"],
        out_items=[None, op("Step", boolean=False, lval=True, oid=33)], bid=23,
    )

    raw_net = {
        "Id": 7,
        "Label": "",
        "NetworkItems": [
            bdef(1, eq_box),
            bdef(2, box("AND", "And", [bref(1), opref("Ready", oid=40)], en=False, eno=False, bid=24)),
            move_a,
            move_b,
            move_next,
        ],
    }
    nwl = summarize({"DefaultViewMode": "Ld", "NetworkList": [raw_net]})
    net = nwl["network_details"][0]
    assert len(net["fbd_tree"]) == 1 and net["fbd_tree"][0]["kind"] == "branch"
    assert net["fbd_tree"][0]["var_id"] == 1

    pou = PouInfo(name="Seq", pou_type="program", language="LD", nwl=nwl)
    svg = render_nwl_svg(pou)
    assert "parallel:" not in svg
    root = ET.fromstring(svg)
    texts = [(el.text, float(el.attrib["x"]), float(el.attrib["y"])) for el in root.iter(SVG_TEXT) if el.text]
    reset_x, reset_y = next((x, y) for t, x, y in texts if t == "StepDone")
    ack_y = next(y for t, _, y in texts if t == "Ack")
    move_xs = [x for t, x, _ in texts if t == "MOVE"]
    assert len(move_xs) == 3
    assert any(mx > reset_x for mx in move_xs)
    assert reset_y > ack_y + 20.0
    assert "-tap" in svg and "-drop" in svg
