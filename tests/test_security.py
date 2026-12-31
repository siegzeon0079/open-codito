"""Security hardening: zip bombs, path traversal, nesting depth, XML guards."""

from __future__ import annotations

import io
import pathlib
import zipfile

import pytest

import open_co3.fbs.folder as fbs_folder
from open_co3.fbs.folder import _decode_taskconfig, parse_fbs_folder, parse_fbs_zip
from open_co3.inspect import inspect_bytes
from open_co3.safe_io import MAX_XML_BYTES, UnsafeArchive, ZipPolicy, safe_zipfile
from open_co3.v3.compiled_lib import parse_lmd_html_docs
from open_co3.xml.helpers import reject_unsafe_xml
from open_co3.xml.plcopen import parse_plcopen_xml
from open_co3.xml.symbol_config import parse_symbol_config_xml

CLEAN_PLCOPEN_XML = (
    b"<?xml version='1.0'?><project><types><pous>"
    b"<pou name='PLC_PRG' pouType='program'><body><ST><xhtml>count := count + 1;</xhtml></ST></body></pou>"
    b"</pous></types></project>"
)


def _zip_bytes(members: dict[str, bytes], *, compress: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compress) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_zip_bomb_ratio_rejected() -> None:
    bomb = b"\x00" * (5 * 1024 * 1024)  # ~5 MiB of zeros -> ~1000:1 deflate ratio
    data = _zip_bytes({"bomb.bin": bomb})
    with (
        safe_zipfile(io.BytesIO(data), "evil.project") as zf,
        pytest.raises(UnsafeArchive, match="compression ratio"),
    ):
        zf.read("bomb.bin")


def test_member_size_cap() -> None:
    data = _zip_bytes({"big.bin": b"x" * 4096}, compress=zipfile.ZIP_STORED)
    policy = ZipPolicy(max_member_bytes=1024)
    with (
        safe_zipfile(io.BytesIO(data), "evil.project", policy=policy) as zf,
        pytest.raises(UnsafeArchive, match="declares"),
    ):
        zf.read("big.bin")


def test_safe_zip_open_enforces_member_size_cap() -> None:
    data = _zip_bytes({"big.bin": b"x" * 4096}, compress=zipfile.ZIP_STORED)
    policy = ZipPolicy(max_member_bytes=1024)
    with safe_zipfile(io.BytesIO(data), "evil.project", policy=policy) as zf:
        with pytest.raises(UnsafeArchive, match="declares"):
            zf.read("big.bin")
        with pytest.raises(UnsafeArchive, match="declares"):
            zf.open("big.bin")
        with pytest.raises(ValueError, match="read mode"):
            zf.open("big.bin", mode="w")


def test_total_decompressed_cap() -> None:
    data = _zip_bytes({"a.bin": b"x" * 600, "b.bin": b"x" * 600}, compress=zipfile.ZIP_STORED)
    policy = ZipPolicy(max_member_bytes=1024, max_total_bytes=1024)
    with safe_zipfile(io.BytesIO(data), "evil.project", policy=policy) as zf:
        assert zf.read("a.bin") == b"x" * 600
        with pytest.raises(UnsafeArchive, match="total decompressed"):
            zf.read("b.bin")


@pytest.mark.parametrize("name", ["../evil.txt", "/abs/evil.txt", "C:\\evil.txt", "..\\evil", "a/../../b"])
def test_path_traversal_member_names_rejected(name: str) -> None:
    data = _zip_bytes({name: b"x"})
    with pytest.raises(UnsafeArchive):
        safe_zipfile(io.BytesIO(data), "evil.zip")


def test_archive_nesting_depth_rejected() -> None:
    data = _zip_bytes({"inner.bin": b"x"})
    policy = ZipPolicy(max_depth=2)
    with pytest.raises(UnsafeArchive, match="nesting"):
        safe_zipfile(io.BytesIO(data), "bundle.zip", depth=3, policy=policy)


def test_valid_archive_still_readable() -> None:
    data = _zip_bytes({"ok.txt": b"hello", "sub/nested.txt": b"world"})
    with safe_zipfile(io.BytesIO(data), "ok.project") as zf:
        assert zf.read("ok.txt") == b"hello"
        assert zf.read("sub/nested.txt") == b"world"


