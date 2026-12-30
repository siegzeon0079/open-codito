"""CODESYS File-Based Storage (FBS) folder/zip project tests, synthetic."""

from __future__ import annotations

import io
import json
import pathlib
import zipfile

import pytest

from open_co3.cli.main import main
from open_co3.detect import UnsupportedFormatError
from open_co3.fbs import is_fbs_root, looks_like_fbs_zip, parse_fbs_folder, parse_fbs_zip
from open_co3.inspect import inspect_bytes, inspect_path

PROJECT_INFO = {
    "Title": "FBS Demo",
    "Company": "ACME",
    "Version": "1.2.3",
    "Noise": "ignored",
}

PLC_PRG_ST = "PROGRAM PLC_PRG\nVAR\n xStart : BOOL;\nEND_VAR\nxPump := xStart;"
TIMER_FB_ST = "FUNCTION_BLOCK Timer\nVAR_INPUT\n tOn : TIME;\nEND_VAR\nq := tOn;"
START_METH_ST = "METHOD Start\nVAR_INPUT\n x : BOOL;\nEND_VAR\nx := TRUE;"
GVL_ST = "VAR_GLOBAL\n gCounter : DINT := 5;\n gFlag : BOOL;\nEND_VAR"
DUT_ST = "TYPE MyScale :\nSTRUCT\n factor : REAL;\nEND_STRUCT\nEND_TYPE"
TASKCONFIG_XML = (
    "<Single><Single Name='Name' Type='string'>MainTask</Single>"
    "<Single Name='Priority' Type='string'>5</Single>"
    "<Single Name='Kindoftask' Type='string'>Cyclic</Single>"
    "<Single Name='PouName' Type='string'>PLC_PRG</Single></Single>"
)


def build_fbs_tree(root: pathlib.Path) -> pathlib.Path:
    fbs = root / "Demo.fbsproj"
    fbs.mkdir()
    (fbs / "ProjectInfo.json").write_text(json.dumps(PROJECT_INFO), encoding="ascii")
    (fbs / "PLC_PRG.prg.st").write_text(PLC_PRG_ST, encoding="ascii")
    (fbs / "Timer.fb.st").write_text(TIMER_FB_ST, encoding="ascii")
    method_dir = fbs / "Timer.fb.st^"
    method_dir.mkdir()
    (method_dir / "Start.meth.st").write_text(START_METH_ST, encoding="ascii")
    (fbs / "Globals.gvl.st").write_text(GVL_ST, encoding="ascii")
    (fbs / "MyScale.dut.st").write_text(DUT_ST, encoding="ascii")
    (fbs / "PLC.device.xml.v3").write_bytes(b"<opaque/>")
    (fbs / "Task Configuration.taskconfig.xml.v3").write_text(TASKCONFIG_XML, encoding="ascii")
    return fbs


