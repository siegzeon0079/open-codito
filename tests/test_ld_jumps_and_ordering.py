"""Regression tests for V3 LD jumps, parallel outputs, post-box contacts, and network labels."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from open_co3.ir.models import PouInfo
from open_co3.render.fbd_tree_st import fbd_tree_to_st
from open_co3.render.svg_nwl import render_nwl_svg
from open_co3.v3.guids import (
    NWL_TYPE_ASSIGN,
    NWL_TYPE_BOX,
    NWL_TYPE_OPERAND,
    NWL_TYPE_OPERAND_REF,
)
from open_co3.v3.nwl import summarize

NS = "{http://www.w3.org/2000/svg}"


def _op(name: str, *, flags: int = 0, boolean: bool = True, lval: bool = False, oid: int = 1) -> dict:
    return {
        "_type": NWL_TYPE_OPERAND,
        "Operand": name,
        "Type": "BOOL" if boolean or lval else "TIME",
        "Flags": {"Flags": flags},
        "LValue": lval,
        "Boolean": boolean,
        "IsInstance": False,
        "Id": oid,
    }


def _opref(name: str, *, flags: int = 0, boolean: bool = True, oid: int = 1) -> dict:
    return {"_type": NWL_TYPE_OPERAND_REF, "Operand": _op(name, flags=flags, boolean=boolean, oid=oid), "Id": oid}


def _box(
    btype: str,
    inst: str,
    in_names: list[str],
    in_items: list[dict],
    out_names: list[str],
    *,
    ctype: str = "FunctionBlock",
    bid: int = 10,
) -> dict:
    return {
        "_type": NWL_TYPE_BOX,
        "BoxType": btype,
        "CallType": ctype,
        "Instance": _op(inst, boolean=False, oid=bid - 1) if inst else {"Operand": None},
        "InputParam": {"Names": in_names},
        "InputItems": in_items,
        "OutputParam": {"Names": out_names},
        "OutputItems": {"OutputItems": [None for _ in out_names]},
        "Flags": {"Flags": 0},
        "EN": False,
        "ENO": False,
        "Id": bid,
    }


def _signals_pou() -> PouInfo:
    ton0 = _box(
        "TON",
        "TON_0",
        ["IN", "PT"],
        [_opref("bCompressor", oid=14), _opref("timAlarmThreshold", boolean=False, oid=16)],
        ["Q"],
        bid=11,
    )
    n1 = {
        "Id": 5,
        "Label": "",
        "NetworkItems": [
            {
                "_type": NWL_TYPE_ASSIGN,
                "OutputItems": {
                    "OutputItems": [
                        _op("bSignal", flags=0, boolean=True, lval=True, oid=7),
                        _op("DoorIsOpen", flags=4, boolean=False, lval=True, oid=141),
                    ]
                },
                "Flags": {"Flags": 0},
                "RValue": ton0,
            }
        ],
    }

    ton1 = _box(
        "TON",
        "TON_1",
        ["IN", "PT"],
        [_opref("bDoorOpen", oid=26), _opref("timDoorOpenThreshold", boolean=False, oid=28)],
        ["Q"],
        bid=23,
    )
    blink0 = _box(
        "blink",
        "BLINK_0",
        ["ENABLE", "TIMELOW", "TIMEHIGH"],
        [ton1, _opref("timSignalTime", boolean=False, oid=96), _opref("timSignalTime", boolean=False, oid=100)],
        ["OUT"],
        bid=98,
    )
    and_box = _box(
        "AND",
        "",
        [],
        [blink0, _opref("ton_1.Q", oid=140), _opref("bDoorOpen", oid=114)],
        [],
        ctype="And",
        bid=112,
    )
    n2 = {
        "Id": 18,
        "Label": "",
        "NetworkItems": [
            {
                "_type": NWL_TYPE_ASSIGN,
                "OutputItems": {"OutputItems": [_op("bSignal", flags=0, boolean=True, lval=True, oid=102)]},
                "Flags": {"Flags": 0},
                "RValue": and_box,
            }
        ],
    }

    n3 = {
        "Id": 118,
        "Label": "DoorIsOpen",
        "NetworkItems": [
            {
                "_type": NWL_TYPE_ASSIGN,
                "OutputItems": {
                    "OutputItems": [
                        _op("bLamp", flags=0, boolean=True, lval=True, oid=125),
                        _op("bLatchReset", flags=4, boolean=True, lval=True, oid=126),
                    ]
                },
                "Flags": {"Flags": 0},
                "RValue": _opref("bDoorOpen", oid=120),
            }
        ],
    }

    nwl = summarize({"DefaultViewMode": "Ld", "NetworkList": [n1, n2, n3]})
    return PouInfo(name="Signals", pou_type="program", language="LD", nwl=nwl)


def test_ld_jump_vs_reset_coil_and_parallel_outputs() -> None:
    """Boolean=False + Flags=4 decodes as JMP (not R), lowers to JMP in ST, and renders as .ld-jump."""
    pou = _signals_pou()
    n1, _, n3 = (pou.nwl or {})["network_details"]
    assert [(c["operand"], c["kind"]) for c in n1["coils"]] == [("bSignal", "OUT"), ("DoorIsOpen", "JMP")]
    # True Reset coil (Boolean=True, Flags=4) must still decode as R
    assert [(c["operand"], c["kind"]) for c in n3["coils"]] == [("bLamp", "OUT"), ("bLatchReset", "R")]

    st_out = fbd_tree_to_st(pou.nwl or {})
    assert "JMP DoorIsOpen;" in st_out
    assert "DoorIsOpen := FALSE" not in st_out
    assert "bLatchReset := FALSE;" in st_out

    root = ET.fromstring(render_nwl_svg(pou))
    jumps = [el for el in root.iter(f"{NS}polygon") if el.attrib.get("class") == "ld-jump"]
    assert len(jumps) == 1
    labels = [el.text for el in root.iter(f"{NS}text") if el.attrib.get("class") == "ld-label"]
    assert labels == ["DoorIsOpen:"]


def test_ld_post_box_contacts_stay_after_fb_and_out_pin_shown() -> None:
    """Contacts evaluated after TON_1 -> BLINK_0 render right of BLINK_0, and BLINK_0 shows OUT pin."""
    pou = _signals_pou()
    root = ET.fromstring(render_nwl_svg(pou))

    blink_g = next(el for el in root.iter(f"{NS}g") if any(t.text == "BLINK_0" for t in el.iter(f"{NS}text")))
    blink_rect = blink_g.find(f"{NS}rect")
    assert blink_rect is not None
    blink_right = float(blink_rect.attrib["x"]) + float(blink_rect.attrib["width"])
    blink_texts = {el.text for el in blink_g.iter(f"{NS}text")}
    assert "OUT" in blink_texts

    ton1_q_txt = next(el for el in root.iter(f"{NS}text") if el.attrib.get("data-sim-tag") == "ton_1.Q")
    assert float(ton1_q_txt.attrib["x"]) > blink_right


def test_ld_reset_coil_flags_3_decodes_as_reset() -> None:
    """CODESYS V3 Reset coil (Flags=3 = 0x01|0x02) decodes as R (not negated S) and lowers to := FALSE."""
    n1 = {
        "Id": 200,
        "Label": "",
        "NetworkItems": [
            {
                "_type": NWL_TYPE_ASSIGN,
                "OutputItems": {
                    "OutputItems": [
                        _op("bSeqActive", flags=2, boolean=True, lval=True, oid=201),
                        _op("bStopLatch", flags=3, boolean=True, lval=True, oid=202),
                    ]
                },
                "Flags": {"Flags": 0},
                "RValue": _opref("bStopCmd", oid=203),
            }
        ],
    }
    nwl = summarize({"DefaultViewMode": "Ld", "NetworkList": [n1]})
    net = nwl["network_details"][0]
    assert [(c["operand"], c["kind"]) for c in net["coils"]] == [("bSeqActive", "S"), ("bStopLatch", "R")]
    targets = net["fbd_tree"][0]["targets"]
    assert targets[0]["op"] == "S" and targets[0]["negated"] is False
    assert targets[1]["op"] == "R" and targets[1]["negated"] is False

    st_out = fbd_tree_to_st(nwl)
    assert "bSeqActive := TRUE;" in st_out
    assert "bStopLatch := FALSE;" in st_out
