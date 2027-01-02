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
from ..ir.models import PouInfo, ProjectSummary, VarDecl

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
    _qual_gvl = re.compile(r"^VAR_GLOBAL\s+(?:CONSTANT|RETAIN|PERSISTENT)\b", re.I)
    for piece in pieces:
        if _OBJECT_RE.match(piece.lstrip()):
            pending = piece
            continue
        if (
            not pending
            and chunks
            and _qual_gvl.match(piece.lstrip())
            and _OBJECT_RE.sub("", chunks[-1], count=1).lstrip().startswith("VAR_GLOBAL")
        ):
            chunks[-1] += piece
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


_END_VAR_RE = re.compile(r"(?m)^\s*END_VAR\b[^\n]*")
_POU_END_RE = re.compile(r"(?m)^\s*END_(?:PROGRAM|FUNCTION_BLOCK|FUNCTION)\b[^\n]*\s*$")


def _split_decl_body(chunk: str) -> tuple[str, str]:
    """Split a V2.3 POU chunk into ``(declaration, body)``."""
    parts = _END_DECL_RE.split(chunk, maxsplit=1)
    if len(parts) > 1:
        body = _POU_END_RE.sub("", parts[1]).strip()
        return parts[0], body
    matches = list(_END_VAR_RE.finditer(chunk))
    if matches:
        cut = matches[-1].end()
        decl = chunk[:cut]
        tail = _POU_END_RE.sub("", chunk[cut:]).strip()
        if tail:
            return decl, tail
    return chunk, ""


def _parse_pou(chunk: str, summary: ProjectSummary) -> None:
    km = _POU_RE.search(chunk)
    if km is None:
        return
    chunk = _OBJECT_RE.sub("", chunk)
    pou_type, pou_name = km.group(1).lower(), km.group(2)
    decl, body = _split_decl_body(chunk)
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


def _format_var_decl(v: VarDecl) -> str:
    raw_addr = (v.address or "").strip()
    addr = (f" {raw_addr}" if raw_addr.upper().startswith("AT ") else f" AT {raw_addr}") if raw_addr else ""
    init = f" := {v.initial}" if v.initial else ""
    return f" {v.name}{addr} : {v.data_type}{init};"


def _format_var_blocks(variables: list[VarDecl], default_section: str = "VAR") -> list[str]:
    if not variables:
        return [default_section, "END_VAR"]
    groups: list[tuple[str, list[VarDecl]]] = []
    by_sec: dict[str, list[VarDecl]] = {}
    for v in variables:
        base = (v.scope or default_section).strip() or default_section
        qual = (v.qualifiers or "").strip()
        sec = f"{base} {qual}" if qual and qual.upper() not in base.upper() else base
        if sec not in by_sec:
            by_sec[sec] = []
            groups.append((sec, by_sec[sec]))
        by_sec[sec].append(v)
    lines: list[str] = []
    for sec, items in groups:
        lines.append(sec)
        for v in items:
            lines.append(_format_var_decl(v))
        lines.append("END_VAR")
    return lines


def _format_pou_decl(pou: PouInfo) -> str:
    raw = (pou.raw_decl or "").strip()
    if raw:
        return raw
    kw = (pou.pou_type or "program").upper()
    if kw not in ("PROGRAM", "FUNCTION_BLOCK", "FUNCTION"):
        kw = "PROGRAM"
    header = f"{kw} {pou.name}"
    return "\n".join([header, *_format_var_blocks(pou.variables, "VAR")])


def dump_v23_exp(summary: ProjectSummary) -> str:
    """Serialize a :class:`ProjectSummary` into deterministic CODESYS V2.3 ``.EXP`` text.

    Round-trips GVLs (with ``(* @OBJECT := '...' *)`` headers), DUTs, and
    POU declaration/body sections separated by ``(* @END_DECLARATION := '0' *)``.
    """
    sections: list[str] = []
    for gvl_name, gvl_vars in summary.gvls.items():
        gvl_lines = [f"(* @OBJECT := '{gvl_name}' *)", *_format_var_blocks(gvl_vars, "VAR_GLOBAL")]
        sections.append("\n".join(gvl_lines))
    for _dut_name, dut_decl in summary.duts:
        text = dut_decl.strip()
        if text:
            sections.append(text)
    for pou in summary.pous:
        decl = _format_pou_decl(pou)
        body = (pou.st_code or "").strip()
        lang = (pou.language or "ST").upper()
        if lang == "IL" and body and not body.startswith("_IL_BODY"):
            body = f"_IL_BODY\n{body}"
        if body:
            sections.append(f"{decl}\n(* @END_DECLARATION := '0' *)\n{body}")
        else:
            sections.append(f"{decl}\n(* @END_DECLARATION := '0' *)")
    return ("\n".join(sections) + "\n") if sections else ""


def format_v23_exp_bytes(summary: ProjectSummary) -> bytes:
    """Encode :func:`dump_v23_exp` output as ``latin1`` bytes for V2.3 ``.EXP`` files."""
    return dump_v23_exp(summary).encode("latin1", errors="replace")
