"""Cross-reference engine over parsed project IR (pure, deterministic).

Indexes every symbol across GVLs, POU declarations, ST bodies, NWL / LD /
FBD / CFC / SFC operands and task call lists, classifies each reference
(``read`` / ``write`` / ``call`` / ``declaration``), flags declared
symbols that are never referenced, and never depends on iteration order —
output is sorted and stable across runs.

Device / SoftMotion I/O channel *names* surface wherever they are already
part of the IR (symbol-configuration GVLs, device paths); address-level
channel mappings are not extracted by the lower layers yet.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from .ir.models import ProjectSummary

TOKEN_RE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")

#: ST string literals ('...' with '' escapes, or "..." with "" escapes).
_ST_STRING_RE = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"")
#: IEC typed literals (T#5s, TIME#1m, 16#FF, INT#42, etc.).
_IEC_LIT_RE = re.compile(r"\b(?:[A-Za-z_]\w*|[0-9]+)#[\w.:+-]+")
#: CODESYS ``THIS^`` / ``SUPER^`` member dereference prefixes.
_THIS_SUPER_RE = re.compile(r"\b(?:THIS|SUPER)\s*\^\s*\.\s*", re.IGNORECASE)

_KEYWORDS = frozenset(
    [
        "PROGRAM", "FUNCTION_BLOCK", "FUNCTION", "INTERFACE", "IMPLEMENTS", "EXTENDS",
        "ACTION", "TRANSITION", "VAR", "VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT",
        "VAR_GLOBAL", "VAR_TEMP", "VAR_EXTERNAL", "VAR_CONFIG", "END_VAR", "STRUCT",
        "END_STRUCT", "TYPE", "END_TYPE", "ENUM", "IF", "THEN", "ELSIF", "ELSE",
        "END_IF", "FOR", "TO", "BY", "DO", "END_FOR", "WHILE", "END_WHILE", "REPEAT",
        "UNTIL", "CASE", "OF", "END_CASE", "RETURN", "EXIT", "TRUE", "FALSE", "AND",
        "OR", "XOR", "NOT", "MOD", "CONSTANT", "RETAIN", "PERSISTENT", "PUBLIC",
        "PRIVATE", "PROTECTED", "FINAL", "ABSTRACT", "SUPER", "THIS", "REF",
        "REFERENCE", "AT", "TASK",
    ]
)
_TYPES = frozenset(
    [
        "BOOL", "BYTE", "WORD", "DWORD", "LWORD", "SINT", "INT", "DINT", "LINT",
        "USINT", "UINT", "UDINT", "ULINT", "REAL", "LREAL", "TIME", "DATE", "TOD",
        "DT", "DATE_AND_TIME", "STRING", "WSTRING", "ANY", "ANY_NUM",
    ]
)
_SKIP = _KEYWORDS | _TYPES


def _tokens_of(text: str) -> list[str]:
    """Split ST-ish text into identifier tokens (comments & literals stripped)."""
    cleaned = re.sub(r"\(\*.*?\*\)", " ", text, flags=re.DOTALL)
    cleaned = re.sub(r"//.*", " ", cleaned)
    cleaned = _ST_STRING_RE.sub(" ", cleaned)
    cleaned = _IEC_LIT_RE.sub(" ", cleaned)
    cleaned = _THIS_SUPER_RE.sub("", cleaned)
    return TOKEN_RE.findall(cleaned)


def _record(
    refs: dict[tuple[str, str, str], int], symbol: str, kind: str, location: str
) -> None:
    """Count one reference; dotted paths also index their base segment."""
    for sym in {symbol, symbol.split(".", 1)[0]}:
        if sym and sym.upper() not in _SKIP:
            refs[(sym, kind, location)] += 1


def _scan_st(refs: dict[tuple[str, str, str], int], st_code: str, location: str) -> None:
    """Classify ST references: writes, calls and reads.

    String literals are stripped before tokenizing so message text can
    never masquerade as identifiers, and each statement is split once on
    ``:=``: a matching LHS records a write and only the RHS is scanned for
    reads, so ``x := x + 1`` records both while ``FOR i := 0 TO 10 DO``
    records ``i`` as a write only.
    """
    if not st_code.strip():
        return
    cleaned = re.sub(r"\(\*.*?\*\)", " ", st_code, flags=re.DOTALL)
    cleaned = re.sub(r"//.*", " ", cleaned)
    cleaned = _ST_STRING_RE.sub(" ", cleaned)
    cleaned = _THIS_SUPER_RE.sub("", cleaned)
    call_hits = set(re.findall(rf"({_TOKEN_SRC})\s*\(", cleaned))
    for stmt in re.split(r";|\n", cleaned):
        lhs, sep, rhs = stmt.partition(":=")
        reads_src = stmt
        if sep:
            m = _ASSIGN_TARGET_RE.match(lhs)
            if m:
                _record(refs, m.group(2), "write", location)
                reads_src = rhs
        for tok in _tokens_of(reads_src):
            if tok in call_hits:
                _record(refs, tok, "call", location)
            else:
                _record(refs, tok, "read", location)


_TOKEN_SRC = r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*"
_ASSIGN_TARGET_RE = re.compile(r"\s*(FOR\s+)?([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*$")
_IL_READ_OPS = frozenset({
    "LD", "LDN", "AND", "ANDN", "OR", "ORN", "XOR", "XORN", "NOT",
    "ADD", "SUB", "MUL", "DIV", "MOD", "GT", "GE", "EQ", "NE", "LE", "LT",
    "JMP", "JMPC", "JMPCN", "RET", "RETC", "RETCN",
})
_IL_WRITE_OPS = frozenset({"ST", "STN", "S", "R"})
_IL_CAL_OPS = frozenset({"CAL", "CALC", "CALCN"})
_IL_OPS = _IL_READ_OPS | _IL_WRITE_OPS | _IL_CAL_OPS
_IL_LABEL_RE = re.compile(r"^(?:[A-Za-z_]\w*\s*:\s*(?!=))+")
_IL_OPCODE_RE = re.compile(r"^([A-Za-z_]+)\b")
_IL_CAL_INST_RE = re.compile(r"^\s*([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)")


def _strip_il_comments(text: str) -> str:
    cleaned = re.sub(r"\(\*.*?\*\)", " ", text, flags=re.DOTALL)
    return re.sub(r"//.*", " ", cleaned)


def _il_line(text: str) -> tuple[str, str]:
    line = _IL_LABEL_RE.sub("", _strip_il_comments(text).strip()).strip()
    match = _IL_OPCODE_RE.match(line)
    if not match:
        return "", ""
    return match.group(1).upper(), line[match.end():].strip()


def _looks_like_il(text: str) -> bool:
    for raw in _strip_il_comments(text).splitlines():
        op, _ = _il_line(raw)
        if op:
            return op in _IL_OPS
    return False


def _scan_il_args(refs: dict[tuple[str, str, str], int], rest: str, location: str) -> None:
    open_i, close_i = rest.find("("), rest.rfind(")")
    if open_i < 0 or close_i <= open_i:
        return
    for arg in rest[open_i + 1:close_i].split(","):
        if "=>" in arg:
            _, _, rhs = arg.partition("=>")
            for tok in _tokens_of(rhs):
                _record(refs, tok, "write", location)
        elif ":=" in arg:
            _, _, rhs = arg.partition(":=")
            for tok in _tokens_of(rhs):
                _record(refs, tok, "read", location)
        else:
            for tok in _tokens_of(arg):
                _record(refs, tok, "read", location)


def _scan_il(refs: dict[tuple[str, str, str], int], il_code: str, location: str) -> None:
    """Classify raw IL lines without indexing opcode mnemonics as symbols."""
    if not il_code.strip():
        return
    for raw in _strip_il_comments(il_code).splitlines():
        op, rest = _il_line(raw)
        if not op:
            continue
        if op in _IL_WRITE_OPS:
            tokens = _tokens_of(rest)
            if tokens:
                _record(refs, tokens[0], "write", location)
        elif op in _IL_CAL_OPS:
            match = _IL_CAL_INST_RE.match(rest)
            if match:
                _record(refs, match.group(1), "call", location)
            _scan_il_args(refs, rest, location)
        elif op in _IL_READ_OPS:
            for tok in _tokens_of(rest):
                _record(refs, tok, "read", location)


def _scan_graphs(refs: dict[tuple[str, str, str], int], pou: Any) -> None:
    """Classify NWL / CFC / SFC operand references of one POU."""
    loc = str(pou.name)
    if isinstance(pou.nwl, dict):
        for net in pou.nwl.get("network_details", []):
            for c in net.get("contacts", []):
                _record(refs, str(c.get("operand") or ""), "read", loc)
            for c in net.get("coils", []):
                _record(refs, str(c.get("operand") or ""), "write", loc)
            for fb in net.get("fb_calls", []) + net.get("operations", []):
                _record(refs, str(fb.get("instance") or ""), "call", loc)
                snippet = str(fb.get("st_snippet") or "")
                if snippet:
                    if str(getattr(pou, "language", "") or "").upper() == "IL" or _looks_like_il(snippet):
                        _scan_il(refs, snippet, loc)
                    else:
                        _scan_st(refs, snippet, loc)
                for val in (fb.get("inputs") or {}).values():
                    for tok in _tokens_of(str(val)):
                        _record(refs, tok, "read", loc)
                for val in (fb.get("outputs") or {}).values():
                    _record(refs, val, "write", loc)
    if isinstance(pou.cfc, dict):
        for v in pou.cfc.get("inVariables", []):
            for tok in _tokens_of(str(v.get("expression") or "")):
                _record(refs, tok, "read", loc)
        for v in pou.cfc.get("outVariables", []):
            for tok in _tokens_of(str(v.get("expression") or "")):
                _record(refs, tok, "write", loc)
        for b in pou.cfc.get("blocks", []):
            _record(refs, str(b.get("instanceName") or ""), "call", loc)
    if isinstance(pou.sfc, dict):
        for t in pou.sfc.get("transitions", []):
            _record(refs, str(t.get("name") or ""), "read", loc)
            for tok in _tokens_of(str(t.get("condition") or "")):
                _record(refs, tok, "read", loc)
        for s in pou.sfc.get("steps", []):
            for a in s.get("actions", []):
                _record(refs, str(a.get("target") or ""), "call", loc)


def build_xref(projects: list[ProjectSummary]) -> dict[str, Any]:
    """Build the deterministic cross-reference index for parsed projects."""
    declared: dict[str, set[str]] = defaultdict(set)
    refs: dict[tuple[str, str, str], int] = defaultdict(int)

    for summary in projects:
        for gvl_name, variables in sorted(summary.gvls.items()):
            for v in variables:
                declared[v.name].add(f"GVL:{gvl_name}")
        for task in summary.tasks:
            for callee in task.calls:
                _record(refs, callee, "call", f"TASK:{task.name}")
        for pou in summary.pous:
            for v in pou.variables:
                declared[v.name].add(f"POU:{pou.name}")
            if (str(getattr(pou, "language", "") or "").upper() == "IL"
                    and str(pou.st_code or "").strip() and not pou.nwl):
                _scan_il(refs, pou.st_code, str(pou.name))
            else:
                _scan_st(refs, pou.st_code, str(pou.name))
            _scan_graphs(refs, pou)

    by_symbol: dict[str, dict[tuple[str, str], int]] = defaultdict(dict)
    for (symbol, kind, location), count in refs.items():
        by_symbol[symbol][(kind, location)] = count

    symbols: dict[str, Any] = {}
    n_refs = 0
    n_unused = 0
    for name in sorted(set(declared) | set(by_symbol)):
        entries = [
            {"kind": kind, "location": location, "count": by_symbol[name][(kind, location)]}
            for kind, location in sorted(by_symbol.get(name, {}))
        ]
        n_refs += len(entries)
        decl_locations = sorted(declared.get(name, ()))
        unused = bool(decl_locations) and not entries
        if unused:
            n_unused += 1
        symbols[name] = {
            "declared_in": decl_locations,
            "refs": entries,
            "unused": unused,
        }

    return {
        "stats": {
            "symbols": len(symbols),
            "references": n_refs,
            "unused": n_unused,
            "projects": len(projects),
        },
        "symbols": symbols,
    }
