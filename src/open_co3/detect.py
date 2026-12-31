"""Offline format & language detection.

Pure magic-sniffing over the first bytes of a file (plus its extension);
no content heuristics beyond the signature strings.  The central
dispatcher (:mod:`open_co3.inspect`) uses these helpers to route parsing.
"""

from __future__ import annotations

import enum
import zipfile
from typing import Any

V23_PRO_MAGIC = b"CoDeSys+"
ZIP_MAGIC = b"PK\x03\x04"
SEVEN_ZIP_MAGIC = b"7z\xbc\xaf\x27\x1c"
RAR_MAGIC = b"Rar!"
GIT_LFS_MAGIC = b"version https://git-lfs.github.com/spec/v1"
UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")

V3_STRING_TABLE_NAME = "__shared_data_storage_string_table__.auxiliary"
V3_SCHEMA_TABLE_NAME = "__shared_data_storage_schema_table__.auxiliary"
V3_LANGUAGE_MODEL_NAME = "__languagemodel.auxiliary"


class UnsupportedFormatError(ValueError):
    """Raised when a payload is not any known CODESYS-related format."""


class FormatKind(enum.StrEnum):
    """Canonical detection labels (also used as ``format_kind`` values)."""

    GIT_LFS_POINTER = "git_lfs_pointer"
    UNSUPPORTED_7Z = "unsupported_7z"
    UNSUPPORTED_RAR = "unsupported_rar"
    PLCOPEN_XML = "plcopen_xml"
    SYMBOL_CONFIG_XML = "symbol_config_xml"
    NATIVE_EXPORT_XML = "codesys_v3_export"
    MALFORMED_XML = "malformed_xml"
    V23_PRO = "codesys_v23_pro"
    V23_LIB = "codesys_v23_lib"
    V23_EXP = "codesys_v23_exp"
    V3_ZIP_PROJECT = "v3_zip_project"
    V3_ZIP_COMPILED_LIB = "v3_zip_compiled_lib"
    V3_ENCRYPTED_PROJECT = "v3_encrypted_project"
    V3_ENCRYPTED_LIB = "v3_encrypted_lib"
    V3_PACKAGE_ZIP = "v3_package_zip"
    OPT_FILE = "codesys_opt_file"
    V3_ARCHIVE_FALLBACK = "v3_archive_fallback"
    FBS_PROJECT = "fbs_project"
    FBS_LIBRARY = "fbs_library"
    FBS_LIBPACK = "fbs_libpack"
    FBS_WORKSPACE = "fbs_workspace"
    UNKNOWN = "unknown"


def looks_like_xml(raw: bytes) -> bool:
    return b"<?xml" in raw[:64] or raw.lstrip().startswith(b"<")


def sniff_xml_kind(raw: bytes) -> FormatKind | None:
    """Classify an XML payload by its root-namespace signature string."""
    if b"plcopen.org/xml/tc6_" in raw[:512]:
        return FormatKind.PLCOPEN_XML
    if b"Symbolconfiguration" in raw[:512]:
        return FormatKind.SYMBOL_CONFIG_XML
    if b"<ExportFile" in raw[:512]:
        return FormatKind.NATIVE_EXPORT_XML
    return None


def is_v3_zip_project(zf: zipfile.ZipFile) -> bool:
    """True if the ZIP carries the V3 shared string/schema storage layer."""
    names = set(zf.namelist())
    return V3_STRING_TABLE_NAME in names and V3_SCHEMA_TABLE_NAME in names


def looks_like_utf16(raw: bytes) -> bool:
    """Heuristic UTF-16 detection: BOM or a high NUL density in the head."""
    if raw.startswith(UTF16_BOMS):
        return True
    head = raw[:2048]
    return len(head) >= 16 and head.count(b"\x00") > len(head) // 4


def detect_format(raw: bytes, source: str) -> FormatKind:
    """Best-effort format classification from magic bytes + file extension."""
    name = source.lower()
    if raw.startswith(GIT_LFS_MAGIC):
        return FormatKind.GIT_LFS_POINTER
    if raw.startswith(SEVEN_ZIP_MAGIC):
        return FormatKind.UNSUPPORTED_7Z
    if raw.startswith(RAR_MAGIC):
        return FormatKind.UNSUPPORTED_RAR
    if looks_like_xml(raw):
        return sniff_xml_kind(raw) or FormatKind.UNKNOWN
    if raw.startswith(V23_PRO_MAGIC):
        return FormatKind.V23_LIB if name.endswith(".lib") else FormatKind.V23_PRO
    if name.endswith(".exp"):
        return FormatKind.V23_EXP
    if name.endswith(".opt"):
        return FormatKind.OPT_FILE
    if name.endswith(".fbsproj"):
        return FormatKind.FBS_PROJECT
    if name.endswith(".fbslib"):
        return FormatKind.FBS_LIBRARY
    if name.endswith(".fbslibpack"):
        return FormatKind.FBS_LIBPACK
    if name.endswith(".fbsws"):
        return FormatKind.FBS_WORKSPACE
    if raw.startswith(ZIP_MAGIC):
        return FormatKind.V3_ZIP_PROJECT
    return FormatKind.UNKNOWN


def language_from_guid(
    impl_guid: str, impl_guids: dict[str, str], aliases: dict[str, str] | None = None
) -> str:
    """Map an implementation GUID or known alias to its canonical language."""
    for language, guid in impl_guids.items():
        if impl_guid == guid:
            return language
    return (aliases or {}).get(impl_guid, "UNKNOWN")


def language_from_impl(
    impl: Any, impl_guids: dict[str, str], aliases: dict[str, str] | None = None
) -> str:
    """Detect the V3 implementation language of a deserialized implementation.

    ``impl_guids`` maps "ST"/"NWL"/"CFC"/"SFC" to the canonical CODESYS
    implementation GUIDs (see :data:`open_co3.v3.guids.V3_IMPL_LANGUAGE_GUIDS`).
    """
    if not isinstance(impl, dict):
        return "UNKNOWN"
    itype = str(impl.get("_type") or "")
    alias_language = (aliases or {}).get(itype)
    if alias_language:
        return alias_language
    if itype == impl_guids.get("LD") or "ModelJson" in impl:
        return "LD"
    if itype == impl_guids["ST"] or "TextDocument" in impl:
        return "ST"
    if itype == impl_guids["NWL"] or "NetworkList" in impl:
        return "NWL"
    if itype == impl_guids["CFC"] or ("Items" in impl and "CanvasWidth" in impl):
        return "CFC"
    if itype == impl_guids["SFC"] or ("Root" in impl and "EnumTemplates" in impl):
        return "SFC"
    return "UNKNOWN"


def language_from_embedded(
    embedded_guids: list[str], impl_guids: dict[str, str], aliases: dict[str, str] | None = None
) -> str:
    """Detect the original language from a compiled POU's embedded type GUIDs."""
    for lang in ("ST", "NWL", "CFC", "SFC", "LD"):
        if impl_guids[lang] in embedded_guids:
            return lang
    for guid, lang in (aliases or {}).items():
        if guid in embedded_guids:
            return lang
    return "LIB"
