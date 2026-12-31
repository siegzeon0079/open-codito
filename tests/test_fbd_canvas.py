"""Tests for the 2D FBD signal-flow canvas layout and strict-XML renderer."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_co3.ir.fbd_flow import build_fbd_flow_graph
from open_co3.render import render_fbd_flow_svg
from open_co3.render.svg_fbd_canvas_layout import layout_fbd_flow_canvas

SVG = "{http://www.w3.org/2000/svg}"


def _op(name: str, *, negated: bool = False) -> dict:
    return {"kind": "operand", "name": name, "negated": negated, "edge": ""}


def _gate(op: str, *inputs: dict) -> dict:
    return {"kind": "gate", "op": op, "inputs": list(inputs), "negated": False}


def _assign(target: str, inp: dict) -> dict:
    return {"kind": "assign", "target": target, "op": "", "negated": False, "edge": "", "input": inp}


def _exec(snippet: str) -> dict:
    return {
        "kind": "box", "name": "EXECUTE", "instance": "", "call_type": "None", "en": True, "eno": True,
        "inputs": [], "outputs": [], "eno_targets": [], "st_snippet": snippet,
    }


def _net(idx: int, title: str, tree: list[dict]) -> dict:
    return {"index": idx, "title": title, "fbd_tree": tree}


def _pou(*nets: dict) -> dict:
    return {"name": "CanvasPou", "nwl": {"network_details": list(nets)}}


def _texts(svg: str) -> list[str]:
    return [el.text or "" for el in ET.fromstring(svg).iter(f"{SVG}text")]


def test_wired_chain_renders_strict_xml_flow_canvas() -> None:
    svg = render_fbd_flow_svg(_pou(
        _net(1, "One", [_assign("Mid1", _gate("&", _op("Start"), _op("Enable")))]),
        _net(2, "Two", [_assign("Mid2", _gate(">=1", _op("Mid1"), _op("Bypass")))]),
        _net(3, "Three", [_assign("Out", _gate("&", _op("Mid2"), _op("Run")))]),
    ))
    root = ET.fromstring(svg)
    assert root.tag == f"{SVG}svg"
    assert root.attrib["class"] == "logic-svg fbd-flow-svg"
    width, height = int(root.attrib["width"]), int(root.attrib["height"])
    assert width > 0 and height > 0
    assert root.attrib["viewBox"] == f"0 0 {width} {height}"
    assert sum(1 for el in root.iter(f"{SVG}svg")) == 1
    assert "var(--" not in svg
    paths = [el for el in root.iter(f"{SVG}path") if "data-net" in el.attrib]
    assert len(paths) >= 2
    assert {"Mid1", "Mid2"} <= {p.attrib["data-net"] for p in paths}
    for path in paths:
        assert path.attrib.get("fill") == "none"
        assert path.attrib["d"].startswith("M ")
        assert " L " in path.attrib["d"]
    pills = [el.attrib["data-net"] for el in root.iter(f"{SVG}g")
             if "fbd-pill" in el.attrib.get("class", "")]
    assert "Start" in pills and "Out" in pills and "Run" in pills
    texts = _texts(svg)
    assert "Signal Flow" in texts and "N1" in texts and "N3" in texts


def test_signal_flags_standalone_grid_and_execute_band_render() -> None:
    nets = [
        _net(1, "Producer", [
            _assign("Mid", _gate("&", _op("A"), _op("B"))),
            _assign("Shared", _gate("&", _op("C"), _op("D"))),
        ]),
        _net(2, "Consumer", [
            _assign("Out", _gate("&", _op("Mid"), _op("E"))),
            _assign("Shared", _gate("&", _op("F"), _op("G"))),
        ]),
        _net(3, "FanOut", [_assign("Fan", _gate("&", _op("Start"), _op("Enable")))]),
    ]
    for i in range(5):
        nets.append(_net(4 + i, f"Reader{i}", [
            _assign(f"Y{i}", _gate("&", _op("Fan"), _op(f"Cond{i}")))
        ]))
    nets.extend([
        _net(10, "ExecA", [_exec("OutA := InA;")]),
        _net(11, "ExecB", [_exec("IF InB THEN\n    OutB := InB;\nEND_IF")]),
    ])
    pou = _pou(*nets)
    graph = build_fbd_flow_graph(pou, max_wire_fanout=4)
    layout = layout_fbd_flow_canvas(graph)
    assert {b["title"] for b in layout["bands"]} == {"Signal Flow", "Standalone Networks", "EXECUTE (ST)"}
    standalone = [n for n in layout["nodes"] if n["kind"] == "standalone"]
    assert len(standalone) == 6 and len({n["x"] for n in standalone}) == 2
    execute = [n for n in layout["nodes"] if n["kind"] == "execute"]
    assert len(execute) == 2 and len({n["x"] for n in execute}) == 2
    svg = render_fbd_flow_svg(pou, max_wire_fanout=4)
    root = ET.fromstring(svg)
    texts = _texts(svg)
    assert "Standalone Networks" in texts and "EXECUTE (ST)" in texts
    assert any("multi_write" in t for t in texts)
    assert any("high_fanout" in t for t in texts)
    nets_seen = {el.attrib["data-net"] for el in root.iter() if "data-net" in el.attrib}
    assert {"Shared", "Fan"} <= nets_seen
    assert any(t in {"OutA := InA;", "IF InB THEN"} for t in texts)
    assert len([e for e in root.iter(f"{SVG}path") if e.attrib.get("data-net")]) >= 1


def test_legacy_pou_without_fbd_tree_falls_back_cleanly() -> None:
    legacy = {
        "name": "LegacyFbd",
        "language": "FBD",
        "nwl": {"mode": "Fbd", "network_details": [{
            "index": 1, "title": "Legacy", "out_commented": False,
            "contacts": [{"operand": "Start", "kind": "NO", "type": "BOOL"}],
            "coils": [{"operand": "Lamp", "kind": "OUT", "type": "BOOL"}],
            "fb_calls": [], "operations": [],
        }]},
    }
    svg = render_fbd_flow_svg(legacy)
    root = ET.fromstring(svg)
    assert root.tag == f"{SVG}svg"
    assert "logic-svg" in root.attrib.get("class", "")
    assert "fbd-svg" in root.attrib.get("class", "")
    texts = _texts(svg)
    assert "Start" in texts and "Lamp" in texts
    empty = render_fbd_flow_svg({"name": "Empty", "nwl": {"network_details": []}})
    assert ET.fromstring(empty).tag == f"{SVG}svg"
