"""CD3.29a: first-class IL synthesis, fbd_tree ST lowering and IL xref."""

from __future__ import annotations

import pathlib

from open_co3.inspect import inspect_path
from open_co3.ir.models import PouInfo, ProjectSummary, VarDecl
from open_co3.ir.serialize import summary_to_dict
from open_co3.render import fbd_tree_to_st, nwl_to_il, nwl_to_st
from open_co3.v23.exp_parser import parse_v23_exp
from open_co3.xml.plcopen import parse_plcopen_xml
from open_co3.xref import build_xref

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _op(name: str, *, negated: bool = False) -> dict:
    return {"kind": "operand", "name": name, "negated": negated, "edge": ""}


def _gate(op: str, *inputs: dict, negated: bool = False) -> dict:
    return {"kind": "gate", "op": op, "inputs": list(inputs), "negated": negated}


def _assign(target: str, node: dict, *, op: str = "", negated: bool = False) -> dict:
    return {"kind": "assign", "target": target, "op": op, "negated": negated, "edge": "", "input": node}


def _box(name: str, *, instance: str = "", inputs: list[tuple[str, dict]] | None = None,
         outputs: list[tuple[str, str]] | None = None, snippet: str = "") -> dict:
    return {
        "kind": "box", "name": name, "instance": instance, "call_type": name, "en": False,
        "eno": False, "eno_targets": [], "st_snippet": snippet,
        "inputs": [{"pin": p, "node": n, "negated": False, "edge": ""} for p, n in (inputs or [])],
        "outputs": [{"pin": p, "target": t, "negated": False} for p, t in (outputs or [])],
    }


def _nwl(*trees: tuple[int, str, list[dict]]) -> dict:
    return {"network_details": [
        {"index": idx, "title": title, "fbd_tree": tree, "out_commented": False}
        for idx, title, tree in trees
    ]}


def test_scale_speed_il_synthesis_from_v3_demo() -> None:
    projects = inspect_path(ROOT / "web" / "demos" / "motor_starter_ld.export", recover_strings=True)
    pou = next(p for s in projects for p in s.pous if p.name == "ScaleSpeed_IL")
    il = nwl_to_il(pou.nwl)
    assert "(* Network 1: Scale raw speed to percent *)" in il
    assert [line for line in il.splitlines() if line and not line.startswith("(*")] == [
        "LD rRawSpeed", "MUL 40", "DIV 100", "ST ScaleSpeed_IL",
    ]


def test_synthetic_series_parallel_fb_set_reset_and_execute_il() -> None:
    nwl = _nwl(
        (1, "Series", [_assign("Run", _gate("&", _op("Start"), _op("Stop", negated=True)))]),
        (2, "Parallel", [_assign("Lamp", _gate(">=1", _op("A"), _gate("&", _op("B"), _op("C"))))]),
        (3, "NestedAnd", [_assign("Nested", _gate("&", _op("A"), _gate(">=1", _op("B"), _op("C"))))]),
        (4, "Timer", [_box("TON", instance="timer", inputs=[("IN", _op("Run")), ("PT", _op("T#2s"))],
                           outputs=[("Q", "Done")])]),
        (5, "Latch", [_assign("LatchVar", _op("SetCond"), op="S"),
                      _assign("LatchVar", _op("ResetCond"), op="R")]),
        (6, "Exec", [_box("EXECUTE", snippet="x := y + 1;")]),
    )
    il = nwl_to_il(nwl)
    assert "LD Start" in il and "ANDN Stop" in il and "ST Run" in il
    assert "OR(" in il and "AND(" in il and "ST Lamp" in il and "ST Nested" in il
    assert "CAL timer(IN := Run, PT := T#2s)" in il
    assert "LD timer.Q" in il and "ST Done" in il
    assert "S LatchVar" in il and "R LatchVar" in il
    assert "(* EXECUTE (ST) *)" in il


def test_legacy_flat_fallback_il() -> None:
    nwl = {"network_details": [{
        "index": 1, "title": "Legacy",
        "contacts": [{"operand": "A", "kind": "NO"}, {"operand": "B", "kind": "NC"}],
        "coils": [{"operand": "Y", "kind": "OUT"}], "fb_calls": [], "operations": [],
    }]}
    il = nwl_to_il(nwl)
    assert "LD A" in il and "ANDN B" in il and "ST Y" in il


