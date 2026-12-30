"""Graceful fallbacks: ``.package`` ZIPs, UTF-16 ``.opt`` files, ``.compileinfo``.

These formats are *classified with warnings* instead of raising, so bulk
sample runs never hard-fail on side files that ship next to real projects.
"""

from __future__ import annotations

import io
import json
import re
import struct
import zipfile
from pathlib import Path
from typing import Any

from ..detect import looks_like_utf16
from ..ir.models import ProjectSummary
from ..safe_io import SafeZipFile, UnsafeArchive
from .wire import read_varint

COMPILEINFO_MAGIC = 0x28092002

_PACKAGE_MANIFEST_NAMES = ("package.json", "package/package.json")


def parse_compileinfo_strings(data: bytes) -> dict[str, Any]:
    """Decode a ``.compileinfo`` header + LEB128 string table into facts."""
    magic, _, strtab_size, code_size, body_size, _ = struct.unpack_from("<IIIIIH", data, 0)
    if magic != COMPILEINFO_MAGIC:
        raise ValueError(f"Unexpected compileinfo magic 0x{magic:08x}")
    pos = 22
    end = 22 + strtab_size
    strings: dict[int, str] = {}
    while pos < end:
        sid, pos = read_varint(data, pos)
        slen, pos = read_varint(data, pos)
        if pos + slen > len(data):
            break
        strings[sid] = data[pos : pos + slen].decode("utf-8", errors="replace")
        pos += slen

    vals = list(strings.values())
    libs = sorted({v for v in vals if re.search(r",\s*\d+\.\d+\.\d+\.\d+\s*\(", v)})
    has_sfc = any(v in ("IECSFC", "SFCStepType") for v in vals)
    arch = next((v for v in vals if v.startswith("Code") and ("x86" in v or "ARM" in v)), "")
    sfc_user_trans = [
        v
        for v in vals
        if "__to__" in v
        and not re.match(r"^(real|any|int|uint|lint|ulint|dint|udint|sint|usint|lreal)", v)
    ]
    return {
        "string_count": len(strings),
        "body_bytes": body_size,
        "code_bytes": code_size,
        "target_arch": arch,
        "libraries": libs,
        "has_sfc": has_sfc,
        "sfc_transitions": sfc_user_trans,
    }


def classify_package_zip(raw: bytes, source: str) -> ProjectSummary:
    """Classify a CODESYS ``.package`` ZIP (warn, never fail)."""
    summary = ProjectSummary(source=source, format_kind="v3_package_zip")
    try:
        with SafeZipFile(io.BytesIO(raw), source) as zf:
            names = zf.namelist()
            summary.meta["zip_entries"] = len(names)
            manifest = next(
                (n for n in names if n.lower() in _PACKAGE_MANIFEST_NAMES or n.lower().endswith("/package.json")),
                None,
            )
            if manifest is not None:
                try:
                    cfg = json.loads(zf.read(manifest).decode("utf-8-sig", errors="replace"))
                    summary.ide_version = str(cfg.get("Version") or cfg.get("ToolVersion") or "")
                    summary.meta["package_title"] = str(cfg.get("Title") or cfg.get("Name") or "")
                    summary.meta["package_version"] = str(cfg.get("Version") or "")
                    summary.meta["package_entries"] = len(cfg.get("Entries") or [])
                except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                    summary.warnings.append(f"Package manifest {manifest} unreadable: {exc}")
            else:
                summary.warnings.append(f"No Package.json manifest found in {Path(source).name}")
            embedded = sorted(
                n
                for n in names
                if n.lower().endswith((".project", ".compiled-library", ".library", ".device.description"))
            )
            if embedded:
                summary.meta["embedded_projects"] = embedded
    except (zipfile.BadZipFile, UnsafeArchive) as exc:
        summary.warnings.append(f"{Path(source).name} is not a readable ZIP: {exc}")
        return summary
    summary.warnings.append(
        f"{Path(source).name} is a CODESYS package ZIP ({summary.meta.get('zip_entries', 0)} entries); "
        "classified only, not parsed as a project"
    )
    return summary


def classify_opt_file(raw: bytes, source: str) -> ProjectSummary:
    """Classify a CODESYS ``.opt`` options file (usually UTF-16; warn, never fail)."""
    summary = ProjectSummary(source=source, format_kind="codesys_opt_file")
    encoding = "latin1"
    if raw.startswith(b"\xff\xfe"):
        encoding = "utf-16-le"
    elif raw.startswith(b"\xfe\xff"):
        encoding = "utf-16-be"
    elif looks_like_utf16(raw):
        encoding = "utf-16-le"
    text = raw.decode(encoding, errors="replace")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    summary.meta["encoding"] = encoding
    summary.meta["settings_lines"] = len(lines)
    if encoding == "latin1":
        summary.warnings.append(f"{Path(source).name} is not UTF-16 encoded; classified as opaque options file")
    else:
        summary.warnings.append(
            f"{Path(source).name} is a UTF-16 ({encoding}) CODESYS options file "
            f"({len(lines)} settings lines); user/IDE settings, classified only"
        )
    return summary
