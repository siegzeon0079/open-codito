"""Focused tests for ST control-flow graphs and CASE state-machine SVG."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_co3.render import render_st_cfg_svg
from open_co3.st import build_st_cfg

SVG = "{http://www.w3.org/2000/svg}"


def _pou(name: str, code: str) -> dict:
    return {"name": name, "language": "ST", "st_code": code}


def _texts(svg: str) -> list[str]:
    return [el.text or "" for el in ET.fromstring(svg).iter(f"{SVG}text")]


def _assert_svg_contract(svg: str, *, cls: str = "logic-svg st-cfg-svg") -> ET.Element:
    import re

    for match in re.finditer(r"var\(([^)]*)\)", svg):
        assert re.search(r"#[0-9A-Fa-f]{3,8}", match.group(1)), match.group(0)
    root = ET.fromstring(svg)
    assert root.tag == f"{SVG}svg"
    assert root.attrib["class"] == cls
    assert root.attrib["xmlns"] == "http://www.w3.org/2000/svg" if "xmlns" in root.attrib else True
    width, height = int(root.attrib["width"]), int(root.attrib["height"])
    assert width > 0 and height > 0
    assert root.attrib["viewBox"] == f"0 0 {width} {height}"
    assert svg.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    assert 'xmlns="http://www.w3.org/2000/svg"' in svg
    return root


def test_case_state_machine_extracts_states_transitions_and_renders() -> None:
    code = (
        "CASE state OF\n"
        "0:\n"
        "    init := TRUE;\n"
        "    state := 10;\n"
        "10:\n"
        "    IF cond THEN\n"
        "        state := 20;\n"
        "    END_IF;\n"
        "    out := 1;\n"
        "20:\n"
        "    state := 0;\n"
        "END_CASE;"
    )
    cfg = build_st_cfg(_pou("StateMachine", code))
    assert cfg["pou_name"] == "StateMachine"
    assert cfg["mode"] == "state_machine"
    assert len(cfg["state_machines"]) == 1
    sm = cfg["state_machines"][0]
    assert sm["selector"] == "state"
    assert [s["id"] for s in sm["states"]] == ["0", "10", "20"]
    by_id = {s["id"]: s for s in sm["states"]}
    assert "init := TRUE" in by_id["0"]["actions"]
    assert not any("state :=" in line for line in by_id["0"]["actions"])
    assert by_id["10"]["actions"] == ["out := 1"]
    assert sm["transitions"] == [
        {"src": "0", "dst": "10", "guard": ""},
        {"src": "10", "dst": "20", "guard": "cond"},
        {"src": "20", "dst": "0", "guard": ""},
    ]
    svg = render_st_cfg_svg(_pou("StateMachine", code))
    root = _assert_svg_contract(svg)
    texts = _texts(svg)
    assert "CASE state OF" in texts and "cond" in texts
    polygons = list(root.iter(f"{SVG}polygon"))
    assert len(polygons) >= 3
    assert not list(root.iter(f"{SVG}marker"))
    assert any("stroke-dasharray" not in el.attrib for el in root.iter(f"{SVG}polyline"))


def test_flowchart_if_elsif_loops_return_render_and_back_edges() -> None:
    code = (
        "IF a THEN\n"
        "    x := 1;\n"
        "ELSIF b THEN\n"
        "    x := 2;\n"
        "ELSE\n"
        "    x := 3;\n"
        "END_IF;\n"
        "FOR i := 1 TO 3 DO\n"
        "    total := total + i;\n"
        "END_FOR;\n"
        "WHILE run DO\n"
        "    count := count + 1;\n"
        "END_WHILE;\n"
        "RETURN;"
    )
    cfg = build_st_cfg(_pou("FlowPou", code))
    assert cfg["mode"] == "flowchart"
    kinds = {n["kind"] for n in cfg["nodes"]}
    assert {"start", "end", "action", "decision", "loop", "return"} <= kinds
    decisions = [n for n in cfg["nodes"] if n["kind"] == "decision"]
    assert [d["cond"] for d in decisions] == ["a", "b"]
    back_edges = [e for e in cfg["edges"] if e.get("back_edge")]
    assert len(back_edges) == 2
    assert all(e["dst"] in {n["id"] for n in cfg["nodes"] if n["kind"] == "loop"} for e in back_edges)
    svg = render_st_cfg_svg(_pou("FlowPou", code))
    root = _assert_svg_contract(svg)
    texts = _texts(svg)
    assert "START" in texts and "END" in texts and "RETURN" in texts
    assert any(t.startswith("IF a") for t in texts) and any(t.startswith("IF b") for t in texts)
    assert any(t.startswith("FOR i := 1 TO 3") for t in texts)
    assert any(t.startswith("WHILE run") for t in texts)
    assert "T" in texts and "F" in texts
    assert 'stroke-dasharray="5 4"' in svg
    assert len(list(root.iter(f"{SVG}polygon"))) >= 2


def test_empty_st_body_renders_clean_placeholder() -> None:
    pou = _pou("EmptyPou", "(* only a comment *)\n// nothing")
    cfg = build_st_cfg(pou)
    assert cfg == {
        "pou_name": "EmptyPou", "mode": "empty", "state_machines": [], "nodes": [], "edges": [],
    }
    svg = render_st_cfg_svg(pou)
    _assert_svg_contract(svg)
    texts = _texts(svg)
    assert any("No ST statements" in t for t in texts)


def test_fmt_expr_precedence_no_redundant_parens() -> None:
    from open_co3.st.parser import parse_st
    from open_co3.st.to_fbd_tree import _fmt_expr

    def fmt(expr_src: str) -> str:
        stmt = parse_st(f"x := {expr_src};")[0]
        return _fmt_expr(stmt["expr"])

    assert fmt("Enable OR Disable OR Alarm_Reset") == "Enable OR Disable OR Alarm_Reset"
    assert fmt("a AND b AND c") == "a AND b AND c"
    assert fmt("a + b + c") == "a + b + c"
    assert fmt("a * b * c") == "a * b * c"
    assert fmt("(a OR b) AND c") == "(a OR b) AND c"
    assert fmt("a OR b AND c") == "a OR b AND c"
    assert fmt("a - (b - c)") == "a - (b - c)"
    assert fmt("a - b - c") == "a - b - c"
    assert fmt("a / (b * c)") == "a / (b * c)"
    assert fmt("NOT a AND b") == "NOT a AND b"
    assert fmt("NOT (a OR b)") == "NOT (a OR b)"
