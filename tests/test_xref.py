"""Cross-reference engine tests (``build_xref`` + ``--xref`` CLI, synthetic)."""

from __future__ import annotations

import json
import pathlib

from open_co3.cli.main import main
from open_co3.ir.models import PouInfo, ProjectSummary, TaskInfo, VarDecl
from open_co3.xref import build_xref


def make_summary() -> ProjectSummary:
    main_pou = PouInfo(
        name="PLC_PRG",
        pou_type="program",
        language="ST",
        variables=[VarDecl(name="xState", data_type="INT")],
        st_code="xState := 1;\nMotor(xState, gSpeed);",
        raw_decl="PROGRAM PLC_PRG",
    )
    fb_pou = PouInfo(
        name="FB_Lifter",
        pou_type="function_block",
        language="LD",
        variables=[VarDecl(name="xRun", data_type="BOOL")],
        nwl={
            "mode": "Ld",
            "networks": 1,
            "network_details": [
                {
                    "index": 1,
                    "contacts": [{"operand": "gStart", "kind": "NO"}],
                    "coils": [{"operand": "gDone", "kind": "OUT"}],
                    "fb_calls": [{"instance": "fbTimer", "box_type": "TON",
                                  "inputs": {"IN0": "gStart"}, "outputs": {"OUT0": "gDone"}}],
                    "operations": [],
                }
            ],
        },
    )
    return ProjectSummary(
        source="Synthetic.project",
        format_kind="v3_zip_project",
        gvls={"GVL_App": [VarDecl(name="gSpeed", data_type="INT"),
                          VarDecl(name="gDone", data_type="BOOL"),
                          VarDecl(name="gUnused", data_type="INT")]},
        tasks=[TaskInfo(name="MainTask", calls=["PLC_PRG"])],
        pous=[main_pou, fb_pou],
    )


class TestBuildXref:
    def test_classification_and_locations(self) -> None:
        xref = build_xref([make_summary()])
        symbols = xref["symbols"]
        # write + call from ST
        assert {"kind": "write", "location": "PLC_PRG", "count": 1} in symbols["xState"]["refs"]
        assert {"kind": "call", "location": "PLC_PRG", "count": 1} in symbols["Motor"]["refs"]
        # read from an ST argument
        assert any(r["kind"] == "read" for r in symbols["gSpeed"]["refs"])
        # NWL contact read / coil write / instance call
        assert any(r["kind"] == "read" and r["location"] == "FB_Lifter" for r in symbols["gStart"]["refs"])
        assert any(r["kind"] == "write" for r in symbols["gDone"]["refs"])
        assert any(r["kind"] == "call" for r in symbols["fbTimer"]["refs"])
        # task call list
        assert {"kind": "call", "location": "TASK:MainTask", "count": 1} in symbols["PLC_PRG"]["refs"]
        # declarations
        assert symbols["gSpeed"]["declared_in"] == ["GVL:GVL_App"]
        assert symbols["xState"]["declared_in"] == ["POU:PLC_PRG"]

    def test_unused_and_undeclared(self) -> None:
        xref = build_xref([make_summary()])
        symbols = xref["symbols"]
        assert symbols["gUnused"]["unused"] is True
        assert symbols["Motor"]["unused"] is False
        assert symbols["Motor"]["declared_in"] == []
        assert xref["stats"]["unused"] >= 1

    def test_deterministic_output(self) -> None:
        first = json.dumps(build_xref([make_summary()]), sort_keys=False)
        second = json.dumps(build_xref([make_summary()]), sort_keys=False)
        assert first == second
        assert list(json.loads(first)["symbols"]) == sorted(json.loads(first)["symbols"])

    def test_empty_project(self) -> None:
        xref = build_xref([])
        assert xref["symbols"] == {}
        assert xref["stats"] == {"symbols": 0, "references": 0, "unused": 0, "projects": 0}


