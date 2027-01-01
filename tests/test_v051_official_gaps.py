"""v0.5.1 Part A: SFC actions, Transitions, CFC elements, devices, NVL, recovery."""

from __future__ import annotations

import io
import pathlib
import zipfile
from typing import Any

import pytest

from open_co3.detect import UnsupportedFormatError
from open_co3.inspect import inspect_path
from open_co3.render.sfc_st import sfc_to_st
from open_co3.v3 import cfc, guids, sfc, zip_project

SAMPLES_DIR = pathlib.Path(__file__).resolve().parent.parent / "Samples" / "official samples"
VISU_DEMO = SAMPLES_DIR / "Wave 1" / "VisuDemoV3.projectarchive"


def _build_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("__shared_data_storage_string_table__.auxiliary", b"\x00")
        zf.writestr("__shared_data_storage_schema_table__.auxiliary", b"\x00")
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _binary_project(
    entries: list[tuple[str, str, str, str, dict[str, Any] | None, dict[str, Any] | None]],
) -> tuple[bytes, dict[bytes, Any]]:
    files: dict[str, bytes] = {}
    payloads: dict[bytes, Any] = {}
    for guid, name, tguid, parent, obj, extra in entries:
        meta: dict[str, Any] = {"Name": name, "TypeGuid": tguid, "ParentGuid": parent}
        if extra:
            meta.update(extra)
        mraw = ("meta:" + guid).encode()
        payloads[mraw] = meta
        files[guid + ".meta"] = mraw
        if obj is not None:
            oraw = ("obj:" + guid).encode()
            payloads[oraw] = obj
            files[guid + ".object"] = oraw
    return _build_zip(files), payloads


def _parse_binary(
    monkeypatch: pytest.MonkeyPatch,
    entries: list[tuple[str, str, str, str, dict[str, Any] | None, dict[str, Any] | None]],
    *,
    recover: bool = False,
) -> Any:
    data, payloads = _binary_project(entries)

    def fake_deserialize(raw: bytes, schemas: Any, st: Any) -> Any:
        if raw in payloads:
            return payloads[raw]
        raise ValueError("unexpected test payload")

    monkeypatch.setattr(zip_project, "deserialize", fake_deserialize)
    return zip_project.parse_v3_zip_project(
        data, "Synthetic.project", recover_strings=recover
    )


def _textdoc(text: str) -> dict[str, Any]:
    return {"TextDocument": {"TextBlobForSerialisation": text}}


def _st_impl(text: str) -> dict[str, Any]:
    return {"_type": guids.V3_IMPL_ST, "TextBlobForSerialisation": text}


def test_sfc_step_action_attributes_and_container() -> None:
    root = {
        "_type": guids.SFC_TYPE_CONTAINER,
        "ElementList": {
            "InnerList": [
                {
                    "_type": guids.SFC_TYPE_STEP,
                    "Id": "s1",
                    "Attributes": [
                        {"AttributeId": "38391c6d-0000", "Value": {"Value": "Work"}},
                        {"AttributeId": "700a583f-0000", "Value": {"Value": "MainAct"}},
                        {"AttributeId": "a6b08bd8-0000", "Value": {"Value": "EntryAct"}},
                        {"AttributeId": "a2621e18-0000", "Value": {"Value": "ExitAct"}},
                    ],
                    "ElementList": {"InnerList": []},
                }
            ]
        },
    }
    decoded = sfc.decode_sfc({"Root": root})
    step = decoded["steps"][0]
    assert step["name"] == "Work"
    assert step["actions"] == [
        {"qualifier": "N", "duration": "", "target": "MainAct"},
        {"qualifier": "E", "duration": "", "target": "EntryAct"},
        {"qualifier": "X", "duration": "", "target": "ExitAct"},
    ]
    lowered = sfc_to_st(decoded, "S")
    assert "MainAct();" in lowered
    assert "EntryAct();" in lowered
    assert "ExitAct();" in lowered