def zip_of_tree(fbs: pathlib.Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for fp in sorted(fbs.rglob("*")):
            if fp.is_file():
                zf.writestr(fp.relative_to(fbs).as_posix(), fp.read_bytes())
    return buf.getvalue()


class TestFbsFolder:
    def test_is_fbs_root(self, tmp_path: pathlib.Path) -> None:
        fbs = build_fbs_tree(tmp_path)
        assert is_fbs_root(fbs) is True
        assert is_fbs_root(tmp_path / "nope") is False
        assert is_fbs_root(fbs / "PLC_PRG.prg.st") is False

    def test_parse_folder(self, tmp_path: pathlib.Path) -> None:
        summary = parse_fbs_folder(build_fbs_tree(tmp_path), "Demo.fbsproj")
        assert summary.format_kind == "fbs_project"
        assert summary.meta["project_info"]["title"] == "FBS Demo"
        assert summary.meta["project_info"]["version"] == "1.2.3"
        assert "noise" not in {k.lower() for k in summary.meta["project_info"]}
        prg = next(p for p in summary.pous if p.name == "PLC_PRG")
        assert prg.pou_type == "program"
        assert prg.language == "ST"
        assert prg.st_code == "xPump := xStart;"
        assert prg.variables[0].name == "xStart"
        fb = next(p for p in summary.pous if p.name == "Timer")
        assert fb.pou_type == "function_block"
        assert fb.st_code == "q := tOn;"
        gvl = summary.gvls["Globals"]
        assert gvl[0].name == "gCounter"
        assert gvl[0].initial == "5"
        assert summary.duts == [("MyScale", DUT_ST)]
        assert summary.meta["oop_members"][0] == {"name": "Start", "kind": "method", "parent": "Timer"}
        assert summary.meta["devices"] == ["PLC"]
        assert summary.tasks[0].name == "MainTask"
        assert summary.tasks[0].calls == ["PLC_PRG"]

    def test_library_root_kind(self, tmp_path: pathlib.Path) -> None:
        lib = tmp_path / "Demo.fbslib"
        lib.mkdir()
        (lib / "PLC_PRG.prg.st").write_text(PLC_PRG_ST, encoding="ascii")
        summary = parse_fbs_folder(lib, "Demo.fbslib")
        assert summary.format_kind == "fbs_library"


class TestFbsZip:
    def test_looks_like_fbs_zip(self, tmp_path: pathlib.Path) -> None:
        fbs = build_fbs_tree(tmp_path)
        data = zip_of_tree(fbs)
        assert looks_like_fbs_zip(["PLC_PRG.prg.st", "x.txt"], "bundle.fbsproj") is True
        assert looks_like_fbs_zip(["ProjectInfo.json"], "bundle.zip") is True
        assert looks_like_fbs_zip(["a.pro", "b.exp"], "plain.zip") is False
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            assert looks_like_fbs_zip(zf.namelist(), "zipped.fbsproj") is True

    def test_parse_zip_matches_folder(self, tmp_path: pathlib.Path) -> None:
        fbs = build_fbs_tree(tmp_path)
        folder_summary = parse_fbs_folder(fbs, "Demo")
        zip_summary = parse_fbs_zip(zip_of_tree(fbs), "Demo.fbsproj")
        assert zip_summary.format_kind == "fbs_project"
        assert zip_summary.pous == folder_summary.pous
        assert zip_summary.gvls == folder_summary.gvls
        assert zip_summary.duts == folder_summary.duts

    def test_inspect_bytes_dispatch(self, tmp_path: pathlib.Path) -> None:
        fbs = build_fbs_tree(tmp_path)
        summaries = inspect_bytes(zip_of_tree(fbs), "Demo.fbsproj")
        assert len(summaries) == 1
        assert summaries[0].format_kind == "fbs_project"
        libpack = inspect_bytes(zip_of_tree(fbs), "Demo.fbslibpack")
        assert libpack[0].format_kind == "fbs_libpack"

    def test_inspect_path_folder_and_rejects_plain_dir(self, tmp_path: pathlib.Path) -> None:
        fbs = build_fbs_tree(tmp_path)
        summaries = inspect_path(fbs)
        assert summaries[0].format_kind == "fbs_project"
        with pytest.raises(UnsupportedFormatError):
            inspect_path(tmp_path)

    def test_fbsws_workspace_stub(self) -> None:
        summaries = inspect_bytes(b'{"Projects": ["Demo.fbsproj"]}', "Demo.fbsws")
        assert summaries[0].format_kind == "fbs_workspace"
        assert "workspace" in summaries[0].warnings[0]


class TestFbsCli:
    def test_directory_target_includes_fbs_roots(self, tmp_path: pathlib.Path, capsys) -> None:
        build_fbs_tree(tmp_path)
        rc = main(["open-co3", str(tmp_path)])
        out = capsys.readouterr().out
        assert rc == 0
        assert "fbs_project" in out
        assert "PLC_PRG" in out

    def test_direct_fbs_folder_target(self, tmp_path: pathlib.Path, capsys) -> None:
        fbs = build_fbs_tree(tmp_path)
        assert main(["open-co3", str(fbs)]) == 0
        assert "Demo.fbsproj" in capsys.readouterr().out
