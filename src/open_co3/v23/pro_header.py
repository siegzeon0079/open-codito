"""CODESYS V2.3 binary header primitives (``.pro`` / ``.lib``, magic 'CoDeSys+')."""

from __future__ import annotations

import datetime
import struct
from dataclasses import dataclass

PRO_MAGIC = b"CoDeSys+"


@dataclass
class ProHeader:
    """The fixed pre-object header of a V2.3 ``.pro`` / ``.lib`` file."""

    save_revision: int
    project_id: int
    ide_version: str


def fmt_unix(ts: int) -> str:
    """Format a Unix timestamp as UTC (bounded to plausible years)."""
    if 946684800 <= ts <= 2000000000:
        return datetime.datetime.fromtimestamp(ts, datetime.UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return ""


def read_pstr_ascii(data: bytes, pos: int) -> tuple[str, int]:
    """Read a length-prefixed ASCII/latin1 Pascal string."""
    if pos >= len(data):
        return "", pos
    ln = data[pos]
    end = pos + 1 + ln
    if end > len(data):
        return "", len(data)
    return data[pos + 1 : end].decode("latin1", errors="replace"), end


def parse_pro_header(data: bytes) -> ProHeader:
    """Parse magic, save revision, project id and IDE version string."""
    if not data.startswith(PRO_MAGIC):
        raise ValueError("Not a CODESYS V2.3 .pro file")
    save_rev = struct.unpack_from("<I", data, 9)[0]
    proj_id = struct.unpack_from("<I", data, 13)[0]
    ver_len = struct.unpack_from("<I", data, 0x38)[0]
    ide_ver = data[0x3C : 0x3C + ver_len].decode("latin1", errors="replace") if ver_len < 32 else ""
    return ProHeader(save_revision=save_rev, project_id=proj_id, ide_version=ide_ver)
