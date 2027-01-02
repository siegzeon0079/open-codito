"""FBD/LAD layout regressions: duplicate wired operands, false inter-box
bus wires, parallel-branch label stacking and long contact label clearance."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_co3.ir.models import PouInfo
from open_co3.render import render_nwl_networks

TEXT = "{http://www.w3.org/2000/svg}text"


def _fbd_card(contacts: list[dict], boxes: list[dict], coils: list[dict]) -> str:
    nwl = {"mode": "Fbd", "networks": 1, "network_details": [{
        "index": 1, "title": "", "out_commented": False,
        "contacts": contacts, "coils": coils, "fb_calls": boxes, "operations": [],
    }]}
    pou = PouInfo(name="LayPou", pou_type="program", language="FBD", nwl=nwl)
    return render_nwl_networks(pou)[0]["svg"]


def test_single_contact_ton_no_duplicate_operand_and_tap_above_wire() -> None:
    svg = _fbd_card(
        [{"operand": "xHigh", "kind": "NO", "type": "BOOL"}],
        [{"box_type": "TON", "call_type": "FunctionBlock", "instance": "fbDelay",
          "en": False, "eno": False, "inputs": {"IN": "xHigh", "PT": "T#500ms"},
          "outputs": {"Q": "xHighOk"}}],
        [{"operand": "xHighOk", "kind": "OUT", "type": "BOOL"}],
    )
    root = ET.fromstring(svg)
    texts = [el.text or "" for el in root.iter(TEXT)]
    assert texts.count("xHigh") == 1  # contact only; the wired IN0 operand is suppressed
    taps = [el for el in root.iter(TEXT) if el.attrib.get("data-sim-tag") == "xHighOk"]
    assert taps and all(float(el.attrib["y"]) < 60.0 for el in taps)  # above the ry=60 bus wire


def test_box_with_independent_in1_operand_is_not_falsely_wired() -> None:
    svg = _fbd_card(
        [{"operand": "xHigh", "kind": "NO", "type": "BOOL"}],
        [
            {"box_type": "TON", "call_type": "FunctionBlock", "instance": "fbDelay",
             "en": False, "eno": False, "inputs": {"IN": "xHigh", "PT": "T#500ms"},
             "outputs": {"Q": "xHighOk"}},
            {"box_type": "GT", "call_type": "Gt", "en": False, "eno": False,
             "inputs": {"IN1": "rLevel", "IN2": "rHighLimit"}, "outputs": {}},
        ],
        [],
    )
    root = ET.fromstring(svg)
    wires = [el for el in root.iter() if "data-sim-wire-id" in el.attrib]
    assert len(wires) == 1  # contact -> TON only; no false TON -> GT bus wire
    assert any((el.text or "") == "rLevel" for el in root.iter(TEXT))  # GT keeps its own operand


def test_lad_parallel_labels_stacked_and_long_contact_labels_clear() -> None:
    nwl = {"mode": "Ld", "networks": 1, "network_details": [{
        "index": 1, "title": "", "out_commented": False,
        "contacts": [{"operand": f"Input[0].{i}", "kind": "NO", "type": "BOOL"} for i in range(6)],
        "coils": [{"operand": "xOk", "kind": "OUT", "type": "BOOL"}],
        "fb_calls": [], "operations": [],
        "parallel_branches": [
            {"mode": "OR", "input": "RAIL", "branches": ["Input[0].0 AND xAuxA", "xAltA"]},
            {"mode": "OR", "input": "RAIL", "branches": ["Input[0].4 AND xAuxB", "xAltB"]},
        ],
    }]}
    pou = PouInfo(name="LadPou", pou_type="program", language="LD", nwl=nwl)
    root = ET.fromstring(render_nwl_networks(pou)[0]["svg"])
    ys = [el.attrib["y"] for el in root.iter(TEXT) if (el.text or "").startswith("parallel:")]
    assert len(ys) == 2 and len(set(ys)) == 2  # stacked, never overlapping
    labels = sorted(
        (float(el.attrib["x"]), el.text or "")
        for el in root.iter(TEXT)
        if (el.text or "").startswith("Input[0].")
    )
    spans = [(x - 3.5 * len(t), x + 3.5 * len(t)) for x, t in labels]
    assert all(spans[i][1] <= spans[i + 1][0] for i in range(len(spans) - 1))


def test_lad_ton_no_duplicate_operand_sharp_box_and_default_q() -> None:
    nwl = {"mode": "Ld", "networks": 1, "network_details": [{
        "index": 1, "title": "", "out_commented": False,
        "contacts": [{"operand": "xStart", "kind": "NO", "type": "BOOL"}],
        "coils": [{"operand": "xLamp", "kind": "OUT", "type": "BOOL"}],
        "fb_calls": [{"box_type": "TON", "call_type": "FunctionBlock", "instance": "fbTmr",
                      "en": False, "eno": False, "inputs": {"IN": "xStart", "PT": "T#2s"},
                      "outputs": {}}],
        "operations": [],
    }]}
    pou = PouInfo(name="LadTon", pou_type="program", language="LD", nwl=nwl)
    svg = render_nwl_networks(pou)[0]["svg"]
    assert 'rx="3"' not in svg
    assert 'rx="0"' in svg
    root = ET.fromstring(svg)
    texts = [el.text or "" for el in root.iter(TEXT)]
    assert texts.count("xStart") == 1
    assert "Q" in texts


def test_lad_edge_contacts_and_cfc_no_drift_color() -> None:
    import pathlib

    nwl = {"mode": "Ld", "networks": 1, "network_details": [{
        "index": 1, "title": "", "out_commented": False,
        "contacts": [
            {"operand": "xEdgeP", "kind": "P", "type": "BOOL"},
            {"operand": "xEdgeN", "kind": "N", "type": "BOOL"},
        ],
        "coils": [{"operand": "xOut", "kind": "OUT", "type": "BOOL"}],
        "fb_calls": [], "operations": [],
    }]}
    pou = PouInfo(name="LadEdge", pou_type="program", language="LD", nwl=nwl)
    root = ET.fromstring(render_nwl_networks(pou)[0]["svg"])
    texts = [el.text or "" for el in root.iter(TEXT)]
    assert "P" in texts and "N" in texts
    cfc_path = pathlib.Path(__file__).resolve().parents[1] / "src/open_co3/render/svg_cfc.py"
    cfc_src = cfc_path.read_text(encoding="utf-8")
    assert "#475569" not in cfc_src


def test_lad_simple_parallel_branch_renders_stacked_contacts() -> None:
    """Seal-in OR branch (xStart || xPump) AND xStop_NC renders as stacked parallel contacts."""
    nwl = {"mode": "Ld", "networks": 1, "network_details": [{
        "index": 1, "title": "", "out_commented": False,
        "contacts": [
            {"operand": "xStart", "kind": "NO", "type": "BOOL"},
            {"operand": "xPump", "kind": "NO", "type": "BOOL"},
            {"operand": "xStop_NC", "kind": "NO", "type": "BOOL"},
        ],
        "coils": [{"operand": "xPump", "kind": "OUT", "type": "BOOL"}],
        "fb_calls": [], "operations": [],
        "parallel_branches": [
            {"mode": "Sequential", "input": "RAIL", "branches": ["xStart", "xPump"]},
        ],
    }]}
    pou = PouInfo(name="LD_FB", pou_type="functionBlock", language="LD", nwl=nwl)
    svg = render_nwl_networks(pou)[0]["svg"]
    root = ET.fromstring(svg)
    assert not any((el.text or "").startswith("parallel:") for el in root.iter(TEXT))
    pos = {
        el.text: (float(el.attrib["x"]), float(el.attrib["y"]))
        for el in root.iter(TEXT)
        if el.text in ("xStart", "xStop_NC")
    }
    pump_pts = [
        (float(el.attrib["x"]), float(el.attrib["y"]))
        for el in root.iter(TEXT)
        if el.text == "xPump"
    ]
    # Leftmost xPump is the parallel seal-in contact; rightmost xPump is the coil
    pump_contact = min(pump_pts, key=lambda pt: pt[0])
    assert abs(pump_contact[0] - pos["xStart"][0]) < 0.5
    assert abs(pump_contact[1] - (pos["xStart"][1] + 44.0)) < 0.5
    assert pos["xStop_NC"][0] > pos["xStart"][0] + 40.0
    assert abs(pos["xStop_NC"][1] - pos["xStart"][1]) < 0.5