def test_fbs_zip_rejects_traversal_members() -> None:
    data = _zip_bytes(
        {"ProjectInfo.json": b"{}", "../evil.prg.st": b"PROGRAM Dummy\nEND_PROGRAM"},
    )
    with pytest.raises(UnsafeArchive):
        parse_fbs_zip(data, "evil.fbslibpack")


def test_fbs_folder_skips_symlink_and_oversized_files(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "linked.fbsproj"
    root.mkdir()
    outside = tmp_path / "outside.prg.st"
    outside.write_text("PROGRAM Leaked\nsecret_value := 123;\nEND_PROGRAM", encoding="utf-8")
    (root / "Linked.prg.st").symlink_to(outside)
    monkeypatch.setattr(fbs_folder, "MAX_FBS_FILE_BYTES", 32)
    (root / "TooLarge.prg.st").write_bytes(b"x" * 33)

    summary = parse_fbs_folder(root, root.name)

    assert summary.pous == []
    assert "secret_value" not in repr(summary)
    assert any("symlink" in warning.lower() for warning in summary.warnings)
    assert any("file cap" in warning.lower() for warning in summary.warnings)


def test_lmd_docs_reject_nested_bomb() -> None:
    inner = _zip_bytes({"doc.html": b"\x00" * (5 * 1024 * 1024)})
    with pytest.raises(UnsafeArchive):
        parse_lmd_html_docs(inner)


def test_inspect_rejects_zip_bomb_member() -> None:
    data = _zip_bytes({"evil.project": b"\x00" * (5 * 1024 * 1024)})
    with pytest.raises(UnsafeArchive):
        inspect_bytes(data, "bundle.zip")


def test_billion_laughs_rejected_with_warning() -> None:
    doc = (
        b"<?xml version='1.0'?><!DOCTYPE lolz ["
        b"<!ENTITY lol 'lol'>"
        b"<!ENTITY lol1 '&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;'>"
        b"<!ENTITY lol2 '&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;'>"
        b"]><project>&lol2;</project>"
    )
    summary = parse_plcopen_xml(doc, "evil.xml")
    assert summary.format_kind == "plcopen_xml"
    assert any("DTD/ENTITY" in w for w in summary.warnings)
    assert summary.pous == []


def test_xxe_external_entity_rejected() -> None:
    doc = (
        b"<?xml version='1.0'?><!DOCTYPE project ["
        b"<!ENTITY xxe SYSTEM 'file:///etc/passwd'>]>"
        b"<project>&xxe;</project>"
    )
    assert "DTD/ENTITY" in reject_unsafe_xml(doc, "evil.xml")


def test_utf16_xml_doctype_and_entity_rejected() -> None:
    doc = (
        "<?xml version='1.0' encoding='UTF-16'?>"
        "<!DOCTYPE project [<!ENTITY value 'expanded'>]>"
        "<project><types><pous/></types><value>&value;</value></project>"
    ).encode("utf-16")

    assert "DTD/ENTITY" in reject_unsafe_xml(doc, "utf16.xml")
    summary = parse_plcopen_xml(doc, "utf16.xml")
    assert any("DTD/ENTITY" in warning for warning in summary.warnings)


def test_oversized_xml_rejected_gracefully() -> None:
    doc = b"<project>" + b" " * (MAX_XML_BYTES + 1)
    assert "size cap" in reject_unsafe_xml(doc, "huge.xml")
    summary = parse_plcopen_xml(doc, "huge.xml")
    assert summary.warnings and "size cap" in summary.warnings[0]


def test_clean_plcopen_xml_still_parses() -> None:
    summary = parse_plcopen_xml(CLEAN_PLCOPEN_XML, "ok.xml")
    assert not summary.warnings
    assert summary.pous and summary.pous[0].name == "PLC_PRG"


def test_symbol_config_doctype_rejected() -> None:
    doc = b"<?xml version='1.0'?><!DOCTYPE Symbolconfiguration [<!ENTITY e 'x'>]><Symbolconfiguration/>"
    summary = parse_symbol_config_xml(doc, "evil.xml")
    assert any("DTD/ENTITY" in w for w in summary.warnings)


def test_fbs_taskconfig_doctype_rejected() -> None:
    data = b"<?xml version='1.0'?><!DOCTYPE task [<!ENTITY e 'x'>]><task/>"
    task = _decode_taskconfig(data, "MainTask")
    assert task.name == "MainTask"
    assert task.calls == []
