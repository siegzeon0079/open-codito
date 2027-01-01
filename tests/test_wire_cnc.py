"""Regression tests for V3 wire decoding of CNC projects (double/float fields)."""

from __future__ import annotations

import pathlib
import struct
import xml.etree.ElementTree as ET

import pytest

from open_co3.inspect import inspect_path
from open_co3.render import export_svgs
from open_co3.v3 import wire

CNC_SAMPLES = (
    "CNC01_direct",
    "CNC02_online",
    "CNC05_File",
    "CNC06_File_3DPath",
    "CNC08_AdditionalAxes",
    "CNC13_ReadInterpolatorState",
    "CNC15_LargeGCode",
    "CNC_File",
    "CNC_File_3DPath",
    "CNCdirect",
    "CNConline",
)

SAMPLES_DIR = pathlib.Path(__file__).resolve().parent.parent / "Samples" / "official samples"


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _wrap(payload: bytes) -> bytes:
    return wire.DESER_MAGIC + b"\x00" * 12 + struct.pack("<I", len(payload)) + payload


def test_zero_schema_id_is_null_sentinel() -> None:
    # Schema id 0 is an inline null/empty-object sentinel: consume only the
    # varint and keep the following byte for the next field.
    value, pos = wire.read_value(b"\x0f\x00\x01", 1, 0x0F, None, {}, {})
    assert value is None
    assert pos == 2


def test_nested_zero_schema_id_preserves_cursor() -> None:
    schemas = {1: ("Holder", [("Child", 0x0F, None), ("Flag", 0x01, None)])}
    payload = b"\x0f" + _varint(1) + b"\x00\x01"
    value = wire.deserialize(_wrap(payload), schemas, {})
    assert value == {"_type": "Holder", "Child": None, "Flag": True}


def test_double_and_float_wire_types_keep_cursor_synced() -> None:
    # 0x06 is an 8-byte IEEE-754 double (CNC axis positions/accelerations);
    # 0x07 is a 4-byte float. Mis-sizing either desynchronizes the stream and
    # surfaces as a bogus schema id 0 KeyError deeper in the object tree.
    schemas = {
        7: (
            "AxisSettings",
            [
                ("Acceleration", 0x06, None),
                ("Angle", 0x07, None),
                ("Enabled", 0x01, None),
            ],
        )
    }
    payload = (
        b"\x0f"
        + _varint(7)
        + struct.pack("<d", 100.0)
        + struct.pack("<f", 45.5)
        + b"\x01"
    )
    value = wire.deserialize(_wrap(payload), schemas, {})
    assert value == {"_type": "AxisSettings", "Acceleration": 100.0, "Angle": 45.5, "Enabled": True}


@pytest.mark.parametrize("stem", CNC_SAMPLES)
def test_cnc_project_parses_with_pous_and_valid_svgs(
    stem: str, tmp_path: pathlib.Path
) -> None:
    path = SAMPLES_DIR / f"{stem}.project"
    if not path.exists():
        pytest.skip(f"sample not present: {path}")

    summaries = inspect_path(path)
    assert len(summaries) == 1
    summary = summaries[0]
    assert summary.format_kind == "v3_zip_project"
    assert summary.warnings == []
    assert summary.pous

    svg_dir = tmp_path / stem
    written = export_svgs([summary], str(svg_dir))
    assert written
    for fname in written:
        svg = (svg_dir / fname).read_text(encoding="utf-8")
        root = ET.fromstring(svg)
        assert root.tag.endswith("svg")