class TestStScanRegressions:
    """Regressions for string-literal stripping and ``:=`` splitting in ``_scan_st``."""

    def _symbols_for_st(self, st_code: str) -> dict:
        pou = PouInfo(
            name="PLC_PRG",
            pou_type="program",
            language="ST",
            variables=[
                VarDecl(name="x", data_type="INT"),
                VarDecl(name="i", data_type="INT"),
                VarDecl(name="gMsg", data_type="STRING"),
            ],
            st_code=st_code,
            raw_decl="PROGRAM PLC_PRG",
        )
        summary = ProjectSummary(
            source="Synthetic.project", format_kind="v3_zip_project", pous=[pou]
        )
        return build_xref([summary])["symbols"]

    def test_assignment_records_write_and_read(self) -> None:
        # x := x + 1 must record x as BOTH a write (LHS) and a read (RHS).
        refs = self._symbols_for_st("x := x + 1;")["x"]["refs"]
        assert {"kind": "write", "location": "PLC_PRG", "count": 1} in refs
        assert {"kind": "read", "location": "PLC_PRG", "count": 1} in refs

    def test_for_counter_is_write_only(self) -> None:
        # FOR i := 0 TO 10 DO records i as a write only (no RHS reads).
        refs = self._symbols_for_st("FOR i := 0 TO 10 DO\nEND_FOR")["i"]["refs"]
        assert refs == [{"kind": "write", "location": "PLC_PRG", "count": 1}]

    def test_single_quoted_strings_are_ignored(self) -> None:
        symbols = self._symbols_for_st("gMsg := 'x := Motor(y) stopped';")
        assert {"kind": "write", "location": "PLC_PRG", "count": 1} in symbols["gMsg"]["refs"]
        assert "Motor" not in symbols
        assert "y" not in symbols

    def test_double_quoted_strings_are_ignored(self) -> None:
        symbols = self._symbols_for_st('gMsg := "PLC_PRG fault in section 7";')
        assert "PLC_PRG" not in symbols
        assert {"kind": "write", "location": "PLC_PRG", "count": 1} in symbols["gMsg"]["refs"]

    def test_doubled_quote_escape_inside_string(self) -> None:
        # ST escapes a quote by doubling it; the whole literal is one string.
        symbols = self._symbols_for_st("gMsg := 'It''s running PLC_PRG';")
        assert "PLC_PRG" not in symbols

    def test_execute_st_snippet_is_scanned(self) -> None:
        summary = ProjectSummary(
            source="exec.project",
            format_kind="codesys_v3",
            pous=[
                PouInfo(
                    name="POU_Servo",
                    pou_type="program",
                    language="FBD",
                    variables=[
                        VarDecl("Slot1", "WORD", "VAR"),
                        VarDecl("iReady", "BOOL", "VAR"),
                        VarDecl("Servo_Start", "BOOL", "VAR"),
                        VarDecl("TON_0", "TON", "VAR"),
                    ],
                    nwl={
                        "network_details": [
                            {
                                "operations": [
                                    {
                                        "box_type": "EXECUTE",
                                        "st_snippet": (
                                            "iReady := Slot1.0;\n"
                                            "TON_0(IN := Servo_Start, PT := T#1S);\n"
                                            "IF TON_0.Q THEN Servo_Start := false; END_IF"
                                        ),
                                    }
                                ]
                            }
                        ]
                    },
                )
            ],
        )
        symbols = build_xref([summary])["symbols"]
        for name in ("Slot1", "iReady", "Servo_Start", "TON_0"):
            assert symbols[name]["unused"] is False, name
        assert {"kind": "write", "location": "POU_Servo", "count": 1} in symbols["iReady"]["refs"]
        assert {"kind": "read", "location": "POU_Servo", "count": 1} in symbols["Slot1"]["refs"]
        assert {"kind": "call", "location": "POU_Servo", "count": 1} in symbols["TON_0"]["refs"]
        assert "false" not in symbols
        assert "T" not in symbols
        assert "S" not in symbols

    def test_sfc_and_cfc_compound_expressions_are_tokenized(self) -> None:
        summary = ProjectSummary(
            source="expr.xml",
            format_kind="plcopen_xml",
            pous=[
                PouInfo(
                    name="SeqPou",
                    pou_type="program",
                    language="SFC",
                    variables=[
                        VarDecl("TankFull", "BOOL", "VAR"),
                        VarDecl("Fault", "BOOL", "VAR"),
                    ],
                    sfc={
                        "transitions": [
                            {"name": "T1", "condition": "TankFull AND NOT Fault"}
                        ],
                        "steps": [],
                    },
                ),
                PouInfo(
                    name="CfcPou",
                    pou_type="program",
                    language="CFC",
                    variables=[
                        VarDecl("SensorA", "INT", "VAR"),
                        VarDecl("OutVal", "INT", "VAR"),
                    ],
                    cfc={
                        "inVariables": [
                            {"expression": "SensorA + 100"},
                            {"expression": "T#5s"},
                            {"expression": "16#FF"},
                        ],
                        "outVariables": [{"expression": "OutVal"}],
                        "blocks": [],
                    },
                ),
            ],
        )
        symbols = build_xref([summary])["symbols"]
        assert symbols["TankFull"]["unused"] is False
        assert symbols["Fault"]["unused"] is False
        assert "TankFull AND NOT Fault" not in symbols
        assert symbols["SensorA"]["unused"] is False
        assert symbols["OutVal"]["unused"] is False
        assert "SensorA + 100" not in symbols
        assert "T" not in symbols
        assert "FF" not in symbols

    def test_v23_exp_preserves_il_body(self) -> None:
        from open_co3.v23.exp_parser import parse_v23_exp

        raw = (
            b"PROGRAM IL_Prog\nVAR\n a : BOOL;\nEND_VAR\n"
            b"(* @END_DECLARATION := '0' *)\n_IL_BODY\nLD a\nST a\n"
        )
        summary = parse_v23_exp(raw, "il_prog.exp")
        pou = summary.pous[0]
        assert pou.language == "IL"
        assert "LD a" in pou.st_code