def test_fbd_tree_backed_st_preserves_outvariables_boxes_and_execute() -> None:
    nwl = _nwl(
        (1, "Reset", [_assign("Commands_Reset", _op("System_Reset"))]),
        (2, "EStop", [_assign("Alarms_ESTOP", _gate(
            ">=1", _op("Switch_Status2", negated=True),
            _gate("&", _op("Alarms_ESTOP"), _op("System_Reset", negated=True))))]),
        (3, "Precedence", [_assign("Out", _gate("&", _gate(">=1", _op("A"), _op("B")), _op("C")))]),
        (4, "Latch", [_assign("QSet", _op("Run"), op="S"), _assign("QRst", _op("Stop"), op="R")]),
        (5, "Timer", [_box("TON", instance="timer", inputs=[("IN", _op("Go")), ("PT", _op("T#1s"))],
                           outputs=[("Q", "Done")])]),
        (6, "Exec", [_box("EXECUTE", snippet="count := count + 1;")]),
    )
    st = fbd_tree_to_st(nwl)
    assert "Commands_Reset := System_Reset;" in st
    assert "Alarms_ESTOP := NOT Switch_Status2 OR Alarms_ESTOP AND NOT System_Reset;" in st
    assert "Out := (A OR B) AND C;" in st
    assert "IF Run THEN QSet := TRUE; END_IF;" in st
    assert "IF Stop THEN QRst := FALSE; END_IF;" in st
    assert "timer(IN := Go, PT := T#1s);" in st
    assert "Done := timer.Q;" in st
    assert "count := count + 1;" in st
    # nwl_to_st delegates networks carrying fbd_tree to the tree-backed lowerer.
    pou = PouInfo(name="TreePou", pou_type="program", language="FBD", nwl=nwl)
    assert nwl_to_st(pou) == st


def test_plcopen_il_and_v23_il_body_serialize_il_code() -> None:
    xml = b"""<?xml version="1.0" encoding="utf-8"?>
<project xmlns="http://www.plcopen.org/xml/tc6_0201"><types><pous>
  <pou name="IlPou" pouType="program"><body><IL><xhtml>LD a
ST b</xhtml></IL></body></pou>
</pous></types></project>"""
    plcopen = parse_plcopen_xml(xml, "il.xml")
    pou_dict = summary_to_dict(plcopen)["pous"][0]
    assert pou_dict["language"] == "IL"
    assert "LD a" in pou_dict["il_code"] and "ST b" in pou_dict["il_code"]

    raw = b"PROGRAM IL_Prog\nVAR\n a : BOOL;\nEND_VAR\n(* @END_DECLARATION := '0' *)\n_IL_BODY\nLD a\nST a\n"
    v23 = parse_v23_exp(raw, "il_prog.exp")
    v23_pou = summary_to_dict(v23)["pous"][0]
    assert v23_pou["language"] == "IL"
    assert "LD a" in v23_pou["il_code"] and "ST a" in v23_pou["il_code"]
    assert "_IL_BODY" not in v23_pou["il_code"]


def test_xref_il_reads_writes_calls_and_no_opcode_leaks() -> None:
    il_code = (
        "(* comment LD fakeSymbol *)\n"
        "Start: LD xStart\n"
        "ANDN xStop // ST alsoNope\n"
        "ST xRun\n"
        "CAL fbTimer(IN := xStart, Q => xDone)\n"
        "JMPC xStart\n"
    )
    summary = ProjectSummary(
        source="il.project", format_kind="codesys_v3",
        pous=[PouInfo(
            name="IlPou", pou_type="program", language="IL", st_code=il_code,
            variables=[VarDecl("xStart", "BOOL"), VarDecl("xStop", "BOOL"),
                       VarDecl("xRun", "BOOL"), VarDecl("xDone", "BOOL")],
        )],
    )
    symbols = build_xref([summary])["symbols"]
    for name, kind in (("xStart", "read"), ("xStop", "read"), ("xRun", "write"),
                       ("xDone", "write"), ("fbTimer", "call")):
        assert any(ref["kind"] == kind for ref in symbols[name]["refs"]), (name, kind)
    for leak in ("LD", "LDN", "ANDN", "ST", "CAL", "JMPC", "IN", "Q", "fakeSymbol", "alsoNope"):
        assert leak not in symbols


def test_xref_scans_scale_speed_il_snippet_without_opcode_symbols() -> None:
    projects = inspect_path(ROOT / "web" / "demos" / "motor_starter_ld.export", recover_strings=True)
    symbols = build_xref(projects)["symbols"]
    assert any(ref["kind"] == "read" for ref in symbols["rRawSpeed"]["refs"])
    assert any(ref["kind"] == "write" for ref in symbols["ScaleSpeed_IL"]["refs"])
    for opcode in ("LD", "MUL", "DIV", "ST"):
        assert opcode not in symbols
