"""CODESYS V2.3 binary ``.pro`` / ``.lib`` parser.

Header, embedded library cache, task configuration, GVLs, VAR_CONFIG,
DUTs and ST/FBD POUs — using the ``\xcd\xcd\xcd...`` object separator scan.
"""

from __future__ import annotations

import re
import struct
from typing import Any

from ..ir.models import PouInfo, ProjectSummary, TaskInfo, VarDecl
from .pro_fbd import decode_fbd_body
from .pro_header import fmt_unix, parse_pro_header

_LIB_PATH_RE = re.compile(rb"[A-Z]:\\[^\x00]{4,120}\.LIB", re.IGNORECASE)
_DECL_LINE_RE = re.compile(r"^\s*([A-Za-z_]\w*)\s*:\s*([^;:=]+)")
_POU_KIND_RE = re.compile(r"\b(PROGRAM|FUNCTION_BLOCK|FUNCTION)\s+(\w+)")

_TASK_MARKER = b"\x02\x00" * 8 + b"\x00\x00\x01\x00\x01\x00\x01\x00"
_OBJ_SEPARATOR = b"\xcd" * 8


def parse_v23_pro(data: bytes, source: str, format_kind: str = "codesys_v23_pro") -> ProjectSummary:
    header = parse_pro_header(data)
    summary = ProjectSummary(
        source=source,
        format_kind=format_kind,
        ide_version=f"CODESYS V{header.ide_version}" if header.ide_version else "CODESYS V2.3",
        meta={"save_revision": header.save_revision, "project_id": header.project_id},
    )

    seen_libs: set[str] = set()
    for m in _LIB_PATH_RE.finditer(data):
        o = m.start()
        if o >= 4:
            plen = struct.unpack_from("<I", data, o - 4)[0]
            if 5 <= plen <= 160 and o + plen <= len(data):
                path = data[o : o + plen].decode("latin1", errors="replace")
                if "\x00" not in path and path.upper().endswith(".LIB") and path not in seen_libs:
                    seen_libs.add(path)
                    pou_cnt = struct.unpack_from("<I", data, o + plen)[0] if o + plen + 4 <= len(data) else 0
                    summary.libraries.append(f"{path} ({pou_cnt} POUs)")

    tpos = data.find(_TASK_MARKER)
    if tpos != -1:
        p = tpos + len(_TASK_MARKER)
        tname_len = data[p]
        p += 1
        tname = data[p : p + tname_len].decode("latin1", errors="replace")
        p += tname_len
        interval_val, prio_val = struct.unpack_from("<II", data, p)
        p += 9
        call_cnt = struct.unpack_from("<H", data, p)[0]
        p += 2
        calls: list[str] = []
        for _ in range(call_cnt):
            clen = data[p]
            p += 1
            calls.append(data[p : p + clen].decode("latin1", errors="replace"))
            p += clen
        summary.tasks.append(
            TaskInfo(
                name=tname,
                interval=f"{interval_val}ms",
                priority=str(prio_val),
                kind="Cyclic",
                calls=calls,
            )
        )

    for m in re.finditer(_OBJ_SEPARATOR, data):
        off = m.start()
        if off < 20 or off + 28 > len(data):
            continue
        pre = data[off - 16 : off]
        if pre[0] != 0x08 or pre[5] != 0x09:
            continue
        mtime = fmt_unix(struct.unpack_from("<I", pre, 1)[0])
        subtype = pre[10]

        end_name = off - 16
        name = ""
        if end_name >= 2 and data[end_name - 1] == 0:
            p = end_name - 2
            while p >= 0 and 32 <= data[p] < 127:
                p -= 1
            name = data[p + 1 : end_name - 1].decode("latin1")

        decl_len = struct.unpack_from("<I", data, off + 24)[0]
        decl_start = off + 28
        decl_end = decl_start + decl_len
        if decl_len == 0 or decl_end > len(data):
            continue
        decl_text = data[decl_start:decl_end].decode("latin1", errors="replace")

        if subtype == 0x08 or decl_text.lstrip().startswith("VAR_GLOBAL"):
            gname = name or "_System_Globals"
            vlist = [
                VarDecl(name=vm.group(1), data_type=vm.group(2).strip(), scope="VAR_GLOBAL")
                for vm in _DECL_LINE_RE.finditer(decl_text)
            ]
            summary.gvls[gname] = vlist
        elif subtype == 0x09 or decl_text.lstrip().startswith("VAR_CONFIG"):
            summary.meta.setdefault("var_config", []).append(name or "VAR_CONFIG")
        elif re.search(r"\bTYPE\s+\w+", decl_text):
            summary.duts.append((name or "DUT", decl_text.strip()))
        elif _POU_KIND_RE.search(decl_text):
            km = _POU_KIND_RE.search(decl_text)
            pou_type = km.group(1).lower() if km else "program"
            pou_name = name or (km.group(2) if km else "POU")
            lang = "UNKNOWN"
            body_text = ""
            nwl_info: dict[str, Any] | None = None
            if decl_end + 5 <= len(data) and data[decl_end] == 0x12:
                blen = struct.unpack_from("<I", data, decl_end + 1)[0]
                if decl_end + 5 + blen <= len(data):
                    lang = "ST"
                    body_text = data[decl_end + 5 : decl_end + 5 + blen].decode("latin1", errors="replace")
            elif decl_end + 5 <= len(data) and data[decl_end] == 0x11:
                lang = "FBD"
                nwl_info = decode_fbd_body(data, decl_end)
            vlist = [
                VarDecl(name=vm.group(1), data_type=vm.group(2).strip(), scope="VAR")
                for vm in _DECL_LINE_RE.finditer(decl_text)
            ]
            summary.pous.append(
                PouInfo(
                    name=pou_name,
                    pou_type=pou_type,
                    language=lang,
                    variables=vlist,
                    st_code=body_text,
                    mtime=mtime,
                    raw_decl=decl_text,
                    nwl=nwl_info,
                )
            )

    return summary
