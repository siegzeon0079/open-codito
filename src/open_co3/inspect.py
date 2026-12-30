"""Central recursive format dispatcher.

Routes raw bytes to the right parser, recursing into bundles/archives and
degrading gracefully (classify-with-warning) for ``.package`` ZIPs and
UTF-16 ``.opt`` files.
"""

from __future__ import annotations

import io
import json
import pathlib
import uuid
import xml.etree.ElementTree as ET

from .detect import (
    GIT_LFS_MAGIC,
    RAR_MAGIC,
    SEVEN_ZIP_MAGIC,
    FormatKind,
    UnsupportedFormatError,
    is_v3_zip_project,
    looks_like_xml,
    sniff_xml_kind,
)
from .fbs import is_fbs_root, looks_like_fbs_zip, parse_fbs_folder, parse_fbs_zip
from .ir.models import ProjectSummary
from .safe_io import SafeZipFile
from .v3.fallback import classify_opt_file, classify_package_zip, parse_compileinfo_strings
from .v3.guids import CODESYS_V3_LIB_GUID, CODESYS_V3_PROJECT_GUID
from .v3.zip_project import parse_v3_zip_project
from .v23.exp_parser import parse_v23_exp
from .v23.pro_parser import parse_v23_pro
from .xml.native_export import parse_codesys_v3_export
from .xml.plcopen import parse_plcopen_xml
from .xml.symbol_config import parse_symbol_config_xml

_ENCRYPTED_GUIDS = (CODESYS_V3_PROJECT_GUID, CODESYS_V3_LIB_GUID)


def _summmary_stub(source: str, kind: FormatKind, warning: str) -> ProjectSummary:
    s = ProjectSummary(source=source, format_kind=str(kind))
    s.warnings.append(warning)
    return s


def inspect_bytes(
    raw: bytes, source: str, recover_strings: bool = False, depth: int = 0
) -> list[ProjectSummary]:
    """Inspect one payload; returns one summary per contained project view."""
    # Git LFS pointer stub
    if raw.startswith(GIT_LFS_MAGIC):
        return [
            _summmary_stub(
                source,
                FormatKind.GIT_LFS_POINTER,
                f"{source} ({len(raw)} B) is a Git LFS pointer stub, not the binary payload",
            )
        ]

    # Unsupported outer archive formats (.7z / .rar)
    if raw.startswith(SEVEN_ZIP_MAGIC) or raw.startswith(RAR_MAGIC):
        ext = ".7z" if raw.startswith(b"7z") else ".rar"
        return [
            _summmary_stub(
                source,
                FormatKind(f"unsupported_{ext[1:]}"),
                f"{source} ({len(raw):,} B) requires external {ext} extraction (not stdlib)",
            )
        ]

    # Raw XML
    if looks_like_xml(raw):
        try:
            kind = sniff_xml_kind(raw)
            if kind is FormatKind.PLCOPEN_XML:
                return [parse_plcopen_xml(raw, source)]
            if kind is FormatKind.SYMBOL_CONFIG_XML:
                return [parse_symbol_config_xml(raw, source)]
            if kind is FormatKind.NATIVE_EXPORT_XML:
                return [parse_codesys_v3_export(raw, source)]
        except ET.ParseError as exc:
            return [
                _summmary_stub(
                    source,
                    FormatKind.MALFORMED_XML,
                    f"{pathlib.Path(source).name} ({len(raw):,} B) is truncated or malformed XML: {exc}",
                )
            ]

    # Raw V2.3 .pro / .lib
    if raw.startswith(b"CoDeSys+"):
        fk = "codesys_v23_lib" if source.lower().endswith(".lib") else "codesys_v23_pro"
        return [parse_v23_pro(raw, source, format_kind=fk)]

    # Raw V2.3 .EXP text export
    if source.lower().endswith(".exp"):
        return [parse_v23_exp(raw, source)]

    # UTF-16 / binary .opt options files: classify with a warning, never fail
    if source.lower().endswith(".opt"):
        return [classify_opt_file(raw, source)]

    # CODESYS File-Based Storage: .fbsws JSON workspace stub
    if source.lower().endswith(".fbsws"):
        return [
            _summmary_stub(
                source,
                FormatKind.FBS_WORKSPACE,
                f"{pathlib.Path(source).name} is a File-Based Storage workspace JSON; "
                "inspect its member .fbsproj/.fbslib folders directly",
            )
        ]

    # Standalone encrypted CODESYS V3 .project / .library / .compiled-library-v3
    if len(raw) >= 16 and not raw.startswith(b"PK\x03\x04"):
        g = uuid.UUID(bytes_le=raw[:16])
        if g in _ENCRYPTED_GUIDS:
            kind = "v3_encrypted_project" if g == CODESYS_V3_PROJECT_GUID else "v3_encrypted_lib"
            return [
                _summmary_stub(
                    source,
                    FormatKind(kind),
                    f"{pathlib.Path(source).name} ({len(raw):,} B) is encrypted CODESYS V3 binary ({g})",
                )
            ]

    # ZIP / .projectarchive / unencrypted ZIP .project or .compiled-library / .package
    if raw.startswith(b"PK\x03\x04"):
        return _inspect_zip(raw, source, recover_strings=recover_strings, depth=depth)

    raise UnsupportedFormatError(f"Unsupported file format: {source}")