def test_binary_transition_child_pou_st_and_cfc(monkeypatch: pytest.MonkeyPatch) -> None:
    cfc_impl = {
        "_type": guids.V3_IMPL_CFC,
        "CanvasWidth": 200,
        "Items": {
            "InnerList": [
                {
                    "_type": guids.CFC_TYPE_INPUT_ELEMENT,
                    "Id": "i1",
                    "Text": {"Text": "bReady"},
                    "Output": {"Id": 1},
                    "Bounds": "0,0",
                },
                {
                    "_type": guids.CFC_TYPE_OUTPUT_ELEMENT,
                    "Id": "o1",
                    "Text": {"Text": "bDone"},
                    "Input": {"Id": 2},
                    "Bounds": "10,0",
                },
                {
                    "_type": guids.CFC_TYPE_CONNECTION,
                    "SourcePinId": 1,
                    "DestPinId": 2,
                },
            ]
        },
    }
    summary = _parse_binary(
        monkeypatch,
        [
            (
                "p1",
                "Main",
                guids.V3_TYPE_POU,
                "",
                {
                    "Interface": _textdoc("PROGRAM Main\nEND_PROGRAM"),
                    "Implementation": _st_impl(""),
                },
                None,
            ),
            (
                "t1",
                "NoError",
                guids.V3_TYPE_TRANSITION,
                "p1",
                {"Implementation": _st_impl("NOT bError;")},
                None,
            ),
            (
                "t2",
                "Ready",
                guids.V3_TYPE_TRANSITION,
                "p1",
                {"Implementation": cfc_impl},
                None,
            ),
        ],
    )
    by_name = {p.name: p for p in summary.pous}
    err = by_name["Main.NoError"]
    assert (err.pou_type, err.member_kind, err.parent_pou, err.language) == (
        "transition",
        "Transition",
        "Main",
        "ST",
    )
    assert err.st_code == "NOT bError;"
    ready = by_name["Main.Ready"]
    assert ready.member_kind == "Transition" and ready.language == "CFC"
    assert ready.cfc and len(ready.cfc["wires"]) == 1
    assert {"name": "NoError", "kind": "transition", "parent": "Main"} in summary.meta[
        "oop_members"
    ]


def test_cfc_empty_box_pin_names_fall_back_to_numbered_pins() -> None:
    items = [
        {
            "_type": guids.CFC_TYPE_BOX_ELEMENT,
            "Id": "b1",
            "Inputs": {"InnerList": [{"Id": 1}]},
            "Outputs": {"InnerList": [{"Id": 2}]},
            "Texts": {"InnerList": [{"Text": ""}, {"Text": ""}, {"Text": "ADR"}, {"Text": ""}]},
        },
        {"_type": guids.CFC_TYPE_CONNECTION, "SourcePinId": 2, "DestPinId": 1},
    ]
    result = cfc.decode_cfc({"Items": {"InnerList": items}})
    assert result["wires"][0]["from_pin"] == "OUT1"
    assert result["wires"][0]["to_pin"] == "IN1"


def test_nvl_gvl_type_decodes_interface(monkeypatch: pytest.MonkeyPatch) -> None:
    summary = _parse_binary(
        monkeypatch,
        [
            (
                "n1",
                "NVL",
                guids.V3_TYPE_NVL,
                "",
                {"Interface": _textdoc("VAR_GLOBAL\n x : INT;\nEND_VAR")},
                None,
            )
        ],
    )
    assert [v.name for v in summary.gvls["NVL"]] == ["x"]


def test_device_tree_metadata_populated(monkeypatch: pytest.MonkeyPatch) -> None:
    summary = _parse_binary(
        monkeypatch,
        [
            (
                "d1",
                "PLC",
                guids.V3_TYPE_DEVICE,
                "00000000-0000-0000-0000-000000000000",
                None,
                {
                    "Guid": "d1",
                    "Properties": {
                        "p1": {
                            "DeviceIdentification": {
                                "Id": "0000 0001",
                                "Type": 4096,
                            }
                        }
                    },
                },
            ),
            (
                "d2",
                "Axis",
                guids.V3_TYPE_DEVICE_ALT,
                "d1",
                None,
                {"Guid": "d2", "Properties": {"p2": {"ModuleType": 1279}}},
            ),
        ],
    )
    assert summary.meta["devices"] == [
        {"name": "PLC", "parent": "", "device_id": "0000 0001", "type": 4096},
        {"name": "Axis", "parent": "PLC", "device_id": "d2", "type": 1279},
    ]


