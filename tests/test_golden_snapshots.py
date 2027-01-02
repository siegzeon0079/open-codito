"""CD3.32: Deterministic golden snapshot lock & ``--nwl`` CFC/SFC deep-dive tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from open_co3.cli.formatters import print_report
from open_co3.inspect import inspect_bytes
from open_co3.ir.serialize import summary_to_dict
from open_co3.render.svg_cfc import render_cfc_svg
from open_co3.render.svg_device_tree import render_device_tree_svg
from open_co3.render.svg_fbd import render_fbd_svg
from open_co3.render.svg_nwl import render_nwl_svg
from open_co3.render.svg_sfc import render_sfc_svg

DEMOS_DIR = Path(__file__).resolve().parents[1] / "web" / "demos"

EXPECTED_SNAPSHOTS: dict[str, dict[str, str]] = {
    "conveyor_demo.xml": {
        "ir": "bcab4610b8e5c0c0",
        "p0:device_tree": "c2b98ae80f078c84",
        "p0:FB_Sequence:sfc_iec": "6bc425f0e931b350",
        "p0:FB_Sequence:sfc_cds": "1d79011cbde80f55",
        "p0:CFC_Sorter:cfc": "4dadd79898e83328",
    },
    "motor_starter_ld.export": {
        "ir": "3e6b9acac5f74c52",
        "p0:device_tree": "d86b1780a87e1e4a",
        "p0:MainStarter:nwl": "fda7d93098259fd0",
        "p0:MainStarter:fbd": "ddfa6fdd2f856d8b",
        "p0:InterlockCheck:nwl": "beedab3a583fb111",
        "p0:InterlockCheck:fbd": "bea1e3d9e01aa10a",
        "p0:ScaleSpeed_IL:nwl": "962f92140c7d63a5",
        "p0:ScaleSpeed_IL:fbd": "b8bbab565abd10a8",
    },
    "packaging_line.export": {
        "ir": "8109fb2c74492559",
        "p0:device_tree": "ff9f1389426962fe",
        "p0:MotorStarter:nwl": "96e82c18886974b2",
        "p0:MotorStarter:fbd": "0e60775a7712419c",
        "p0:TankLevelCtrl:nwl": "d64284aa08fdf6b4",
        "p0:TankLevelCtrl:fbd": "4d153821bd3083c3",
        "p0:BatchCycle:sfc_iec": "5ef3d6c7a1752feb",
        "p0:BatchCycle:sfc_cds": "5f0e4d50669f5c45",
        "p0:FlowSignalChain:cfc": "710fa847b38b7170",
    },
    "pump_station.exp": {
        "ir": "6cd734a48345b0f5",
        "p0:device_tree": "7419c0d3dc9dcd42",
    },
}


def _digest_demo(path: Path) -> dict[str, str]:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    projs = inspect_bytes(raw, path.name)
    ir_blob = json.dumps(
        [summary_to_dict(p) for p in projs], sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    out = {"ir": hashlib.sha256(ir_blob).hexdigest()[:16]}
    for idx, proj in enumerate(projs):
        dt_svg = render_device_tree_svg(proj)
        if dt_svg:
            out[f"p{idx}:device_tree"] = hashlib.sha256(dt_svg.encode("utf-8")).hexdigest()[:16]
        for p in proj.pous:
            if p.nwl:
                out[f"p{idx}:{p.name}:nwl"] = hashlib.sha256(render_nwl_svg(p).encode("utf-8")).hexdigest()[:16]
                out[f"p{idx}:{p.name}:fbd"] = hashlib.sha256(render_fbd_svg(p).encode("utf-8")).hexdigest()[:16]
            if p.cfc:
                out[f"p{idx}:{p.name}:cfc"] = hashlib.sha256(render_cfc_svg(p).encode("utf-8")).hexdigest()[:16]
            if p.sfc:
                out[f"p{idx}:{p.name}:sfc_iec"] = hashlib.sha256(
                    render_sfc_svg(p, style="iec").encode("utf-8")
                ).hexdigest()[:16]
                out[f"p{idx}:{p.name}:sfc_cds"] = hashlib.sha256(
                    render_sfc_svg(p, style="codesys").encode("utf-8")
                ).hexdigest()[:16]
    return out


@pytest.mark.parametrize("demo_name", sorted(EXPECTED_SNAPSHOTS))
def test_demo_golden_snapshots(demo_name: str) -> None:
    """Built-in synthetic demos produce byte-for-byte deterministic IR and SVG hashes."""
    demo_path = DEMOS_DIR / demo_name
    first = _digest_demo(demo_path)
    second = _digest_demo(demo_path)
    assert first == second
    assert first == EXPECTED_SNAPSHOTS[demo_name]


def test_cli_nwl_deep_dive_includes_cfc_and_sfc(capsys: pytest.CaptureFixture[str]) -> None:
    """``--nwl`` deep-dive prints CFC block/wire topology and SFC step/transition topology."""
    demo = DEMOS_DIR / "packaging_line.export"
    projs = inspect_bytes(demo.read_bytes(), demo.name)
    print_report(projs, dump_nwl=True)
    out = capsys.readouterr().out
    assert "=== LD/NWL Topology: MotorStarter" in out
    assert "=== CFC Topology: FlowSignalChain" in out
    assert "Block [" in out and "Wire " in out
    assert "=== SFC Topology: BatchCycle" in out
    assert "[INIT]" in out and "Trans " in out


def test_cli_nwl_filter_scopes_cfc_and_sfc(capsys: pytest.CaptureFixture[str]) -> None:
    """``--nwl-pou`` filters CFC and SFC deep-dive sections just like LD/NWL."""
    demo = DEMOS_DIR / "packaging_line.export"
    projs = inspect_bytes(demo.read_bytes(), demo.name)
    print_report(projs, dump_nwl=True, nwl_filter="BatchCycle")
    out = capsys.readouterr().out
    assert "=== SFC Topology: BatchCycle" in out
    assert "=== CFC Topology: FlowSignalChain" not in out
    assert "=== LD/NWL Topology: MotorStarter" not in out
