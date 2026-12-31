"""SVG renderers: valid XML, data-sim seams, XSS escaping, determinism.

All fixtures are synthetic and English-only ASCII; the SVG output itself
must always parse as well-formed XML with every element addressable by
the Day-1 simulator seams from ``open_co3.ir.graphs``.
"""

from __future__ import annotations

import pathlib
import xml.etree.ElementTree as ET

from open_co3.cli.main import main
from open_co3.ir.graphs import iter_pou_nodes
from open_co3.ir.models import PouInfo, ProjectSummary, TaskInfo
from open_co3.render import (
    export_svgs,
    nwl_to_st,
    render_cfc_svg,
    render_device_tree_svg,
    render_nwl_networks,
    render_nwl_svg,
    render_pou_svg,
    render_sfc_svg,
)

RECT = "{http://www.w3.org/2000/svg}rect"

PLCOPEN_SFC_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://www.plcopen.org/xml/tc6_0201">
  <fileHeader companyName="ACME" productName="PLC" productVersion="3.5.14.0" />
  <types><pous>
    <pou name="Main" pouType="program">
      <body><SFC>
        <step localId="1" name="Init" initialStep="true"/>
        <transition localId="2"><condition><connectionPointIn>
          <connection refLocalId="3"/>
        </connectionPointIn></condition></transition>
        <inVariable localId="3"><expression>xDone</expression></inVariable>
        <step localId="4" name="Run"/>
      </SFC></body>
    </pou>
  </pous></types>