class TestXrefCli:
    def test_text_mode(self, tmp_path: pathlib.Path, capsys) -> None:
        from open_co3.inspect import inspect_path

        # reuse the synthetic plcopen-free path: write a tiny ST export
        src = tmp_path / "Synthetic.exp"
        src.write_bytes(
            b"PROGRAM PLC_PRG\nVAR\n gA : BOOL;\nEND_VAR\n"
            b"(* @END_DECLARATION := '0' *)\ngA := TRUE;\n"
        )
        summaries = inspect_path(src)
        capsys.readouterr()
        rc = main(["open-co3", "--xref", str(src)])
        out = capsys.readouterr().out
        assert rc == 0
        assert "Cross-Reference:" in out
        assert "gA" in out
        assert build_xref(summaries)["symbols"]["gA"]["unused"] is False

    def test_json_mode_embeds_xref(self, tmp_path: pathlib.Path, capsys) -> None:
        src = tmp_path / "Synthetic.exp"
        src.write_bytes(
            b"PROGRAM PLC_PRG\nVAR\n gA : BOOL;\nEND_VAR\n"
            b"(* @END_DECLARATION := '0' *)\ngA := TRUE;\n"
        )
        rc = main(["open-co3", "--json", "--xref", str(src)])
        assert rc == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["schema_version"] == "0.1"
        assert "xref" in payload
        assert payload["xref"]["stats"]["symbols"] >= 1

    def test_json_mode_without_flag_has_no_xref(self, tmp_path: pathlib.Path, capsys) -> None:
        src = tmp_path / "Synthetic.exp"
        src.write_bytes(b"PROGRAM PLC_PRG\nVAR\n gA : BOOL;\nEND_VAR\n(* @END_DECLARATION := '0' *)\n")
        assert main(["open-co3", "--json", str(src)]) == 0
        assert "xref" not in json.loads(capsys.readouterr().out)
