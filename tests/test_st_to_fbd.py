"""Focused tests for ST AST lowering into FBD trees and flow SVG."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_co3.render import render_fbd_flow_svg
from open_co3.st import lower_st_to_networks, st_pou_to_flow_pou

SVG = "{http://www.w3.org/2000/svg}"


def _op(name: str, *, negated: bool = False) -> dict:
    return {"kind": "operand", "name": name, "negated": negated, "edge": ""}


def _pou(name: str, code: str, **extra: object) -> dict:
    return {"name": name, "language": "ST", "st_code": code, **extra}


def test_boolean_expression_lowers_to_nested_gates_and_renders() -> None:
    code = "y := (a AND NOT b) OR c;"
    nets = lower_st_to_networks(code)
    assert len(nets) == 1
    node = nets[0]["fbd_tree"][0]
    assert node["kind"] == "assign" and node["target"] == "y"
    expr = node["input"]
    assert expr == {
        "kind": "gate",
        "op": ">=1",
        "negated": False,
        "inputs": [
            {"kind": "gate", "op": "&", "negated": False, "inputs": [_op("a"), _op("b", negated=True)]},
            _op("c"),
        ],
    }
    svg = render_fbd_flow_svg(_pou("BoolFlow", code))
    root = ET.fromstring(svg)
    assert root.tag == f"{SVG}svg"
    assert root.attrib["class"] == "logic-svg fbd-flow-svg"
    texts = [el.text or "" for el in root.iter(f"{SVG}text")]
    assert "&" in texts and ">=1" in texts and "y" in texts


def test_fb_call_with_var_type_has_instance_and_output_wiring() -> None:
    code = "ton1(IN := start, PT := T#2S, Q => done);\nlamp := done AND ready;"
    nets = lower_st_to_networks(code, var_types={"ton1": "TON"})
    box = nets[0]["fbd_tree"][0]
    assert box["kind"] == "box" and box["name"] == "TON" and box["instance"] == "ton1"
    assert [(p["pin"], p["node"]["name"]) for p in box["inputs"]] == [
        ("IN", "start"), ("PT", "T#2S"),
    ]
    assert box["outputs"] == [{"pin": "Q", "target": "done", "negated": False}]
    pou = _pou("TimerFlow", code, variables=[{"name": "ton1", "data_type": "TON"}])
    flow = st_pou_to_flow_pou(pou)
    assert flow["nwl"]["network_details"][0]["fbd_tree"][0]["name"] == "TON"
    root = ET.fromstring(render_fbd_flow_svg(pou))
    nets_seen = {el.attrib.get("data-net") for el in root.iter() if "data-net" in el.attrib}
    assert "done" in nets_seen


def test_simple_if_assigns_lower_to_set_reset_and_move() -> None:
    set_net = lower_st_to_networks("IF run THEN latch := TRUE; END_IF;")[0]["fbd_tree"][0]
    assert set_net["kind"] == "assign" and set_net["op"] == "S"
    assert set_net["target"] == "latch" and set_net["input"] == _op("run")
    reset_net = lower_st_to_networks("IF run THEN latch := FALSE; END_IF;")[0]["fbd_tree"][0]
    assert reset_net["op"] == "R"
    move = lower_st_to_networks("IF en THEN out := val; END_IF;")[0]["fbd_tree"][0]
    assert move["kind"] == "box" and move["name"] == "MOVE"
    assert move["en_input"] == _op("en")
    assert move["outputs"] == [{"pin": "OUT", "target": "out", "negated": False}]
    assert any(p["pin"] == "EN" and p["node"] == _op("en") for p in move["inputs"])
    assert any(p["pin"] == "IN" and p["node"] == _op("val") for p in move["inputs"])
    call = lower_st_to_networks("IF run THEN ton1(IN := start); END_IF;")[0]["fbd_tree"][0]
    assert call["kind"] == "box" and call["en_input"] == _op("run")
    assert call["inputs"][0]["pin"] == "EN"


def test_case_and_for_render_as_execute_blocks_strict_xml() -> None:
    code = (
        "CASE sel OF\n"
        "1: y := 2;\n"
        "ELSE y := 3;\n"
        "END_CASE;\n"
        "FOR i := 1 TO 10 DO\n"
        "total := total + i;\n"
        "END_FOR;"
    )
    nets = lower_st_to_networks(code)
    assert [n["fbd_tree"][0]["name"] for n in nets] == ["EXECUTE", "EXECUTE"]
    case_box, for_box = nets[0]["fbd_tree"][0], nets[1]["fbd_tree"][0]
    assert case_box["call_type"] == "None" and for_box["call_type"] == "None"
    assert "CASE sel OF" in case_box["st_snippet"] and "END_CASE;" in case_box["st_snippet"]
    assert "FOR i := 1 TO 10 DO" in for_box["st_snippet"]
    svg = render_fbd_flow_svg(_pou("ExecuteFlow", code))
    root = ET.fromstring(svg)
    assert root.tag == f"{SVG}svg"
    texts = [el.text or "" for el in root.iter(f"{SVG}text")]
    assert "EXECUTE (ST)" in texts
    assert any("CASE sel OF" in t for t in texts) and any("END_FOR;" in t for t in texts)
