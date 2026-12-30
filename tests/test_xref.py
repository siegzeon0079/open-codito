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
