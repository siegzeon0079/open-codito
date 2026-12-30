"""Built-in web demos: parse cleanly and cover every primary language view.

Every file in ``web/demos/`` must inspect with zero warnings/errors, the
four demos collectively showcase LD, FBD, CFC, SFC, ST and IL plus GVLs,
DUTs and Tasks, and every graphical POU renders non-empty SVG rungs and
lowerable ST.
"""

from __future__ import annotations

import pathlib

from open_co3.inspect import inspect_path
from open_co3.render import cfc_to_st, nwl_to_st, render_device_tree_svg, render_nwl_networks, render_pou_svg

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMOS = ROOT / "web" / "demos"
ALL_LANGUAGES = {"LD", "FBD", "CFC", "SFC", "ST", "IL"}


def _summaries() -> dict[str, list]:
    out: dict[str, list] = {}
    for path in sorted(DEMOS.iterdir()):
        if path.is_file() and not path.name.endswith(".prebuilt.json"):
            out[path.name] = inspect_path(path, recover_strings=True)
    return out


def test_demos_inspect_with_zero_warnings_and_errors() -> None:
    summaries = _summaries()
    assert set(summaries) == {
        "conveyor_demo.xml",
        "motor_starter_ld.export",
        "packaging_line.export",
        "pump_station.exp",
    }
    for name, projects in summaries.items():
        assert projects, name
        for summary in projects:
            assert summary.pous, f"{name}: no POUs decoded"
            assert summary.warnings == [], f"{name}: {summary.warnings}"


def test_demos_collectively_cover_all_languages_gvls_duts_tasks() -> None:
    languages: set[str] = set()
    gvls = duts = tasks = 0
    for projects in _summaries().values():
        for summary in projects:
            languages.update((p.language or "").upper() for p in summary.pous)
            gvls += len(summary.gvls)
            duts += len(summary.duts)
            tasks += len(summary.tasks)
    assert languages >= ALL_LANGUAGES, languages
    assert gvls >= 4 and duts >= 3 and tasks >= 3


def test_packaging_line_demo_has_all_five_views_and_hardware() -> None:
    summary = inspect_path(DEMOS / "packaging_line.export", recover_strings=True)[0]
    assert {(p.name, p.language) for p in summary.pous} == {
        ("MotorStarter", "LD"),
        ("TankLevelCtrl", "FBD"),
        ("BatchCycle", "SFC"),
        ("FlowSignalChain", "CFC"),
        ("AlarmHandler", "ST"),
    }
    assert list(summary.gvls) == ["GVL_IO"]
    assert {name for name, _ in summary.duts} == {"ST_LineStatus", "E_BatchMode"}
    assert [(t.name, t.interval, t.calls) for t in summary.tasks] == [("MainTask", "T#20ms", ["BatchCycle"])]
    assert summary.meta["devices"] == ["PLC_Win_V3", "PLC_Win_V3/EtherCAT_Master", "PLC_Win_V3/EtherCAT_Master/IO_Rack"]
    assert "CASE" in next(p for p in summary.pous if p.name == "AlarmHandler").st_code
    assert render_device_tree_svg(summary)


def test_graphical_pous_render_svg_rungs_and_st() -> None:
    for name, projects in _summaries().items():
        for summary in projects:
            for pou in summary.pous:
                if isinstance(pou.nwl, dict) and pou.nwl.get("network_details"):
                    assert pou.nwl["networks"] >= 1, name
                    for mode in ("auto", "lad", "fbd"):
                        cards = render_nwl_networks(pou, view_mode=mode)
                        assert cards and all(c["svg"] for c in cards), f"{name}:{pou.name}:{mode}"
                    assert nwl_to_st(pou).strip(), f"{name}:{pou.name}"
                if isinstance(pou.cfc, dict) and (pou.cfc.get("blocks") or pou.cfc.get("wires")):
                    assert cfc_to_st(pou).strip(), f"{name}:{pou.name}"
                svg = render_pou_svg(pou)
                if pou.language in ("LD", "FBD", "CFC", "SFC", "IL"):
                    assert svg, f"{name}:{pou.name} rendered empty SVG"


def test_demos_are_ascii_only() -> None:
    for path in DEMOS.iterdir():
        if path.is_file() and not path.name.endswith(".prebuilt.json"):
            assert path.read_bytes().isascii(), f"{path.name} must stay ASCII-only"
