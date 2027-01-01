"""Advisory string-table fragment recovery for SP13-downgraded projects.

When CODESYS V3.5 SP13 downgrades a newer project, the serialized
``TextDocument`` keeps its structure but ``TextLines[0].Text`` comes back
blank — declaration and body text of the POUs is lost, while identifiers
and the individual ST fragments the downgrader touched survive in
``__shared_data_storage_string_table__.auxiliary``.

This module recovers those survivors as clearly labelled *advisory*
notes.  It never fabricates code and never overwrites parsed fields:
recovered text only ever appears in ``warnings`` (``[recovery] ...``) and
in ``summary.meta['recovered_strings']``.
"""

from __future__ import annotations

import re
from typing import Any

from .wire import StringTable

_DECL_RE = re.compile(
    r"^\s*(PROGRAM|FUNCTION_BLOCK|FUNCTION\b|INTERFACE|TYPE)\b|^\s*VAR(?=[\s_])",
    re.IGNORECASE,
)
_IDENT_RE = re.compile(r"^[A-Za-z_]\w{0,63}$")
_MARKUP_CHARS = ("<", ">", "&")
MAX_LISTED_SAMPLES = 10
MAX_PREVIEW_CHARS = 120


def classify_fragment(text: str) -> str:
    """Classify one string-table entry: declaration / st_fragment / identifier / ''."""
    txt = text.strip()
    if not txt or any(c in txt for c in _MARKUP_CHARS) or "\n" in txt:
        return ""
    if _DECL_RE.match(txt):
        return "declaration"
    if ":=" in txt or (txt.endswith(";") and re.match(r"^[A-Za-z_]", txt)):
        return "st_fragment"
    if _IDENT_RE.match(txt):
        return "identifier"
    return ""


def string_table_fragments(st: StringTable) -> dict[str, list[dict[str, Any]]]:
    """Scan a string table for recoverable fragments (sorted by string id)."""
    out: dict[str, list[dict[str, Any]]] = {"declaration": [], "st_fragment": [], "identifier": []}
    for sid, text in sorted(st.items()):
        kind = classify_fragment(text)
        if kind:
            out[kind].append({"sid": sid, "text": text})
    return out


def _preview(text: str) -> str:
    txt = text.strip()
    return txt if len(txt) <= MAX_PREVIEW_CHARS else txt[: MAX_PREVIEW_CHARS - 3] + "..."


def attach_recovery(summary: Any, st: StringTable) -> None:
    """Attach advisory recovery notes for blank-text POUs to a summary.

    Only POUs whose declaration *and* body text are both blank (and which
    carry no decoded graphical body) are considered downgraded; parsed
    fields are never modified.
    """
    fragments = string_table_fragments(st)
    ident_sids = {f["text"]: f["sid"] for f in fragments["identifier"]}
    interface_names = {str(p.name) for p in summary.pous if p.member_kind == "Interface"}

    def _is_interface_accessor(p: Any) -> bool:
        if p.member_kind in (
            "InterfaceProperty",
            "InterfacePropertyGet",
            "InterfacePropertySet",
        ):
            return True
        return (
            p.member_kind in ("PropertyGet", "PropertySet")
            and str(p.parent_pou) in interface_names
        )

    blank_pous = [
        p for p in summary.pous
        if not _is_interface_accessor(p)
        and not str(p.raw_decl).strip() and not str(p.st_code).strip()
        and not (p.nwl or p.cfc or p.sfc)
    ]

    pou_hits: dict[str, Any] = {}
    for pou in blank_pous:
        name = str(pou.name)
        hit: dict[str, Any] = {}
        if name in ident_sids:
            hit["identifier_sid"] = ident_sids[name]
        word_re = re.compile(rf"\b{re.escape(name)}\b")
        mentions = sorted(
            f["sid"] for f in fragments["st_fragment"] + fragments["declaration"] if word_re.search(f["text"])
        )
        if mentions:
            hit["fragment_sids"] = mentions
        if hit:
            pou_hits[name] = hit
            detail = f"identifier sid {hit['identifier_sid']}" if "identifier_sid" in hit else "no identifier"
            if mentions:
                detail += f", {len(mentions)} mentioning fragment(s)"
            summary.warnings.append(
                f"[recovery] POU {name!r}: blank SP13-downgrade text; {detail} "
                "recovered from string table (advisory only, not parsed code)"
            )
        else:
            summary.warnings.append(
                f"[recovery] POU {name!r}: blank SP13-downgrade text; "
                "no matching fragments found in string table (advisory)"
            )

    if not blank_pous:
        return
    summary.meta["recovered_strings"] = {
        "blank_pous": [str(p.name) for p in blank_pous],
        "declarations": len(fragments["declaration"]),
        "st_fragments": len(fragments["st_fragment"]),
        "pou_hits": pou_hits,
        "samples": [_preview(f["text"]) for f in fragments["st_fragment"][:MAX_LISTED_SAMPLES]],
    }