def _inspect_zip(
    raw: bytes, source: str, recover_strings: bool = False, depth: int = 0
) -> list[ProjectSummary]:
    results: list[ProjectSummary] = []
    with SafeZipFile(io.BytesIO(raw), source, depth=depth) as zf:
        if is_v3_zip_project(zf):
            return [parse_v3_zip_project(raw, source, recover_strings=recover_strings, depth=depth)]

        names = zf.namelist()

        # Zipped CODESYS File-Based Storage tree (or .fbslibpack bundle)
        if looks_like_fbs_zip(names, source):
            return [parse_fbs_zip(raw, source, depth=depth)]

        # V2.3 .pro / .lib inside a zip
        pro_entries = [n for n in sorted(names) if n.lower().endswith(".pro")]
        if pro_entries:
            for pn in pro_entries:
                results.append(parse_v23_pro(zf.read(pn), f"{source}::{pn}"))
            return results
        exp_entries = [n for n in sorted(names) if n.lower().endswith(".exp")]
        if exp_entries and not any(
            n.lower().endswith((".project", ".projectarchive")) for n in names
        ):
            for en in exp_entries:
                results.append(parse_v23_exp(zf.read(en), f"{source}::{en}"))
            return results

        # CODESYS .package ZIP: classify with a warning instead of failing
        pkg_manifests = [
            n
            for n in names
            if n.lower() == "package.json" or n.lower() == "package/package.json" or n.lower().endswith("/package.json")
        ]
        if source.lower().endswith(".package") or pkg_manifests:
            return [classify_package_zip(raw, source)]

        # Outer bundle with nested .projectarchive or unencrypted V3 binaries
        nested_archives = [n for n in sorted(names) if n.lower().endswith(".projectarchive")]
        unenc_v3_entries: list[tuple[str, bytes]] = []
        enc_v3_entries: list[tuple[str, bytes, uuid.UUID]] = []
        for n in sorted(names):
            nl = n.lower()
            if nl.endswith((".project", ".compiled-library", ".library")):
                pdata = zf.read(n)
                if pdata.startswith(b"PK\x03\x04"):
                    with SafeZipFile(io.BytesIO(pdata), source, depth=depth + 1) as inner:
                        if is_v3_zip_project(inner):
                            unenc_v3_entries.append((n, pdata))
                elif len(pdata) >= 16:
                    g = uuid.UUID(bytes_le=pdata[:16])
                    if g in _ENCRYPTED_GUIDS:
                        enc_v3_entries.append((n, pdata, g))

        if nested_archives or unenc_v3_entries:
            for na in nested_archives:
                results.extend(
                    inspect_bytes(
                        zf.read(na), f"{source}::{na}", recover_strings=recover_strings, depth=depth + 1
                    )
                )
            for pn, pdata in unenc_v3_entries:
                results.append(
                    parse_v3_zip_project(
                        pdata, f"{source}::{pn}", recover_strings=recover_strings, depth=depth + 1
                    )
                )
            for pn, pdata, g in enc_v3_entries:
                results.append(
                    _summmary_stub(
                        f"{source}::{pn}",
                        FormatKind.V3_ENCRYPTED_PROJECT,
                        f"{pathlib.Path(pn).name} ({len(pdata):,} B) is encrypted CODESYS V3 binary ({g})",
                    )
                )
            return results

        # V3 .projectarchive / working-dir zip fallback
        summary = ProjectSummary(source=source, format_kind="v3_archive_fallback")
        for n in names:
            nl = n.lower()
            if nl.endswith(".project"):
                pdata = zf.read(n)
                if len(pdata) >= 16:
                    g = uuid.UUID(bytes_le=pdata[:16])
                    if g == CODESYS_V3_PROJECT_GUID:
                        summary.warnings.append(
                            f"{pathlib.Path(n).name} ({len(pdata):,} B) is encrypted CODESYS V3 binary ({g})"
                        )
            elif nl.endswith("installationconfiguration"):
                cfg = json.loads(zf.read(n).decode("utf-8", errors="replace"))
                summary.ide_version = cfg.get("Version", "")
                summary.meta["installed_packages"] = len(cfg.get("Packages", []))
            elif nl.endswith(".device.application.xml"):
                sc = parse_symbol_config_xml(zf.read(n), n)
                summary.gvls.update(sc.gvls)
                if not summary.ide_version:
                    summary.ide_version = sc.ide_version
            elif nl.endswith(".compileinfo"):
                try:
                    ci = parse_compileinfo_strings(zf.read(n))
                    summary.target = ci["target_arch"]
                    summary.libraries = ci["libraries"]
                    summary.meta["compileinfo_strings"] = ci["string_count"]
                    summary.meta["has_sfc"] = ci["has_sfc"]
                    summary.meta["sfc_transitions"] = ci["sfc_transitions"]
                except ValueError as exc:
                    summary.warnings.append(f"{pathlib.Path(n).name}: {exc}")
        results.append(summary)
    return results


def inspect_path(path: pathlib.Path, recover_strings: bool = False) -> list[ProjectSummary]:
    """Read a file (or FBS project folder) and inspect it."""
    if path.is_dir():
        if is_fbs_root(path):
            return [parse_fbs_folder(path, path.name)]
        raise UnsupportedFormatError(f"Unsupported directory (not an FBS project root): {path}")
    return inspect_bytes(path.read_bytes(), path.name, recover_strings=recover_strings)
