"""CLI target expansion tests: nested directories stop at FBS roots."""

from __future__ import annotations

import pathlib

from open_co3.cli.main import _expand_dir

EXP_BODY = (
    b"PROGRAM PLC_PRG\nVAR\n gA : BOOL;\nEND_VAR\n"
    b"(* @END_DECLARATION := '0' *)\ngA := TRUE;\n"
)


def _write_exp(path: pathlib.Path) -> None:
    path.write_bytes(EXP_BODY)


def test_expand_dir_recurses_into_nested_subdirs(tmp_path: pathlib.Path) -> None:
    top = tmp_path / "Top"
    (top / "Nested" / "Deep").mkdir(parents=True)
    _write_exp(top / "top.exp")
    _write_exp(top / "Nested" / "mid.exp")
    _write_exp(top / "Nested" / "Deep" / "deep.exp")
    got = [p.relative_to(tmp_path).as_posix() for p in _expand_dir(top)]
    assert got == ["Top/Nested/Deep/deep.exp", "Top/Nested/mid.exp", "Top/top.exp"]


def test_expand_dir_stops_at_fbs_roots(tmp_path: pathlib.Path) -> None:
    top = tmp_path / "Top"
    fbs_root = top / "Conveyor.fbsproj"
    (fbs_root / "LogicalObjects").mkdir(parents=True)
    _write_exp(top / "side.exp")
    _write_exp(fbs_root / "LogicalObjects" / "PLC_PRG.st")
    got = [p.relative_to(tmp_path).as_posix() for p in _expand_dir(top)]
    # the FBS root is kept whole; its inner .st file is NOT expanded out
    assert got == ["Top/Conveyor.fbsproj", "Top/side.exp"]


def test_expand_dir_orders_deterministically(tmp_path: pathlib.Path) -> None:
    for name in ("b.exp", "a.exp", "c.exp"):
        _write_exp(tmp_path / name)
    (tmp_path / "sub").mkdir()
    _write_exp(tmp_path / "sub" / "d.exp")
    got = [p.relative_to(tmp_path).as_posix() for p in _expand_dir(tmp_path)]
    assert got == ["a.exp", "b.exp", "c.exp", "sub/d.exp"]


def test_expand_dir_depth_cap_survives_symlink_cycles(tmp_path: pathlib.Path) -> None:
    (tmp_path / "loop").mkdir()
    try:
        (tmp_path / "loop" / "self").symlink_to(tmp_path / "loop", target_is_directory=True)
    except OSError:  # pragma: no cover - platforms without symlink support
        return
    assert _expand_dir(tmp_path / "loop") == []