</project>
"""


def _sim_values(svg: str, attr: str) -> list[str]:
    root = ET.fromstring(svg)
    return [el.attrib[attr] for el in root.iter() if attr in el.attrib]


def _nwl_pou() -> PouInfo:
    nwl = {
        "mode": "Ld",
        "networks": 1,
        "network_details": [
            {
                "index": 1,
                "title": "Motor control",
                "comment": "",
                "label": "",
                "out_commented": False,
                "branch_defs": {},
                "contacts": [
                    {"operand": "xStart", "type": "BOOL", "kind": "NO", "flags": 0, "id": 1},
                    {"operand": "xStop", "type": "BOOL", "kind": "NC", "flags": 0, "id": 2},
                ],
                "coils": [{"operand": "xRun", "type": "BOOL", "kind": "OUT", "flags": 0, "id": 3}],
                "fb_calls": [
                    {
                        "box_type": "TON",
                        "call_type": "FB",
                        "instance": "tonDelay",
                        "en": True,
                        "eno": True,
                        "inputs": {"IN": "xRun", "PT": "t#500ms"},
                        "outputs": {"Q": "", "ET": ""},
                        "id": 4,
                    }
                ],
                "operations": [],
                "parallel_branches": [],
                "rungs": ["xRun := xStart AND NOT xStop"],
                "box_count": 1,
            }
        ],
    }
    return PouInfo(name="PLC_PRG", pou_type="program", language="LD", nwl=nwl)


def test_nwl_svg_valid_xml_with_sim_seams() -> None:
    pou = _nwl_pou()
    svg = render_nwl_svg(pou)
    node_ids = _sim_values(svg, "data-sim-node-id")
    wire_ids = _sim_values(svg, "data-sim-wire-id")
    tags = _sim_values(svg, "data-sim-tag")
    assert len(node_ids) >= 4  # 2 contacts + 1 coil + 1 FB box
    assert len(wire_ids) >= 4  # rail -> contacts -> box -> coil -> tail
    assert "nwl.contact.NO" in tags and "nwl.coil.OUT" in tags
    ir_ids = [nid for nid, _, _ in iter_pou_nodes(pou)]
    assert set(ir_ids).issubset(set(node_ids))
    assert all(nid.startswith("n:PLC_PRG:") for nid in node_ids)


def test_nwl_svg_xss_escaped() -> None:
    nwl = {
        "mode": "Ld",
        "networks": 1,
        "network_details": [
            {
                "index": 1,
                "contacts": [
                    {"operand": "<script>alert(1)</script>", "type": "BOOL", "kind": "NO"},
                ],
                "coils": [],
                "fb_calls": [],
                "operations": [],
            }
        ],
    }
    pou = PouInfo(name="AT&T <Main>", pou_type="program", language="LD", nwl=nwl)
    svg = render_nwl_svg(pou)
    ET.fromstring(svg)
    assert "<script>" not in svg
    assert "&lt;script&gt;" in svg
    assert "AT&amp;T" in svg


def test_svg_rendering_is_deterministic() -> None:
    assert (s := render_nwl_svg(_nwl_pou())) == render_nwl_svg(_nwl_pou()) and ET.fromstring(s) is not None


def test_cfc_svg_uses_ir_wire_ids() -> None:
    cfc = {
        "blocks": [
            {
                "localId": "10",
                "typeName": "ADD",
                "instanceName": "adder",
                "callType": "",
                "enEno": False,
                "pos": (200, 100),
                "inputs": ["IN1", "IN2"],
                "outputs": ["OUT"],
            },
            {
                "localId": "11",
                "typeName": "Motor",
                "instanceName": "fbMotor",
                "callType": "",
                "enEno": False,
                "pos": (600, 100),
                "inputs": ["xEnable"],
                "outputs": [],
            },
        ],
        "inVariables": [
            {"localId": "1", "expression": "xSpeed", "pos": (0, 60)},
            {"localId": "2", "expression": "xTorque", "pos": (0, 160)},
        ],
        "outVariables": [{"localId": "20", "expression": "xResult", "pos": (900, 100)}],
        "wires": [
            {"from_id": "1", "from_pin": "Q", "to_id": "10", "to_pin": "IN1", "wire_id": "w:cfc:1-10"},
            {"from_id": "10", "from_pin": "OUT", "to_id": "20", "to_pin": "IN", "wire_id": "w:cfc:10-20"},
        ],
        "connectors_collapsed": 0,
        "comments": ["synthetic sheet"],
    }
    pou = PouInfo(name="CfcPou", pou_type="function_block", language="CFC", cfc=cfc)
    svg = render_cfc_svg(pou)
    ET.fromstring(svg)
    assert "w:cfc:1-10" in _sim_values(svg, "data-sim-wire-id")
    assert "w:cfc:10-20" in _sim_values(svg, "data-sim-wire-id")
    tags = _sim_values(svg, "data-sim-tag")
    assert "cfc.invar.xSpeed" in tags and "cfc.block.ADD" in tags
    ir_ids = [nid for nid, tg, _ in iter_pou_nodes(pou)]
    assert set(ir_ids).issubset(set(_sim_values(svg, "data-sim-node-id")))


def test_sfc_svg_initial_step_double_border_and_actions() -> None:
    sfc = {
        "steps": [
            {
                "localId": "1",
                "name": "Init",
                "initial": True,
                "actions": [{"qualifier": "N", "duration": "", "target": "DoWarmup"}],
            },
            {"localId": "2", "name": "Run", "initial": False, "actions": []},
        ],
        "transitions": [{"localId": "3", "name": "", "condition": "xDone"}],
        "jumps": [{"localId": "4", "target": "Init"}],
        "divergences": 0,
        "convergences": 0,
    }
    pou = PouInfo(name="SfcPou", pou_type="program", language="SFC", sfc=sfc)
    svg = render_sfc_svg(pou)
    root = ET.fromstring(svg)
    init = next(el for el in root.iter() if el.attrib.get("data-sim-tag") == "sfc.step.Init")
    run = next(el for el in root.iter() if el.attrib.get("data-sim-tag") == "sfc.step.Run")
    assert len(init.findall(RECT)) == 2  # double border for the initial step
    assert len(run.findall(RECT)) == 1
    tags = _sim_values(svg, "data-sim-tag")
    assert "DoWarmup" in tags and "Init" in tags  # action and jump targets
    assert "sfc.transition" in tags


def test_device_tree_svg_hierarchy() -> None:
    summary = ProjectSummary(
        source="Demo.project",
        format_kind="v3_zip_project",
        tasks=[TaskInfo(name="MainTask", kind="Cyclic")],
    )
    summary.meta["devices"] = ["Device", "Device/SoftMotion/Axis1"]
    svg = render_device_tree_svg(summary)
    ET.fromstring(svg)
    tags = _sim_values(svg, "data-sim-tag")
    assert "Device/SoftMotion/Axis1" in tags
    assert "AXIS" in svg and "MainTask" in svg


def test_text_pou_renders_nothing() -> None:
    pou = PouInfo(name="StPou", pou_type="program", language="ST", st_code="count := count + 1;")
    assert render_pou_svg(pou) is None


def test_cli_svg_export(tmp_path: pathlib.Path, capsys) -> None:
    fp = tmp_path / "sfc_demo.xml"
    fp.write_bytes(PLCOPEN_SFC_XML)
    out = tmp_path / "svg"
    rc = main(["open-co3", "--svg", str(out), str(fp)])
    assert rc == 0
    files = sorted(p.name for p in out.iterdir())
    assert "sfc_demo_devices.svg" in files
    pou_svg = (out / "sfc_demo_Main.svg").read_text(encoding="utf-8")
    ET.fromstring(pou_svg)
    assert _sim_values(pou_svg, "data-sim-node-id")
    assert "[SVG]" in capsys.readouterr().out


def test_export_svgs_names_are_traversal_safe(tmp_path: pathlib.Path) -> None:
    pou = PouInfo(name="../evil", pou_type="program", language="LD", nwl=_nwl_pou().nwl)
    summary = ProjectSummary(source="proj.project", format_kind="plcopen_xml", pous=[pou])
    written = export_svgs([summary], str(tmp_path))
    assert written
    for name in written:
        parts = pathlib.PurePosixPath(name).parts
        assert parts == (name,)  # single component, no traversal
        assert (tmp_path / name).exists()
        ET.fromstring((tmp_path / name).read_text(encoding="utf-8"))
    assert not (tmp_path.parent / "evil.svg").exists()
    assert not (tmp_path.parent / "proj.svg").exists()


def test_render_nwl_networks_cards_and_dedup_en() -> None:
    nwl = {
        "mode": "Ld",
        "networks": 2,
        "network_details": [
            {
                "index": 1,
                "title": "Scale analog",
                "out_commented": False,
                "contacts": [],
                "coils": [],
                "fb_calls": [],
                "operations": [
                    {
                        "box_type": "DINT_TO_REAL",
                        "en": True,
                        "eno": True,
                        "inputs": {"EN": "RAIL", "IN": "iRaw"},
                        "outputs": {"ENO": "", "OUT": "rVal"},
                        "id": 1,
                    },
                    {
                        "box_type": "DIV",
                        "en": True,
                        "eno": True,
                        "inputs": {"EN": "DINT_TO_REAL(iRaw)", "IN1": "rVal", "IN2": "10.0"},
                        "outputs": {"ENO": "", "OUT": "rScaled"},
                        "id": 2,
                    },
                ],
            },
            {
                "index": 2,
                "title": "Alarm latch",
                "out_commented": False,
                "contacts": [{"operand": "xFault", "kind": "NO", "id": 3}],
                "coils": [{"operand": "xAlarm", "kind": "SET", "id": 4}],
                "fb_calls": [],
                "operations": [],
            },
        ],
    }
    pou = PouInfo(name="ScalePou", pou_type="program", language="LD", nwl=nwl)
    cards = render_nwl_networks(pou)
    assert len(cards) == 2
    assert cards[0]["index"] == 1 and cards[0]["title"] == "Scale analog"
    assert cards[1]["index"] == 2 and cards[1]["commented"] is False
    for card in cards:
        root = ET.fromstring(card["svg"])
        assert "<title>" not in card["svg"]
        assert "aria-label" in root.attrib
        assert "lad-svg" in root.attrib.get("class", "")
    # No duplicate EN pin labels on DINT_TO_REAL or DIV.
    svg1 = ET.fromstring(cards[0]["svg"])
    en_texts = [el.text for el in svg1.iter("{http://www.w3.org/2000/svg}text") if el.text == "EN"]
    assert len(en_texts) == 2
    assert "DINT_TO_REAL(iRaw)" not in cards[0]["svg"]
    # SET coil renders modifier 'S' inside arcs.
    assert ">S<" in cards[1]["svg"]


def test_nwl_long_box_and_operand_clearance() -> None:
    long_type, long_op = "AMP_SCL_Command_Execute", "AMP_SCL_Command_Execute_Input_A"
    nwl = {
        "mode": "Ld", "networks": 1,
        "network_details": [{
            "index": 1, "title": "Long FB fit", "out_commented": False,
            "contacts": [], "coils": [], "operations": [], "rungs": ["raw rung text should stay hidden"],
            "fb_calls": [{"box_type": long_type, "en": True, "eno": True,
                          "inputs": {"IN": long_op}, "outputs": {"OUT": "xDone"}, "id": 1}],
        }],
    }
    card = render_nwl_networks(PouInfo(name="LongPou", pou_type="program", language="LD", nwl=nwl))[0]
    root = ET.fromstring(card["svg"])
    widths = [float(el.attrib["width"]) for el in root.iter(RECT) if el.attrib.get("width", "100%") != "100%"]
    assert max(widths) > 190.0
    op_el = next(el for el in root.iter("{http://www.w3.org/2000/svg}text") if el.attrib.get("data-sim-tag") == long_op)
    assert float(op_el.attrib["x"]) - len(op_el.text or "") * 6.0 > 32.0
    assert "raw rung text should stay hidden" not in card["svg"]


def test_sfc_iec_61131_3_parity() -> None:
    sfc = {
        "steps": [
            {"localId": "1", "name": "Idle", "initial": True,
             "actions": [{"qualifier": "N", "duration": "", "target": "ResetOutputs"}]},
            {"localId": "2", "name": "Run", "initial": False, "actions": []},
        ],
        "transitions": [
            {"localId": "3", "name": "", "condition": "xStart"},
            {"localId": "4", "name": "", "condition": "xStop"},
        ],
        "jumps": [{"localId": "5", "target": "Idle"}],
        "divergences": 0, "convergences": 0,
    }
    pou = PouInfo(name="SeqPou", pou_type="program", language="SFC", sfc=sfc)
    svg = render_sfc_svg(pou)
    root = ET.fromstring(svg)
    idle = next(el for el in root.iter() if el.attrib.get("data-sim-tag") == "sfc.step.Idle")
    idle_rects = idle.findall(RECT)
    assert len(idle_rects) == 2
    assert all(r.attrib.get("rx") == "0" for r in idle_rects)
    assert all("accent-active" in r.attrib.get("stroke", "") for r in idle_rects)
    trans = next(el for el in root.iter() if el.attrib.get("data-sim-tag") == "sfc.transition")
    assert trans.find(RECT).attrib.get("height") == "4"
    polys = list(root.iter("{http://www.w3.org/2000/svg}polyline"))
    assert len(polys) == 1
    assert polys[0].attrib.get("marker-end") == "url(#sfc-arrow)"
    assert "stroke-dasharray" not in polys[0].attrib


def test_cfc_grid_layout_no_overlap_and_wire_order() -> None:
    cfc = {
        "inVariables": [{"localId": "1", "expression": "bIn", "pos": (2, 4)}],
        "outVariables": [{"localId": "2", "expression": "bOut", "pos": (18, 4)}],
        "blocks": [
            {"localId": str(10 + i), "typeName": "R_TRIG", "instanceName": f"fb{i + 1}",
             "pos": (10, 4 + i * 3), "inputs": ["CLK"], "outputs": ["Q"]} for i in range(3)
        ],
        "wires": [{"wire_id": "w1", "from_id": "1", "from_pin": "", "to_id": "10", "to_pin": "CLK"}],
        "comments": ["note"],
    }
    svg = render_cfc_svg(PouInfo(name="CfcGrid", pou_type="program", language="CFC", cfc=cfc))
    root = ET.fromstring(svg)
    assert svg.index("data-sim-wire-id") < svg.index('data-sim-tag="cfc.block')
    b_rects = [(float(g.find(RECT).attrib["y"]), float(g.find(RECT).attrib["height"]))
               for g in root.iter() if "cfc.block" in g.attrib.get("data-sim-tag", "")]
    assert b_rects[0][0] + b_rects[0][1] < b_rects[1][0] and b_rects[1][0] + b_rects[1][1] < b_rects[2][0]
    assert all(r.attrib.get("rx") == "0" for r in root.iter(RECT) if r.attrib.get("width") != "100%")
    assert "var(--svg-hdr" in svg


def test_fbd_renderer_and_st_lower() -> None:
    nwl = {"mode": "Fbd", "networks": 1, "network_details": [{
        "index": 1, "title": "Single NC", "out_commented": False,
        "contacts": [{"kind": "NC", "operand": "xStop"}], "coils": [{"kind": "OUT", "operand": "xRun"}],
        "operations": [], "fb_calls": [],
    }]}
    pou = PouInfo(name="FbdPou", pou_type="program", language="FBD", nwl=nwl)
    svg = render_nwl_networks(pou)[0]["svg"]
    root = ET.fromstring(svg)
    assert "lad-svg" not in svg and "fbd-svg" in svg and not list(root.iter("{http://www.w3.org/2000/svg}path"))
    assert list(root.iter("{http://www.w3.org/2000/svg}circle")) and "&amp;" not in svg and ">=<" in svg
    assert "xRun := NOT xStop;" in nwl_to_st(pou)
