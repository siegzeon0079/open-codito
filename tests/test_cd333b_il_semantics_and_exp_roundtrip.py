"""CD3.33b: Full IEC 61131-3 IL operand semantics & V2.3 .exp round-trip tests."""

from __future__ import annotations

from pathlib import Path

from open_co3.inspect import inspect_path
from open_co3.ir.models import PouInfo, ProjectSummary, VarDecl
from open_co3.render.il_format import nwl_to_il
from open_co3.v3.il_ops import extract_il_semantics, parse_il_instructions
from open_co3.v23.exp_parser import dump_v23_exp, format_v23_exp_bytes, parse_v23_exp

DEMOS_DIR = Path(__file__).resolve().parents[1] / "web" / "demos"


def test_parse_il_instructions_iec61131_table52_coverage() -> None:
    """Parser decodes Table 52 modifiers, deferred parens, CAL args, labels, and literals."""
    il_src = """
    (* block comment LD fakeVar *)
    Start:
        LD   xEnable       // inline comment ST nope
        ANDN xFault
        OR(  xManual
        AND  %IX0.0
        )
        JMPCN EndLbl
        LD   iCount
        ADD( 16#0A
        MUL  iScale
        )
        GT   100
        S    xHighAlarm
        CAL  fbDelay(IN := xHighAlarm, PT := T#2s, Q => xTripped)
        LD   'hello // not a comment'
        ST   sStatus
    EndLbl:
        RETCN
    """
    insts = parse_il_instructions(il_src)
    ops = [i["op"] for i in insts]
    assert ops == [
        "LD", "ANDN", "OR(", "AND", ")", "JMPCN",
        "LD", "ADD(", "MUL", ")", "GT", "S",
        "CAL", "LD", "ST", "RETCN",
    ]

    # Leading label on standalone line binds to next instruction
    assert insts[0]["label"] == "Start"
    assert insts[0]["category"] == "load" and insts[0]["reads"] == ["xEnable"]
    assert insts[1]["modifier"] == "N" and insts[1]["reads"] == ["xFault"]
    assert insts[2]["modifier"] == "(" and insts[2]["reads"] == ["xManual"]
    assert insts[3]["reads"] == ["%IX0.0"]
    assert insts[4]["category"] == "close"
    assert insts[5]["category"] == "jump" and insts[5]["modifier"] == "CN"
    assert insts[5]["jumps"] == ["EndLbl"]

    # Typed IEC literals (16#0A, T#2s, 100, strings) are not variable reads
    assert insts[7]["reads"] == []
    assert insts[10]["reads"] == []
    assert insts[13]["reads"] == []
    assert insts[14]["writes"] == ["sStatus"]

    # CAL extracts instance call, formal inputs (reads), and formal outputs (writes)
    cal = insts[12]
    assert cal["category"] == "call"
    assert cal["calls"] == ["fbDelay"]
    assert cal["reads"] == ["xHighAlarm"]
    assert cal["writes"] == ["xTripped"]
    assert [a["pin"] for a in cal["args"]] == ["IN", "PT", "Q"]
    assert [a["dir"] for a in cal["args"]] == ["in", "in", "out"]

    assert insts[15]["label"] == "EndLbl"
    assert insts[15]["category"] == "return" and insts[15]["modifier"] == "CN"


def test_scale_speed_il_demo_populates_nwl_il_ops() -> None:
    """V3 NWL POUs in IL mode carry structured il_ops semantics."""
    projs = inspect_path(DEMOS_DIR / "motor_starter_ld.export", recover_strings=True)
    pou = next(p for s in projs for p in s.pous if p.name == "ScaleSpeed_IL")
    assert pou.nwl is not None
    il_ops = pou.nwl["il_ops"]
    assert il_ops["instruction_count"] == 4
    assert il_ops["opcodes"] == ["DIV", "LD", "MUL", "ST"]
    assert il_ops["reads"] == ["rRawSpeed"]
    assert il_ops["writes"] == ["ScaleSpeed_IL"]
    assert [ins["op"] for ins in il_ops["networks"][0]["instructions"]] == [
        "LD", "MUL", "DIV", "ST",
    ]