def test_task_core_surfaced(monkeypatch: pytest.MonkeyPatch) -> None:
    summary = _parse_binary(
        monkeypatch,
        [
            (
                "task1",
                "MainTask",
                guids.V3_TYPE_TASK,
                "",
                {
                    "Kindoftask": "Cyclic",
                    "Priority": "1",
                    "Interval": {"Interval": "T#10ms"},
                    "Core": 2,
                    "PouList": [{"Name": "PLC_PRG"}],
                },
                None,
            )
        ],
    )
    task = summary.tasks[0]
    assert task.core == "2"
    assert task.calls == ["PLC_PRG"]


def test_recover_skips_interface_property_accessors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    blank = {
        "Interface": _textdoc(""),
        "Implementation": _st_impl(""),
    }
    summary = _parse_binary(
        monkeypatch,
        [
            (
                "i1",
                "IThing",
                guids.V3_TYPE_INTERFACE,
                "",
                {"Interface": _textdoc("INTERFACE IThing")},
                None,
            ),
            (
                "p1",
                "Value",
                guids.V3_TYPE_PROPERTY,
                "i1",
                {"Interface": _textdoc("PROPERTY Value : INT")},
                None,
            ),
            (
                "a1",
                "Get",
                guids.V3_TYPE_ITF_PROP_ACCESSOR,
                "p1",
                blank,
                None,
            ),
            ("m1", "Main", guids.V3_TYPE_POU, "", blank, None),
        ],
        recover=True,
    )
    assert not any("IThing.Value.Get" in w for w in summary.warnings)
    assert any("'Main'" in w for w in summary.warnings)
    assert summary.meta["recovered_strings"]["blank_pous"] == ["Main"]


def test_visu_demo_v3_sfc_actions_and_transitions() -> None:
    if not VISU_DEMO.exists():
        pytest.skip(f"sample not present: {VISU_DEMO}")
    summary = inspect_path(VISU_DEMO, recover_strings=True)[0]
    steps = [
        step for pou in summary.pous if isinstance(pou.sfc, dict)
        for step in pou.sfc.get("steps") or []
    ]
    assert len(steps) == 19
    assert all(step.get("actions") for step in steps)
    vor = next(step for step in steps if step["name"] == "VOR")
    assert {"qualifier": "N", "duration": "", "target": "VOR_Action"} in vor["actions"]
    assert {"qualifier": "E", "duration": "", "target": "VOR_Entry"} in vor["actions"]
    transitions = {p.name: p for p in summary.pous if p.pou_type == "transition"}
    assert {
        f"Main.{name}"
        for name in (
            "NoError",
            "Disabled",
            "Stopped",
            "Error",
            "Powered",
            "RatioSet",
            "PositionSet",
        )
    } <= set(transitions)
    assert all(p.member_kind == "Transition" for p in transitions.values())
    load = next(p for p in summary.pous if p.name == "LoadPalett")
    lowered = sfc_to_st(load.sfc, load.name)
    assert "INIT_Action();" in lowered
    assert "BEREIT_Action();" in lowered


def test_official_samples_warnings_and_devices() -> None:
    if not SAMPLES_DIR.exists():
        pytest.skip(f"sample directory not present: {SAMPLES_DIR}")
    total_warnings = 0
    device_projects = 0
    v3_projects = 0
    for path in sorted(SAMPLES_DIR.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in (
            ".project",
            ".library",
            ".projectarchive",
        ):
            continue
        try:
            summaries = inspect_path(path, recover_strings=True)
        except UnsupportedFormatError:
            continue
        for summary in summaries:
            total_warnings += len(summary.warnings)
            if summary.format_kind == "v3_zip_project":
                v3_projects += 1
                if summary.meta.get("devices"):
                    device_projects += 1
    assert total_warnings <= 5
    assert v3_projects == 122
    assert device_projects == 116
