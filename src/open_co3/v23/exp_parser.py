"""CODESYS V2.3 plaintext ``.exp`` export parser."""

from __future__ import annotations

import pathlib
import re

from ..iec_decl import extract_exp_vars
from ..ir.models import PouInfo, ProjectSummary

_END_DECL_RE = re.compile(r"\(\*\s*@END_DECLARATION\s*:=\s*'[^']*'\s*\*\)")
_GVL_RE = re.compile(r"^\s*VAR_GLOBAL", re.M)
_TYPE_RE = re.compile(r"^\s*TYPE\s+(\w+)", re.M)
_POU_RE = re.compile(r"^\s*(PROGRAM|FUNCTION_BLOCK|FUNCTION)\s+(\w+)", re.M)

_FBD_BODY_MARKERS = {
    "_FBD_BODY": "FBD",
    "_LD_BODY": "LD",
    "_SFC_BODY": "SFC",
    "_CFC_BODY": "CFC",
    "_IL_BODY": "IL",
}


def _body_language(body: str) -> str:
    for marker, lang in _FBD_BODY_MARKERS.items():
        if marker in body:
            return lang
    return "ST"


def parse_v23_exp(data: bytes, source: str) -> ProjectSummary:
    """Parse a V2.3 ``.EXP`` text export (GVL / DUT / POU / visualisation)."""
    text = data.decode("latin1", errors="replace")
    summary = ProjectSummary(
        source=source,
        format_kind="codesys_v23_exp",
        ide_version="CODESYS V2.3",
    )

    if _GVL_RE.search(text):
        summary.gvls[pathlib.Path(source).stem] = extract_exp_vars(text, "VAR_GLOBAL")
    elif _TYPE_RE.search(text):
        tm = _TYPE_RE.search(text)
        summary.duts.append((tm.group(1), text.strip()))
    elif _POU_RE.search(text):
        km = _POU_RE.search(text)
        pou_type, pou_name = km.group(1).lower(), km.group(2)
        parts = _END_DECL_RE.split(text, maxsplit=1)
        decl = parts[0]
        body = parts[1].strip() if len(parts) > 1 else ""
        lang = _body_language(body)
        nwl = None
        if lang == "FBD":
            nm = re.search(r"_NETWORKS\s*:\s*(\d+)", body)
            nc = int(nm.group(1)) if nm else 0
            nwl = {
                "mode": "FBD_EXP",
                "networks": nc,
                "boxes": len(re.findall(r"_BOX_EXPR", body)),
                "contacts": 0,
                "nc_contacts": 0,
                "coils": 0,
                "branches": 0,
                "fb_calls": len(re.findall(r"_FUNCTIONBLOCK", body)),
                "exec_st": 0,
                "network_details": [],
            }
        summary.pous.append(
            PouInfo(
                name=pou_name,
                pou_type=pou_type,
                language=lang,
                variables=extract_exp_vars(decl),
                st_code=body if lang == "ST" else "",
                raw_decl=decl,
                nwl=nwl,
            )
        )
    elif "_VISUALISATION" in text or re.search(r"VISU", pathlib.Path(source).name, re.I):
        summary.meta["visualizations"] = summary.meta.get("visualizations", 0) + 1
    return summary