def test_extract_il_semantics_and_nwl_to_il_handle_jumps_and_labels() -> None:
    """NWL fbd_tree networks with labels, nested gates, and JMP coils lower cleanly."""
    net_details = [
        {
            "index": 1,
            "title": "Jump on fault",
            "label": "CheckFault",
            "out_commented": False,
            "fbd_tree": [
                {
                    "kind": "assign",
                    "target": "FaultExit",
                    "op": "JMP",
                    "negated": False,
                    "edge": "",
                    "input": {
                        "kind": "gate",
                        "op": "&",
                        "negated": False,
                        "inputs": [
                            {"kind": "operand", "name": "xFault", "negated": False, "edge": ""},
                            {
                                "kind": "gate",
                                "op": ">=1",
                                "negated": False,
                                "inputs": [
                                    {"kind": "operand", "name": "xAuto", "negated": False, "edge": ""},
                                    {"kind": "operand", "name": "xOverride", "negated": True, "edge": ""},
                                ],
                            },
                        ],
                    },
                }
            ],
        }
    ]
    sem = extract_il_semantics(net_details)
    assert sem["labels"] == ["CheckFault"]
    assert sem["jumps"] == ["FaultExit"]
    assert sem["reads"] == ["xFault", "xAuto", "xOverride"]
    assert "JMPC" in sem["opcodes"]
    assert "AND(" in sem["opcodes"] and ")" in sem["opcodes"]

    il_text = nwl_to_il({"network_details": net_details})
    assert "CheckFault:" in il_text
    assert "JMPC FaultExit" in il_text


def test_il_inline_parens_multiline_cal_xref_and_en_fanout_lowering() -> None:
    """Single-line AND( xA ), compact AND(xA, multi-line CAL, xref parity, and EN/BranchVar lowering."""
    from open_co3.render.fbd_tree_st import fbd_tree_to_st
    from open_co3.xref import build_xref

    src = """
        LD   xInit
        AND( xA )
        OR(xB
        &    xC
        ))
        CAL  fbLatch(
            IN := xInit,
            S := xSetPin,
            PT := T#1s,
            GAIN := 1.5e-3,
            MSG := STRING#'ok // fine',
            Q => xLatched
        )
        S1   xHold
        JMPCN SkipLbl
    SkipLbl:
        RET
    """
    insts = parse_il_instructions(src)
    ops = [i["op"] for i in insts]
    assert ops == ["LD", "AND(", ")", "OR(", "&", ")", ")", "CAL", "S1", "JMPCN", "RET"]
    assert insts[1]["operand"] == "xA" and insts[1]["reads"] == ["xA"]
    assert insts[3]["modifier"] == "(" and insts[3]["reads"] == ["xB"]
    cal = insts[7]
    assert cal["calls"] == ["fbLatch"]
    assert cal["reads"] == ["xInit", "xSetPin"]
    assert cal["writes"] == ["xLatched"]

    proj = ProjectSummary(
        source="audit.project",
        format_kind="v3_zip_project",
        pous=[PouInfo(name="AuditIl", pou_type="program", language="IL", st_code=src)],
    )
    syms = build_xref([proj])["symbols"]
    for rd in ("xInit", "xA", "xB", "xC", "xSetPin"):
        assert any(r["kind"] == "read" for r in syms[rd]["refs"]), rd
    for wr in ("xLatched", "xHold"):
        assert any(r["kind"] == "write" for r in syms[wr]["refs"]), wr
    assert any(r["kind"] == "call" for r in syms["fbLatch"]["refs"])
    for non_sym in ("SkipLbl", "e", "STRING", "S", "S1", "JMPCN", "RET"):
        assert non_sym not in syms

    # EN-gated ADD + NOT box + BranchVar fan-out + out_commented network
    nets = [
        {
            "index": 1,
            "label": "",
            "out_commented": False,
            "fbd_tree": [
                {
                    "kind": "box",
                    "name": "ADD",
                    "instance": "",
                    "en": True,
                    "eno": False,
                    "inputs": [
                        {"pin": "EN", "node": {"kind": "operand", "name": "xEn", "negated": False}},
                        {"pin": "IN1", "node": {"kind": "operand", "name": "iA", "negated": False}},
                        {"pin": "IN2", "node": {"kind": "operand", "name": "iB", "negated": False}},
                    ],
                    "outputs": [{"pin": "OUT", "target": "iSum", "negated": False}],
                },
                {
                    "kind": "box",
                    "name": "NOT",
                    "instance": "",
                    "en": False,
                    "eno": False,
                    "inputs": [{"pin": "IN", "node": {"kind": "operand", "name": "xRaw", "negated": False}}],
                    "outputs": [{"pin": "OUT", "target": "xInv", "negated": False}],
                },
                {
                    "kind": "branch",
                    "var_id": 0,
                    "input": {"kind": "operand", "name": "xReady", "negated": False},
                    "targets": [
                        {
                            "kind": "assign",
                            "target": "y0",
                            "op": "",
                            "negated": False,
                            "input": {
                                "kind": "gate",
                                "op": "&",
                                "negated": False,
                                "inputs": [
                                    {"kind": "branch_ref", "var_id": 0},
                                    {"kind": "operand", "name": "xCmd0", "negated": False},
                                ],
                            },
                        },
                        {
                            "kind": "assign",
                            "target": "y1",
                            "op": "S",
                            "negated": False,
                            "input": {"kind": "branch_ref", "var_id": 0},
                        },
                    ],
                },
            ],
        },
        {
            "index": 2,
            "label": "MutedLbl",
            "out_commented": True,
            "fbd_tree": [
                {
                    "kind": "assign",
                    "target": "yGhost",
                    "op": "",
                    "negated": False,
                    "input": {"kind": "operand", "name": "xGhost", "negated": False},
                }
            ],
        },
    ]
    sem = extract_il_semantics(nets)
    assert sem["reads"] == ["xEn", "iA", "iB", "xRaw", "xReady", "xCmd0"]
    assert sem["writes"] == ["iSum", "xInv", "y0", "y1"]
    assert sem["calls"] == []
    assert "MutedLbl" not in sem["labels"]

    il_out = nwl_to_il({"network_details": nets})
    assert "ADD iB" in il_out and "NOT\nST xInv" in il_out and "AND xCmd0\nST y0" in il_out
    st_out = fbd_tree_to_st({"network_details": nets})
    assert "IF xEn THEN iSum := iA + iB; END_IF;" in st_out
    assert "y0 := xReady AND xCmd0;" in st_out


