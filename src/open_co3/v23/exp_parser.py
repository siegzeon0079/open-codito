"""CODESYS V2.3 plaintext ``.exp`` export parser.

Single-object files keep the classic behavior (a GVL/DUT/POU named by
the object keyword or the file stem).  Multi-object bundles - several
col-0 ``VAR_GLOBAL`` / ``TYPE`` / ``PROGRAM`` / ``FUNCTION_BLOCK`` /
``FUNCTION`` sections in one file - are split into sections and every
section is parsed.  Because V2.3 names GVL objects only by their file
name, an embedded GVL section may carry a clean-room object-header
pragma in the established V2.3 comment-pragma style::

    (* @OBJECT := 'GVL_Pumps' *)
    VAR_GLOBAL
     gPump1Cmd : BOOL;
    END_VAR
"""

from __future__ import annotations

import pathlib
import re

from ..iec_decl import extract_exp_vars
from ..ir.models import PouInfo, ProjectSummary

_END_DECL_RE = re.compile(r"\(\*\s*@END_DECLARATION\s*:=\s*'[^']*'\s*\*\)")
_GVL_RE = re.compile(r"^\s*VAR_GLOBAL", re.M)
_TYPE_RE = re.compile(r"^\s*TYPE\s+(\w+)", re.M)
_POU_RE = re.compile(r"^\s*(PROGRAM|FUNCTION_BLOCK|FUNCTION)\s+(\w+)", re.M)
_OBJECT_RE = re.compile(r"\(\*\s*@OBJECT\s*:=\s*'([^']*)'\s*\*\)")
# Col-0 section starts: object keywords plus @OBJECT header pragmas.
_SECTION_RE = re.compile(
    r"(?m)^(?:PROGRAM|FUNCTION_BLOCK|FUNCTION|VAR_GLOBAL|TYPE)\b"
    r"|^\(\*\s*@OBJECT\s*:=\s*'[^']*'\s*\*\)"
)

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


def _split_sections(text: str) -> list[str]:
    """Split into col-0 object sections; @OBJECT pragmas glue to what follows."""
    starts = [m.start() for m in _SECTION_RE.finditer(text)]
    if not starts:
        return []
    pieces: list[str] = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else len(text)
        pieces.append(text[s:e])
    chunks: list[str] = []
    pending = ""
    for piece in pieces:
        if _OBJECT_RE.match(piece.lstrip()):
            pending = piece
            continue
        chunks.append(pending + piece)
        pending = ""
    return chunks


def _parse_gvl(chunk: str, default_name: str, summary: ProjectSummary) -> None:
    mo = _OBJECT_RE.search(chunk)
    name = mo.group(1).strip() if mo else default_name
    body = _OBJECT_RE.sub("", chunk)
    summary.gvls[name or default_name] = extract_exp_vars(body, "VAR_GLOBAL")


def _parse_dut(chunk: str, summary: ProjectSummary) -> None:
    tm = _TYPE_RE.search(chunk)
    if tm:
        summary.duts.append((tm.group(1), _OBJECT_RE.sub("", chunk).strip()))


def _parse_pou(chunk: str, summary: ProjectSummary) -> None:
    km = _POU_RE.search(chunk)
    if km is None:
        return
    chunk = _OBJECT_RE.sub("", chunk)
    pou_type, pou_name = km.group(1).lower(), km.group(2)
    parts = _END_DECL_RE.split(chunk, maxsplit=1)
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
            st_code=body if lang in ("ST", "IL") else "",
            raw_decl=decl,
            nwl=nwl,
        )
    )


def _parse_legacy_single(text: str, source: str, summary: ProjectSummary) -> None:
    """Pre-section fallback: indented-only or visualisation exports."""
    stem = pathlib.Path(source).stem
    if _GVL_RE.search(text):
        summary.gvls[stem] = extract_exp_vars(text, "VAR_GLOBAL")
    elif _TYPE_RE.search(text):
        tm = _TYPE_RE.search(text)
        summary.duts.append((tm.group(1), text.strip()))
    elif _POU_RE.search(text):
        _parse_pou(text, summary)
    elif "_VISUALISATION" in text or re.search(r"VISU", pathlib.Path(source).name, re.I):
        summary.meta["visualizations"] = summary.meta.get("visualizations", 0) + 1


def parse_v23_exp(data: bytes, source: str) -> ProjectSummary:
    """Parse a V2.3 ``.EXP`` text export (GVL / DUT / POU / visualisation)."""
    text = data.decode("latin1", errors="replace")
    summary = ProjectSummary(
        source=source,
        format_kind="codesys_v23_exp",
        ide_version="CODESYS V2.3",
    )

    chunks = _split_sections(text)
    if not chunks:
        _parse_legacy_single(text, source, summary)
        return summary

    stem = pathlib.Path(source).stem
    gvl_total = sum(1 for c in chunks if _OBJECT_RE.sub("", c, count=1).lstrip().startswith("VAR_GLOBAL"))
    gvl_seen = 0
    for chunk in chunks:
        head = _OBJECT_RE.sub("", chunk, count=1).lstrip()
        if head.startswith("VAR_GLOBAL"):
            gvl_seen += 1
            if gvl_total == 1 and len(chunks) == 1:
                default = stem
            elif gvl_total > 1:
                default = f"GVL_{gvl_seen}"
            else:
                default = "GVL"
            _parse_gvl(chunk, default, summary)
        elif head.startswith("TYPE"):
            _parse_dut(chunk, summary)
        else:
            _parse_pou(chunk, summary)
    return summary
