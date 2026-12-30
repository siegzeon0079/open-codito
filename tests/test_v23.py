"""CODESYS V2.3 binary ``.pro`` header/parser and ``.exp`` export tests (synthetic)."""

from __future__ import annotations

import struct

import pytest

from open_co3.v23 import pro_header
from open_co3.v23.exp_parser import parse_v23_exp
from open_co3.v23.pro_parser import parse_v23_pro


def make_pro_bytes() -> bytes:
    buf = bytearray(96)
    buf[0:9] = pro_header.PRO_MAGIC  # 'CoDeSys+' (9 bytes)
    struct.pack_into("<I", buf, 9, 42)  # save revision
    struct.pack_into("<I", buf, 13, 7)  # project id
    struct.pack_into("<I", buf, 0x38, 4)  # version string length
    buf[0x3C : 0x3C + 4] = b"2.35"  # IDE version
    return bytes(buf)


class TestProHeader:
    def test_parse_header(self) -> None:
        hdr = pro_header.parse_pro_header(make_pro_bytes())
        assert hdr.save_revision == 42
        assert hdr.project_id == 7
        assert hdr.ide_version == "2.35"

    def test_bad_magic_raises(self) -> None:
        with pytest.raises(ValueError, match="Not a CODESYS"):
            pro_header.parse_pro_header(b"NOTCODESYS" + b"\x00" * 64)

    def test_fmt_unix_bounds(self) -> None:
        assert pro_header.fmt_unix(0) == ""
        assert pro_header.fmt_unix(1600000000).endswith("UTC")
        assert pro_header.fmt_unix(99 * 10**9) == ""


class TestProParser:
    def test_minimal_project(self) -> None:
        summary = parse_v23_pro(make_pro_bytes(), "Synthetic.project")
        assert summary.format_kind == "codesys_v23_pro"
        assert summary.ide_version == "CODESYS V2.35"
        assert summary.meta["save_revision"] == 42
        assert summary.meta["project_id"] == 7
        assert summary.pous == []
        assert summary.gvls == {}

    def test_lib_extension_kind(self) -> None:
        summary = parse_v23_pro(make_pro_bytes(), "Synthetic.lib", format_kind="codesys_v23_lib")
        assert summary.format_kind == "codesys_v23_lib"


class TestExpParser:
    def test_gvl_export(self) -> None:
        data = b"VAR_GLOBAL\n gCounter : DINT := 5;\n gFlag : BOOL;\nEND_VAR\n"
        summary = parse_v23_exp(data, "Globals.exp")
        assert summary.format_kind == "codesys_v23_exp"
        assert summary.ide_version == "CODESYS V2.3"
        assert "Globals" in summary.gvls
        decls = summary.gvls["Globals"]
        assert decls[0].name == "gCounter"
        assert decls[0].data_type == "DINT"
        assert decls[0].scope == "VAR_GLOBAL"
        assert decls[1].name == "gFlag"

    def test_dut_export(self) -> None:
        data = b"TYPE MyEnum :\n(* red, green, blue *)\nEND_TYPE\n"
        summary = parse_v23_exp(data, "MyEnum.exp")
        assert summary.duts == [("MyEnum", "TYPE MyEnum :\n(* red, green, blue *)\nEND_TYPE")]

    def test_st_pou_export(self) -> None:
        data = (
            b"PROGRAM Main\n"
            b"VAR\n x : BOOL;\nEND_VAR\n"
            b"(* @END_DECLARATION := '0' *)\n"
            b"x := TRUE;\n"
        )
        summary = parse_v23_exp(data, "Main.exp")
        assert len(summary.pous) == 1
        pou = summary.pous[0]
        assert pou.name == "Main"
        assert pou.pou_type == "program"
        assert pou.language == "ST"
        assert pou.st_code == "x := TRUE;"
        assert pou.variables[0].name == "x"
        assert pou.variables[0].scope == "VAR"

    def test_fbd_pou_export(self) -> None:
        data = (
            b"FUNCTION_BLOCK FbMotor\n"
            b"VAR_INPUT\n xRun : BOOL;\nEND_VAR\n"
            b"(* @END_DECLARATION := '0' *)\n"
            b"_FBD_BODY _NETWORKS : 2 _BOX_EXPR _FUNCTIONBLOCK\n"
        )
        summary = parse_v23_exp(data, "FbMotor.exp")
        pou = summary.pous[0]
        assert pou.language == "FBD"
        assert pou.nwl is not None
        assert pou.nwl["mode"] == "FBD_EXP"
        assert pou.nwl["networks"] == 2
        assert pou.nwl["fb_calls"] == 1

    def test_visualisation_export(self) -> None:
        data = b"_VISUALISATION some visu content\n"
        summary = parse_v23_exp(data, " visu thing .exp")
        assert summary.meta.get("visualizations") == 1