def test_v23_exp_round_trip_pump_station_demo_is_idempotent() -> None:
    """Parsing, dumping, and re-parsing pump_station.exp preserves GVLs, DUTs, and POUs."""
    orig = parse_v23_exp((DEMOS_DIR / "pump_station.exp").read_bytes(), "pump_station.exp")
    dumped_1 = dump_v23_exp(orig)
    reparsed = parse_v23_exp(format_v23_exp_bytes(orig), "pump_station.exp")
    dumped_2 = dump_v23_exp(reparsed)

    assert dumped_1 == dumped_2
    assert list(reparsed.gvls) == list(orig.gvls)
    assert [v.name for v in reparsed.gvls["GVL_Pumps"]] == [v.name for v in orig.gvls["GVL_Pumps"]]
    assert [d[0] for d in reparsed.duts] == [d[0] for d in orig.duts]
    assert len(reparsed.pous) == len(orig.pous) == 1
    assert reparsed.pous[0].name == orig.pous[0].name == "PUMP_STATION"
    assert reparsed.pous[0].language == "ST"
    assert reparsed.pous[0].st_code == orig.pous[0].st_code
    assert [(v.name, v.data_type) for v in reparsed.pous[0].variables] == [
        (v.name, v.data_type) for v in orig.pous[0].variables
    ]


def test_v23_exp_round_trip_synthesizes_decls_il_bodies_and_end_var_split() -> None:
    """dump_v23_exp handles synthesized decls, IL _IL_BODY, AT/initializers, and END_VAR fallback."""
    summary = ProjectSummary(
        source="synth.exp",
        format_kind="codesys_v23_exp",
        ide_version="CODESYS V2.3",
        gvls={
            "GVL_IO": [
                VarDecl("xStart", "BOOL", "VAR_GLOBAL", address="%IX0.0"),
                VarDecl("iLimit", "INT", "VAR_GLOBAL CONSTANT", initial="50"),
            ]
        },
        duts=[("E_Mode", "TYPE E_Mode : (IDLE, RUN);\nEND_TYPE")],
        pous=[
            PouInfo(
                name="FB_Ramp",
                pou_type="function_block",
                language="IL",
                variables=[
                    VarDecl("rIn", "REAL", "VAR_INPUT"),
                    VarDecl("rOut", "REAL", "VAR_OUTPUT"),
                ],
                st_code="LD rIn\nST rOut",
            )
        ],
    )
    text = dump_v23_exp(summary)
    assert "(* @OBJECT := 'GVL_IO' *)" in text
    assert "xStart AT %IX0.0 : BOOL;" in text
    assert "iLimit : INT := 50;" in text
    assert "FUNCTION_BLOCK FB_Ramp" in text
    assert "(* @END_DECLARATION := '0' *)\n_IL_BODY\nLD rIn\nST rOut" in text

    reparsed = parse_v23_exp(text.encode("latin1"), "synth.exp")
    assert reparsed.gvls["GVL_IO"][0].address == "AT %IX0.0"
    assert reparsed.gvls["GVL_IO"][1].initial == "50"
    assert reparsed.duts[0][0] == "E_Mode"
    assert reparsed.pous[0].name == "FB_Ramp"
    assert reparsed.pous[0].pou_type == "function_block"
    assert reparsed.pous[0].language == "IL"
    assert "LD rIn" in reparsed.pous[0].st_code
    assert dump_v23_exp(reparsed) == text

    # Fallback split when (* @END_DECLARATION := '0' *) is omitted and END_PROGRAM is present
    no_marker = (
        b"PROGRAM NoMarker\nVAR\n xRun : BOOL;\nEND_VAR\n"
        b"xRun := TRUE;\nEND_PROGRAM\n"
    )
    parsed_fb = parse_v23_exp(no_marker, "no_marker.exp")
    assert parsed_fb.pous[0].name == "NoMarker"
    assert parsed_fb.pous[0].st_code == "xRun := TRUE;"
    assert "END_PROGRAM" not in parsed_fb.pous[0].st_code
