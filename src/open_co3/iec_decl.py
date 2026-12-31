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
_SCOPE_LINE_RE = re.compile(
    r"^(VAR(?:_[A-Z]+)?)(?:\s+(?:RETAIN|CONSTANT|PERSISTENT)\b)*\b",
    re.IGNORECASE,
)
_IDENT_LIST_RE = re.compile(r"^[A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*$")
_EXP_SCOPE_RE = re.compile(r"^(VAR(?:_[A-Z]+)?)(?:\s+(?:RETAIN|CONSTANT|PERSISTENT))*\s*$")
_EXP_VAR_RE = re.compile(r"^([A-Za-z_]\w*)\s*:\s*([^;:=]+)")


def parse_iec_var_decls(decl_text: str, default_scope: str = "VAR") -> list[VarDecl]:
    """Parse an IEC declaration block (VAR ... END_VAR) into VarDecl records."""
    out: list[VarDecl] = []
    scope = default_scope
    for raw_line in decl_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("(*") or line.startswith("//"):
            continue
        scope_match = _SCOPE_LINE_RE.match(line)
        if scope_match:
            scope = scope_match.group(1).upper()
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
            names, declaration = statement.split(":", 1)
            if not _IDENT_LIST_RE.fullmatch(names.strip()):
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
                    )
                )
    return out


def extract_exp_vars(decl: str, default_scope: str = "VAR") -> list[VarDecl]:
    """Line-oriented V2.3 ``.exp`` variable extraction (no END_VAR scoping)."""
    out: list[VarDecl] = []
    scope = default_scope
    for line in decl.splitlines():
        ls = line.strip()
        sm = _EXP_SCOPE_RE.match(ls)
        if sm:
            scope = sm.group(1)
            continue
        if ls == "END_VAR":
            continue
        vm = _EXP_VAR_RE.match(ls)
        if vm:
            out.append(VarDecl(name=vm.group(1), data_type=vm.group(2).strip(), scope=scope))
    return out


def pou_type_from_decl(decl: str, default: str = "program") -> str:
    """Extract the POU kind (program/function_block/function) from a declaration."""
    km = _POU_TYPE_RE.search(decl)
    return km.group(1).lower() if km else default
