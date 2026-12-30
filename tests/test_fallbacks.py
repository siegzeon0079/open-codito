"""Fallback behavior: .package ZIPs, UTF-16 .opt files, .compileinfo, stubs."""

from __future__ import annotations

import io
import json
import struct
import zipfile

import pytest

from open_co3.detect import UnsupportedFormatError
from open_co3.inspect import inspect_path
from open_co3.v3.fallback import (
    classify_opt_file,
    classify_package_zip,
    parse_compileinfo_strings,
)


def varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


class TestPackageZip:
    def test_classify_with_manifest(self) -> None:
        manifest = {"Title": "ACME Library Pack", "Version": "1.2.3.0", "Entries": [{"x": 1}, {"y": 2}]}
        data = zip_bytes({"Package/Package.json": json.dumps(manifest).encode()})
        summary = classify_package_zip(data, "AcmePack.package")
        assert summary.format_kind == "v3_package_zip"
        assert summary.ide_version == "1.2.3.0"
        assert summary.meta["package_title"] == "ACME Library Pack"
        assert summary.meta["package_entries"] == 2
        assert summary.warnings  # classified with a warning, never a failure

    def test_classify_without_manifest(self) -> None:
        data = zip_bytes({"readme.txt": b"hello"})
        summary = classify_package_zip(data, "AcmePack.package")
        assert summary.format_kind == "v3_package_zip"
        assert any("manifest" in w.lower() for w in summary.warnings)

    def test_inspect_routes_package(self, tmp_path) -> None:
        data = zip_bytes({"Package/Package.json": b'{"Title": "Pack", "Version": "9.9.9.9"}'})
        fp = tmp_path / "MyLib.package"
        fp.write_bytes(data)
        summaries = inspect_path(fp)
        assert summaries[0].format_kind == "v3_package_zip"


class TestOptFile:
    def test_utf16_le_with_bom(self) -> None:
        raw = "Global\nGUID={33ed8923-bd14-4b93-8da9-5d9108c53235}\n".encode("utf-16-le")
        raw = b"\xff\xfe" + raw
        summary = classify_opt_file(raw, "Project-AllUsers.opt")
        assert summary.format_kind == "codesys_opt_file"
        assert summary.meta["encoding"] == "utf-16-le"
        assert summary.meta["settings_lines"] == 2
        assert summary.warnings and "UTF-16" in summary.warnings[0]

    def test_non_utf16_still_classifies(self) -> None:
        summary = classify_opt_file(b"plain latin1 options", "Project.opt")
        assert summary.format_kind == "codesys_opt_file"
        assert any("not UTF-16" in w for w in summary.warnings)

    def test_inspect_routes_opt(self, tmp_path) -> None:
        fp = tmp_path / "Project-david-DESKTOP.opt"
        fp.write_bytes(b"\xff\xfe" + "Options\n".encode("utf-16-le"))
        summaries = inspect_path(fp)
        assert summaries[0].format_kind == "codesys_opt_file"
        assert summaries[0].warnings


class TestCompileinfo:
    def test_strings_facts(self) -> None:
        entries = {
            1: b"Standard, 3.5.12.0 (3S-Smart Software Solutions)",
            2: b"IECSFC",
            3: b"Code x86 32bit",
            4: b"MyStep__to__MyTrans",
        }
        strtab = bytearray()
        for sid, raw in entries.items():
            strtab += varint(sid) + varint(len(raw)) + raw
        data = struct.pack("<IIIIIH", 0x28092002, 0, len(strtab), 1000, 5000, 0) + bytes(strtab)
        facts = parse_compileinfo_strings(data)
        assert facts["string_count"] == 4
        assert facts["code_bytes"] == 1000
        assert facts["body_bytes"] == 5000
        assert facts["target_arch"] == "Code x86 32bit"
        assert facts["libraries"] == ["Standard, 3.5.12.0 (3S-Smart Software Solutions)"]
        assert facts["has_sfc"] is True
        assert facts["sfc_transitions"] == ["MyStep__to__MyTrans"]

    def test_bad_magic_raises(self) -> None:
        with pytest.raises(ValueError, match="magic"):
            parse_compileinfo_strings(b"\x00" * 32)


class TestGracefulStubs:
    def test_git_lfs_pointer(self, tmp_path) -> None:
        fp = tmp_path / "blob.project"
        fp.write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 123\n")
        summary = inspect_path(fp)[0]
        assert summary.format_kind == "git_lfs_pointer"
        assert "Git LFS pointer" in summary.warnings[0]

    def test_7z_stub(self, tmp_path) -> None:
        fp = tmp_path / "archive.7z"
        fp.write_bytes(b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32)
        summary = inspect_path(fp)[0]
        assert summary.format_kind == "unsupported_7z"
        assert "external .7z extraction" in summary.warnings[0]

    def test_rar_stub(self, tmp_path) -> None:
        fp = tmp_path / "archive.rar"
        fp.write_bytes(b"Rar!\x1a\x07\x01\x00" + b"\x00" * 16)
        summary = inspect_path(fp)[0]
        assert summary.format_kind == "unsupported_rar"

    def test_archive_fallback(self, tmp_path) -> None:
        inner = zip_bytes(
            {
                "Device.installationConfiguration": json.dumps(
                    {"Version": "3.5.14.10", "Packages": [{"Name": "p1"}, {"Name": "p2"}]}
                ).encode()
            }
        )
        fp = tmp_path / "bundle.projectarchive"
        fp.write_bytes(inner)
        summary = inspect_path(fp)[0]
        assert summary.format_kind == "v3_archive_fallback"
        assert summary.ide_version == "3.5.14.10"
        assert summary.meta["installed_packages"] == 2

    def test_truly_unknown_raises(self, tmp_path) -> None:
        fp = tmp_path / "mystery.dbc"
        fp.write_bytes(b"VERSION \"some can database\"\n")
        with pytest.raises(UnsupportedFormatError):
            inspect_path(fp)
