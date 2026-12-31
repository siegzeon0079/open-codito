"""Full-POU FBD/LAD SVG and missing operand rendering regressions."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_co3.ir.models import PouInfo
from open_co3.render import render_pou_svg

SVG_TEXT = "{http://www.w3.org/2000/svg}text"
SVG_CIRCLE = "{http://www.w3.org/2000/svg}circle"
SVG_PATH = "{http://www.w3.org/2000/svg}path"


def _pou(language: str = "FBD", mode: str = "Fbd", networks: list[dict] | None = None) -> PouInfo:
    return PouInfo(
        name="LogicPou",
        pou_type="program",
        language=language,
        nwl={"mode": mode, "network_details": networks or []},
    )


def _network(**values: object) -> dict:
    return {
        "index": 1,
        "title": "",
        "contacts": [],
        "coils": [],
        "fb_calls": [],
        "operations": [],
        "parallel_branches": [],
        **values,
    }


def _texts(svg: str) -> list[str]:
    return [el.text or "" for el in ET.fromstring(svg).iter(SVG_TEXT)]


def test_render_pou_svg_dispatches_fbd_and_lad_full_pou() -> None:
    networks = [_network(coils=[{"operand": "xOne", "kind": "OUT"}]),
                _network(index=2, coils=[{"operand": "xTwo", "kind": "OUT"}])]
    for pou in (_pou(language="FBD", mode="Ld", networks=networks),
                _pou(language="ST", mode="Fbd", networks=networks)):
        svg = render_pou_svg(pou)
        root = ET.fromstring(svg)
        assert "fbd-svg" in root.attrib["class"]
        assert "LogicPou (FBD)" in _texts(svg)
        assert "xOne" in _texts(svg) and "xTwo" in _texts(svg)
        assert not list(root.iter(SVG_PATH))

    lad = render_pou_svg(_pou(language="LD", mode="Ld", networks=networks))
    root = ET.fromstring(lad)
    assert list(root.iter(SVG_PATH))


def test_fbd_renders_or_branches_and_direct_condition_input() -> None:
    branches = _network(
        parallel_branches=[{"mode": "OR", "branches": ["Input_A", "NOT Input_B"]}],
        coils=[{"operand": "xOut", "kind": "OUT"}],
    )
    branch_svg = render_pou_svg(_pou(networks=[branches]))
    branch_root = ET.fromstring(branch_svg)
    assert ">=1" in _texts(branch_svg)
    assert "Input_A" in _texts(branch_svg) and "Input_B" in _texts(branch_svg)
    assert list(branch_root.iter(SVG_CIRCLE))

    condition = _network(coils=[{"operand": "xReset", "condition": "NOT iServo_Alarm"}])
    condition_svg = render_pou_svg(_pou(networks=[condition]))
    condition_root = ET.fromstring(condition_svg)
    assert "iServo_Alarm" in _texts(condition_svg)
    assert list(condition_root.iter(SVG_CIRCLE))
    assert any("data-sim-wire-id" in el.attrib for el in condition_root.iter())


def test_lad_renders_direct_condition_contact_and_parallel_branches() -> None:
    condition = _network(coils=[{"operand": "xReset", "condition": "NOT System_Reset"}])
    svg = render_pou_svg(_pou(language="LD", mode="Ld", networks=[condition]))
    root = ET.fromstring(svg)
    assert "System_Reset" in _texts(svg)
    assert any(el.tag.endswith("line") and el.attrib.get("x1") == el.attrib.get("x2") for el in root.iter())
    assert any(el.tag.endswith("line") and el.attrib.get("x1") != el.attrib.get("x2") for el in root.iter())

    branches = _network(
        parallel_branches=[{"mode": "OR", "branches": ["xStart", "NOT xOverride"]}],
        coils=[{"operand": "xRun", "kind": "OUT"}],
    )
    branch_svg = render_pou_svg(_pou(language="LD", mode="Ld", networks=[branches]))
    assert "xStart" in _texts(branch_svg) and "xOverride" in _texts(branch_svg)
    assert "parallel:" not in _texts(branch_svg)


def test_execute_snippet_lines_are_inside_fbd_and_lad_boxes() -> None:
    snippet = "\n".join(f"line_{i} := value_{i};" for i in range(12))
    execute = {"box_type": "EXECUTE", "st_snippet": snippet, "inputs": {}, "outputs": {}}
    for language, mode in (("FBD", "Fbd"), ("LD", "Ld")):
        network = _network(operations=[execute])
        svg = render_pou_svg(_pou(language=language, mode=mode, networks=[network]))
        root = ET.fromstring(svg)
        group = next(el for el in root.iter() if el.attrib.get("data-sim-tag") == "nwl.operation.EXECUTE")
        rendered = [el.text or "" for el in group.iter(SVG_TEXT)]
        snippet_lines = [line for line in rendered if line.startswith("line_") or line == "..."]
        assert snippet_lines == [f"line_{i} := value_{i};" for i in range(10)] + ["..."]
        assert "line_10 := value_10;" not in snippet_lines
