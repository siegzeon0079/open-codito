"""Shared IEC 61131-3 declaration parsing (pure regex, stdlib only).

Used by the V3 ZIP object decoder, the native XML export parser and the
V2.3 ``.exp`` parser, so declaration handling stays byte-identical across
formats.
"""

from __future__ import annotations

import re

from .ir.models import VarDecl

_POU_TYPE_RE = re.compile(r"\b(PROGRAM|FUNCTION_BLOCK|FUNCTION|INTERFACE)\s+(\w+)")
_COMMENT_RE = re.compile(r"\(\*(.*?)\*\)|//(.*)$")
_MULTILINE_COMMENT_RE = re.compile(r"\(\*.*?\*\)", re.DOTALL)
_SCOPE_LINE_RE = re.compile(
    r"^(VAR(?:_[A-Z]+)?)((?:\s+(?:RETAIN|CONSTANT|PERSISTENT)\b)*)\b",
    re.IGNORECASE,
)
_IDENT_LIST_RE = re.compile(r"^[A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*$")
_AT_NAMES_RE = re.compile(
    r"^(?P<names>[A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s+AT\s+(?P<addr>%[^\s]+)$",
    re.IGNORECASE,
)
_EXP_SCOPE_RE = re.compile(
    r"^(VAR(?:_[A-Z]+)?)((?:\s+(?:RETAIN|CONSTANT|PERSISTENT))*)\s*$",
    re.IGNORECASE,
)
_EXP_VAR_RE = re.compile(
    r"^([A-Za-z_]\w*)(?:\s+AT\s+(%\S+))?\s*:\s*([^;:=]+)(?:\s*:=\s*([^;]+))?",
    re.IGNORECASE,
)


def _strip_multiline_comments(text: str) -> str:
    """Blank out multi-line ``(* ... *)`` comments while preserving lines."""
    def replace(match: re.Match[str]) -> str:
        raw = match.group(0)
        return "\n" * raw.count("\n") if "\n" in raw else raw

    return _MULTILINE_COMMENT_RE.sub(replace, text)


def _norm_qualifiers(raw: str) -> str:
    return " ".join(raw.upper().split())


def parse_iec_var_decls(decl_text: str, default_scope: str = "VAR") -> list[VarDecl]:
    """Parse an IEC declaration block (VAR ... END_VAR) into VarDecl records."""
    out: list[VarDecl] = []
    scope = default_scope
    qualifiers = ""
    text = _strip_multiline_comments(decl_text)
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("(*") or line.startswith("//"):
            continue
        scope_match = _SCOPE_LINE_RE.match(line)
        if scope_match:
            scope = scope_match.group(1).upper()
            qualifiers = _norm_qualifiers(scope_match.group(2))
            line = line[scope_match.end() :].strip()
        line = re.sub(r"\bEND_VAR\s*$", "", line, flags=re.IGNORECASE).strip()
        if not line:
            continue
        comment = ""
        cm = _COMMENT_RE.search(line)
        if cm:
            comment = (cm.group(1) or cm.group(2) or "").strip()
            line = line[: cm.start()].strip()
        for statement in line.split(";"):
            statement = statement.strip()
            if not statement or ":" not in statement:
                continue
            names_part, declaration = statement.split(":", 1)
            address = ""
            names = names_part.strip()
            at_match = _AT_NAMES_RE.match(names)
            if at_match:
                names = at_match.group("names").strip()
                address = f"AT {at_match.group('addr')}"
            if not _IDENT_LIST_RE.fullmatch(names):
                continue
            data_type, assignment, initial = declaration.partition(":=")
            data_type = data_type.strip()
            if not data_type:
                continue
            for name in names.split(","):
                out.append(
                    VarDecl(
                        name=name.strip(),
                        data_type=data_type,
                        scope=scope,
                        initial=initial.strip() if assignment else "",
                        comment=comment,
                        address=address,
                        qualifiers=qualifiers,
                    )
                )
    return out


def extract_exp_vars(decl: str, default_scope: str = "VAR") -> list[VarDecl]:
    """Line-oriented V2.3 ``.exp`` variable extraction (no END_VAR scoping)."""
    out: list[VarDecl] = []
    scope = default_scope
    qualifiers = ""
    for line in _strip_multiline_comments(decl).splitlines():
        ls = line.strip()
        if not ls or ls.startswith("(*") or ls.startswith("//"):
            continue
        sm = _EXP_SCOPE_RE.match(ls)
        if sm:
            scope = sm.group(1).upper()
            qualifiers = _norm_qualifiers(sm.group(2))
            continue
        if ls == "END_VAR":
            continue
        vm = _EXP_VAR_RE.match(ls)
        if vm:
            addr = f"AT {vm.group(2)}" if vm.group(2) else ""
            out.append(
                VarDecl(
                    name=vm.group(1),
                    data_type=vm.group(3).strip(),
                    scope=scope,
                    initial=(vm.group(4) or "").strip(),
                    address=addr,
                    qualifiers=qualifiers,
                )
            )
    return out


def pou_type_from_decl(decl: str, default: str = "program") -> str:
    """Extract the POU kind (program/function_block/function) from a declaration."""
    km = _POU_TYPE_RE.search(decl)
    return km.group(1).lower() if km else default
