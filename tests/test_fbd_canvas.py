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
    import re

    for match in re.finditer(r"var\(([^)]*)\)", svg):
        assert re.search(r"#[0-9A-Fa-f]{3,8}", match.group(1)), match.group(0)
    assert "var(--svg-canvas," in svg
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
    assert any("multi-write" in t for t in texts)
    assert any("high_fanout" in t or "high-fanout" in t for t in texts)
    assert any("N1, N2" in t for t in texts)
    nets_seen = {el.attrib["data-net"] for el in root.iter() if "data-net" in el.attrib}
    assert {"Shared", "Fan"} <= nets_seen
    assert any(t in {"OutA := InA;", "IF InB THEN"} for t in texts)
    assert len([e for e in root.iter(f"{SVG}path") if e.attrib.get("data-net")]) >= 1


def test_ports_spaced_and_adjacent_wires_use_direct_gutter() -> None:
    pou = _pou(
        _net(1, "Source", [
            _assign("Mid1", _gate("&", _op("Start"), _op("Enable"))),
            _assign("Skip", _gate("&", _op("Start"), _op("Bypass"))),
        ]),
        _net(2, "Middle", [_assign("Mid2", _gate("&", _op("Mid1"), _op("Local")))]),
        _net(3, "Sink", [_assign("Out", _gate("|", _op("Skip"), _op("Mid2")))]),
    )
    layout = layout_fbd_flow_canvas(build_fbd_flow_graph(pou))
    middle = next(n for n in layout["nodes"] if n["net_idx"] == 2)
    in_ports = sorted(p["y"] for p in layout["ports"] if p["net_idx"] == 2 and p["side"] == "in")
    assert len(in_ports) == 2
    top, body = middle["y"] + 22.0, middle["h"] - 22.0
    assert abs(in_ports[0] - (top + body / 3.0)) <= 0.2
    assert abs(in_ports[1] - (top + 2.0 * body / 3.0)) <= 0.2
    assert len(layout["ports"]) > len(layout["wires"])
    wires_by_sig = {w["signal"]: w for w in layout["wires"]}
    assert len(wires_by_sig["Mid1"]["points"]) == 4
    assert len(wires_by_sig["Mid2"]["points"]) == 4
    assert len(wires_by_sig["Skip"]["points"]) == 6
    node_top = min(n["y"] for n in layout["nodes"])
    assert min(p[1] for p in wires_by_sig["Mid1"]["points"]) >= node_top
    assert min(p[1] for p in wires_by_sig["Skip"]["points"]) < node_top
    svg = render_fbd_flow_svg(pou)
    root = ET.fromstring(svg)
    ports = [c for c in root.iter(f"{SVG}circle") if c.attrib.get("class") == "fbd-port"]
    assert len(ports) == len(layout["ports"])
    assert all(c.attrib.get("r") == "2.5" for c in ports)


def test_execute_card_wraps_reads_writes_within_card_bounds() -> None:
    long_line = "IF A_LONG_CONDITION_NAME AND AnotherCondition THEN ResultValue := OperandValue + OffsetValue; END_IF"
    reads = [f"InputSignalNumber{i:02d}" for i in range(14)]
    writes = [f"OutputSignalNumber{i:02d}" for i in range(10)]
    snippet = "\n".join([long_line, long_line])
    # EXECUTE parser extracts reads/writes from assignments; include extra names in the source text.
    snippet += "\n" + "\n".join(f"{w} := {r};" for r, w in zip(reads, writes, strict=False))
    layout = layout_fbd_flow_canvas(build_fbd_flow_graph(_pou(_net(1, "LongExec", [_exec(snippet)]))))
    node = next(n for n in layout["nodes"] if n["kind"] == "execute")
    assert node["w"] >= min(660.0, max(len(s) for s in node["st_lines"]) * 6.3 + 32.0)
    assert any(line.startswith("Reads:") for line in node["footer_lines"])
    assert any(line.startswith("Writes:") for line in node["footer_lines"])
    assert len(node["footer_lines"]) >= 4
    limit = (node["w"] - 20.0) / 5.5
    assert all(len(line) <= limit for line in node["footer_lines"])
    assert node["h"] >= 22.0 + 12.0 + len(node["st_lines"]) * 15.0 + len(node["footer_lines"]) * 13.0
    root = ET.fromstring(render_fbd_flow_svg(_pou(_net(1, "LongExec", [_exec(snippet)]))))
    text_values = _texts(ET.tostring(root, encoding="unicode"))
    assert any(t.startswith("Reads:") for t in text_values)
    assert any(t.startswith("Writes:") for t in text_values)


def test_flag_pill_and_writer_card_tags_include_provenance() -> None:
    pou = _pou(
        _net(1, "WriteA", [
            _assign("Shared", _gate("&", _op("A"), _op("B"))),
            _assign("Link", _gate("&", _op("Start"), _op("Enable"))),
        ]),
        _net(2, "WriteB", [
            _assign("Shared", _gate("&", _op("C"), _op("D"))),
            _assign("Out", _gate("&", _op("Link"), _op("Run"))),
        ]),
    )
    graph = build_fbd_flow_graph(pou)
    layout = layout_fbd_flow_canvas(graph)
    flag_pills = [p for p in layout["signal_flags"] if p["signal"] == "Shared"]
    assert flag_pills and flag_pills[0]["label"] == "Shared [multi-write: N1, N2]"
    for idx in (1, 2):
        node = next(n for n in layout["nodes"] if n["net_idx"] == idx)
        assert any(r["kind"] == "flag" and r["text"] == "Shared [multi-write]" for r in node["rows"])
    root = ET.fromstring(render_fbd_flow_svg(pou))
    texts = _texts(ET.tostring(root, encoding="unicode"))
    assert "Shared [multi-write: N1, N2]" in texts
    assert texts.count("Shared [multi-write]") >= 2


def test_collapsed_alias_renders_only_final_output_pill() -> None:
    pou = _pou(
        _net(1, "Source", [_assign("Mid", _gate("&", _op("Start"), _op("Enable")))]),
        _net(2, "Use", [_assign("Out", _gate("&", _op("Mid"), _op("Run")))]),
        _net(3, "Alias", [_assign("qOut", _op("Out"))]),
    )
    svg = render_fbd_flow_svg(pou)
    root = ET.fromstring(svg)
    outputs = [g.attrib.get("data-net") for g in root.iter(f"{SVG}g")
               if "fbd-pill-output" in g.attrib.get("class", "")]
    assert outputs == ["qOut"]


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
