"""Tests for CFC T-junction dots and cfc_to_st lowering."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_co3.ir.models import PouInfo
from open_co3.render import cfc_to_st, render_cfc_svg


def _fanout_cfc_pou() -> PouInfo:
    return PouInfo(
        name="CFC_Demo",
        pou_type="PROGRAM",
        language="CFC",
        cfc={
            "inVariables": [
                {"localId": 1, "expression": "bStart", "pos": (2, 4)},
            ],
            "blocks": [
                {
                    "localId": 2,
                    "typeName": "R_TRIG",
                    "instanceName": "trig1",
                    "executionOrderId": 1,
                    "pos": (10, 4),
                    "inputs": ["CLK"],
                    "outputs": ["Q"],
                },
                {
                    "localId": 3,
                    "typeName": "TON",
                    "instanceName": "tmr1",
                    "executionOrderId": 2,
                    "pos": (10, 8),
                    "inputs": ["IN"],
                    "outputs": ["Q"],
                },
            ],
            "outVariables": [
                {"localId": 4, "expression": "bPulse", "executionOrderId": 3, "pos": (22, 4)},
                {"localId": 5, "expression": "bDone", "executionOrderId": 4, "pos": (22, 8)},
            ],
            "wires": [
                {"wire_id": "w1", "from_id": 1, "from_pin": "", "to_id": 2, "to_pin": "CLK"},
                {"wire_id": "w2", "from_id": 1, "from_pin": "", "to_id": 3, "to_pin": "IN"},
                {"wire_id": "w3", "from_id": 2, "from_pin": "Q", "to_id": 4, "to_pin": ""},
                {"wire_id": "w4", "from_id": 3, "from_pin": "Q", "to_id": 5, "to_pin": ""},
            ],
            "comments": ["Start signal fans out to trigger and timer"],
        },
    )


def test_cfc_wire_junction_dot_on_fanout() -> None:
    svg = render_cfc_svg(_fanout_cfc_pou())
    root = ET.fromstring(svg)
    junctions = [
        el for el in root.iter() if el.tag.endswith("circle") and el.attrib.get("class") == "wire-junction"
    ]
    assert len(junctions) == 1
    assert junctions[0].attrib.get("r") == "2.5"
    assert "var(--svg-wire" in junctions[0].attrib.get("fill", "")


def test_cfc_to_st_lowers_blocks_and_outputs() -> None:
    st = cfc_to_st(_fanout_cfc_pou())
    assert "(* Start signal fans out to trigger and timer *)" in st
    assert "trig1(CLK := bStart);" in st
    assert "tmr1(IN := bStart);" in st
    assert "bPulse := trig1.Q;" in st
    assert "bDone := tmr1.Q;" in st
