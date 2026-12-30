"""CLI behavior: --version, --json, -o, --nwl and the text report."""

from __future__ import annotations

import json
import pathlib

from open_co3 import __version__
from open_co3.cli.main import main

PLCOPEN_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://www.plcopen.org/xml/tc6_0201">
  <fileHeader companyName="ACME" productName="PLC" productVersion="3.5.14.0" />
  <types><pous>
    <pou name="PLC_PRG" pouType="program">
      <interface><localVars>
        <variable name="counter"><type><INT/></type></variable>
      </localVars></interface>
      <body><ST><xhtml>counter := counter + 1;</xhtml></ST></body>
    </pou>
  </pous></types>
</project>
"""

FBD_EXP = (
    b"FUNCTION_BLOCK FbMotor\n"
    b"VAR_INPUT\n xRun : BOOL;\nEND_VAR\n"
    b"(* @END_DECLARATION := '0' *)\n"
    b"_FBD_BODY _NETWORKS : 1 _BOX_EXPR _FUNCTIONBLOCK\n"
)


def write_fixture(tmp_path: pathlib.Path, name: str, data: bytes) -> pathlib.Path:
    fp = tmp_path / name
    fp.write_bytes(data)
    return fp


class TestVersion:
    def test_version_flag(self, capsys) -> None:
        assert main(["open-co3", "--version"]) == 0
        out = capsys.readouterr().out
        assert f"open-co3 {__version__}" in out

    def test_usage_without_args(self, capsys) -> None:
        assert main(["open-co3"]) == 1
        captured = capsys.readouterr()
        assert "open-co3 [" in captured.err


class TestTextReport:
    def test_pass_line_and_summary(self, tmp_path, capsys) -> None:
        fp = write_fixture(tmp_path, "plc.xml", PLCOPEN_XML)
        assert main(["open-co3", str(fp)]) == 0
        out = capsys.readouterr().out
        assert "[PASS]" in out
        assert "plcopen_xml" in out
        assert "PLC_PRG" in out
        assert "Summary: 1 project views parsed cleanly" in out

    def test_directory_target(self, tmp_path, capsys) -> None:
        write_fixture(tmp_path, "plc.xml", PLCOPEN_XML)
        assert main(["open-co3", str(tmp_path)]) == 0
        out = capsys.readouterr().out
        assert "[PASS] plc.xml" in out


class TestJson:
    def test_json_stdout(self, tmp_path, capsys) -> None:
        fp = write_fixture(tmp_path, "plc.xml", PLCOPEN_XML)
        assert main(["open-co3", "--json", str(fp)]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["schema_version"] == "0.1"
        assert payload["count"] == 1
        project = payload["projects"][0]
        assert project["format_kind"] == "plcopen_xml"
        assert project["duts"] == []
        assert project["pous"][0]["name"] == "PLC_PRG"
        assert project["pous"][0]["language"] == "ST"

    def test_json_output_file(self, tmp_path, capsys) -> None:
        fp = write_fixture(tmp_path, "plc.xml", PLCOPEN_XML)
        out_file = tmp_path / "report.json"
        assert main(["open-co3", "--json", "-o", str(out_file), str(fp)]) == 0
        assert capsys.readouterr().out == ""
        payload = json.loads(out_file.read_text(encoding="utf-8"))
        assert payload["count"] == 1
        assert payload["projects"][0]["source"] == "plc.xml"


class TestNwl:
    def test_nwl_dump_for_fbd_pou(self, tmp_path, capsys) -> None:
        fp = write_fixture(tmp_path, "FbMotor.exp", FBD_EXP)
        assert main(["open-co3", "--nwl", str(fp)]) == 0
        out = capsys.readouterr().out
        assert "LD/NWL Topology: FbMotor" in out
        assert "FBD_EXP" in out

    def test_nwl_with_filter(self, tmp_path, capsys) -> None:
        fp = write_fixture(tmp_path, "FbMotor.exp", FBD_EXP)
        assert main(["open-co3", "--nwl", "motor", str(fp)]) == 0
        assert "LD/NWL Topology: FbMotor" in capsys.readouterr().out
        # Filter that matches nothing prints no topology section
        assert main(["open-co3", "--nwl", "nomatch", str(fp)]) == 0
        assert "Topology" not in capsys.readouterr().out


class TestFailures:
    def test_unsupported_file_returns_1(self, tmp_path, capsys) -> None:
        fp = write_fixture(tmp_path, "mystery.dbc", b"VERSION \"dbc\"\nBS_:\n")
        assert main(["open-co3", str(fp)]) == 1
        assert "[FAIL]" in capsys.readouterr().err

    def test_missing_file_returns_1(self, tmp_path, capsys) -> None:
        assert main(["open-co3", str(tmp_path / "nope.xml")]) == 1
        assert "[FAIL]" in capsys.readouterr().err
