"""IEC 61131-3:2013 Instruction List (IL) operand semantics for NWL networks.

Parses raw IL instruction streams (Table 52 operators, ``N``/``C``/``CN``/``(``
modifiers, labels, deferred-parenthesis groups, ``CAL`` formal/positional
argument lists, and ``JMP``/``RET`` control flow) and synthesizes structured
IL semantics from NWL ``fbd_tree`` / flat network records.
"""

from __future__ import annotations

import re
from typing import Any


# IEC 61131-3:2013 Table 52 operator metadata: opcode -> (category, modifier)
def _build_op_table() -> dict[str, tuple[str, str]]:
    table: dict[str, tuple[str, str]] = {
        "LD": ("load", ""), "LDN": ("load", "N"),
        "ST": ("store", ""), "STN": ("store", "N"),
        "S": ("latch", ""), "R": ("latch", ""), "S1": ("latch", ""), "R1": ("latch", ""),
        "NOT": ("logic", ""), ")": ("close", ""),
    }
    for op in ("AND", "&", "OR", "XOR"):
        table.update({
            op: ("logic", ""), f"{op}N": ("logic", "N"),
            f"{op}(": ("logic", "("), f"{op}N(": ("logic", "N("),
        })
    for op in ("ADD", "SUB", "MUL", "DIV", "MOD"):
        table.update({op: ("arith", ""), f"{op}(": ("arith", "(")})
    for op in ("GT", "GE", "EQ", "NE", "LE", "LT"):
        table.update({op: ("compare", ""), f"{op}(": ("compare", "(")})
    for base, cat in (("JMP", "jump"), ("RET", "return"), ("CAL", "call")):
        table.update({base: (cat, ""), f"{base}C": (cat, "C"), f"{base}CN": (cat, "CN")})
    return table


IL_OP_TABLE: dict[str, tuple[str, str]] = _build_op_table()

_IEC_LITERALS = frozenset({"TRUE", "FALSE", "NULL"})
_TYPED_LIT_RE = re.compile(
    r"^(?:T|TIME|LT|LTIME|D|DATE|LD|LDATE|TOD|TIME_OF_DAY|DT|DATE_AND_TIME|"
    r"BOOL|BYTE|WORD|DWORD|LWORD|SINT|INT|DINT|LINT|USINT|UINT|UDINT|ULINT|"
    r"REAL|LREAL|STRING|WSTRING|2|8|16)#",
    re.IGNORECASE,
)
_LABEL_RE = re.compile(r"^([A-Za-z_]\w*)\s*:\s*(?!=)")
_OP_RE = re.compile(r"^(\)|&N?\(?|[A-Za-z_][A-Za-z0-9_]*\(?)(?=\s|$|\()")
_IDENT_RE = re.compile(r"%[IQM][XBWDL]?[0-9.]+|[A-Za-z_]\w*(?:\.[A-Za-z0-9_]+)*")
_GATE_IL = {"&": ("AND", "ANDN"), ">=1": ("OR", "ORN"), "=1": ("XOR", "XORN")}
_BOX_IL = {
    "ADD": "ADD", "SUB": "SUB", "MUL": "MUL", "DIV": "DIV", "MOD": "MOD",
    "GT": "GT", "GE": "GE", "EQ": "EQ", "NE": "NE", "LE": "LE", "LT": "LT",
    "AND": "AND", "OR": "OR", "XOR": "XOR", "NOT": "NOT",
}


def _strip_comments(text: str) -> str:
    """Strip ``(* ... *)`` and ``// ...`` comments while keeping string literals."""
    out: list[str] = []
    i, n = 0, len(text)
    in_str: str | None = None
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "$" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue
        if ch in ("'", '"'):
            in_str = ch
            out.append(ch)
            i += 1
        elif ch == "(" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*)", i + 2)
            if end < 0:
                break
            out.append(" ")
            i = end + 2
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i + 2)
            if nl < 0:
                break
            i = nl
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _extract_operand_tokens(expr: str) -> list[str]:
    """Extract variable/address tokens from an IL operand expression, skipping literals."""
    s = expr.strip()
    if not s:
        return []
    # Mask string literals and typed IEC literals (e.g. T#2s, 16#FF)
    masked = re.sub(r"'[^']*'|\"[^\"]*\"", " ", s)
    masked = re.sub(
        r"\b(?:T|TIME|LT|LTIME|D|DATE|LD|LDATE|TOD|TIME_OF_DAY|DT|DATE_AND_TIME|"
        r"BOOL|BYTE|WORD|DWORD|LWORD|SINT|INT|DINT|LINT|USINT|UINT|UDINT|ULINT|"
        r"REAL|LREAL|STRING|WSTRING|2|8|16)#[A-Za-z0-9_.:+-]+",
        " ",
        masked,
        flags=re.IGNORECASE,
    )
    tokens: list[str] = []
    for m in _IDENT_RE.finditer(masked):
        tok = m.group(0)
        up = tok.upper()
        if up in _IEC_LITERALS or up in IL_OP_TABLE:
            continue
        if tok not in tokens:
            tokens.append(tok)
    return tokens


def _split_balanced(text: str, sep: str = ",") -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    in_str: str | None = None
    for ch in text:
        if in_str:
            buf.append(ch)
            if ch == in_str:
                in_str = None
            continue
        if ch in ("'", '"'):
            in_str = ch
            buf.append(ch)
        elif ch in "([":
            depth += 1
            buf.append(ch)
        elif ch in ")]":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == sep and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _add_unique(dst: list[str], items: list[str]) -> None:
    for item in items:
        if item and item not in dst:
            dst.append(item)


def _parse_call_args(rest: str) -> tuple[str, list[dict[str, str]], list[str], list[str]]:
    """Split ``CAL inst(IN := x, Q => y)`` into target, args, reads, writes."""
    open_i = rest.find("(")
    if open_i < 0:
        return rest.strip(), [], [], []
    close_i = rest.rfind(")")
    inst = rest[:open_i].strip()
    inner = rest[open_i + 1 : close_i] if close_i > open_i else rest[open_i + 1 :]
    args: list[dict[str, str]] = []
    reads: list[str] = []
    writes: list[str] = []
    for raw_arg in _split_balanced(inner):
        if "=>" in raw_arg:
            pin, _, rhs = raw_arg.partition("=>")
            args.append({"pin": pin.strip(), "dir": "out", "value": rhs.strip()})
            _add_unique(writes, _extract_operand_tokens(rhs))
        elif ":=" in raw_arg:
            pin, _, rhs = raw_arg.partition(":=")
            args.append({"pin": pin.strip(), "dir": "in", "value": rhs.strip()})
            _add_unique(reads, _extract_operand_tokens(rhs))
        else:
            args.append({"pin": "", "dir": "pos", "value": raw_arg.strip()})
            _add_unique(reads, _extract_operand_tokens(raw_arg))
    return inst, args, reads, writes


def _make_inst(op: str, operand: str = "", *, label: str = "") -> dict[str, Any]:
    category, modifier = IL_OP_TABLE.get(op, ("other", ""))
    rec: dict[str, Any] = {
        "op": op, "modifier": modifier, "category": category, "operand": operand,
        "reads": [], "writes": [], "calls": [], "jumps": [],
    }
    if label:
        rec["label"] = label
    if category in ("load", "logic", "arith", "compare") and operand:
        rec["reads"] = _extract_operand_tokens(operand)
    elif category in ("store", "latch") and operand:
        rec["writes"] = _extract_operand_tokens(operand)
    elif category == "jump" and operand:
        rec["jumps"] = [operand]
    return rec


def parse_il_instructions(text: str) -> list[dict[str, Any]]:
    """Parse raw IEC 61131-3 IL text into structured semantic instruction dicts."""
    cleaned = _strip_comments(text)
    instructions: list[dict[str, Any]] = []
    pending_label = ""
    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line or line == "_IL_BODY":
            continue
        label = pending_label
        pending_label = ""
        while True:
            lm = _LABEL_RE.match(line)
            if not lm:
                break
            label = lm.group(1)
            line = line[lm.end() :].strip()
        if not line:
            pending_label = label
            continue
        om = _OP_RE.match(line)
        if not om:
            continue
        op = om.group(1).upper()
        if op not in IL_OP_TABLE:
            continue
        rest = line[om.end() :].strip()
        category, modifier = IL_OP_TABLE[op]
        if category == "call":
            inst_name, args, reads, writes = _parse_call_args(rest)
            rec = _make_inst(op, inst_name, label=label)
            if args:
                rec["args"] = args
            rec["reads"] = reads
            rec["writes"] = writes
            if inst_name and not _TYPED_LIT_RE.match(inst_name):
                rec["calls"] = [inst_name]
            instructions.append(rec)
            continue
        # Handle inline close paren on deferred operand e.g. ``ADD( xVal``
        rec = _make_inst(op, rest, label=label)
        rec["modifier"] = modifier
        instructions.append(rec)
    return instructions


def _il_from_tree_node(node: Any, out: list[dict[str, Any]], lead: tuple[str, str] | None = None) -> None:
    if not isinstance(node, dict):
        return
    kind = node.get("kind")
    if kind == "operand":
        name = str(node.get("name") or "").strip()
        if not name:
            return
        neg = bool(node.get("negated"))
        op = ("LDN" if neg else "LD") if lead is None else (lead[1] if neg else lead[0])
        out.append(_make_inst(op, name))
    elif kind == "gate":
        pair = _GATE_IL.get(str(node.get("op") or "&"), ("AND", "ANDN"))
        children = [c for c in (node.get("inputs") or []) if isinstance(c, dict)]
        if lead is not None:
            out.append(_make_inst(f"{lead[0]}("))
        if children:
            _il_from_tree_node(children[0], out, None)
            for child in children[1:]:
                if child.get("kind") == "operand":
                    _il_from_tree_node(child, out, pair)
                else:
                    out.append(_make_inst(f"{pair[0]}("))
                    _il_from_tree_node(child, out, None)
                    out.append(_make_inst(")"))
        if lead is not None:
            out.append(_make_inst(")"))
        if node.get("negated"):
            out.append(_make_inst("NOT"))
    elif kind == "box":
        _il_from_box(node, out, lead)


def _il_from_box(node: dict[str, Any], out: list[dict[str, Any]], lead: tuple[str, str] | None = None) -> None:
    bname = str(node.get("name") or "").upper()
    if bname == "EXECUTE":
        snippet = str(node.get("st_snippet") or "").strip()
        if snippet:
            out.extend(parse_il_instructions(snippet))
        return
    items = [
        it for it in (node.get("inputs") or [])
        if isinstance(it, dict) and str(it.get("pin") or "").upper() != "EN"
    ]
    if bname in _BOX_IL and len(items) >= 2:
        _il_from_tree_node(items[0].get("node"), out, lead)
        rhs = items[1].get("node")
        op = _BOX_IL[bname]
        if isinstance(rhs, dict) and rhs.get("kind") == "operand":
            out.append(_make_inst(op, str(rhs.get("name") or "").strip()))
        else:
            out.append(_make_inst(f"{op}("))
            _il_from_tree_node(rhs, out, None)
            out.append(_make_inst(")"))
    else:
        inst = str(node.get("instance") or node.get("name") or "FB").strip()
        rec = _make_inst("CAL", inst)
        rec["calls"] = [inst] if inst else []
        args: list[dict[str, str]] = []
        for it in items:
            pin = str(it.get("pin") or "")
            inner = it.get("node")
            val = str(inner.get("name") or "").strip() if isinstance(inner, dict) else ""
            if val:
                args.append({"pin": pin, "dir": "in" if pin else "pos", "value": val})
                _add_unique(rec["reads"], _extract_operand_tokens(val))
        if args:
            rec["args"] = args
        out.append(rec)
    for oitem in node.get("outputs") or []:
        if not isinstance(oitem, dict):
            continue
        tgt = str(oitem.get("target") or "").strip()
        if tgt:
            out.append(_make_inst("STN" if oitem.get("negated") else "ST", tgt))


def _il_from_root(root: Any, out: list[dict[str, Any]]) -> None:
    if not isinstance(root, dict):
        return
    kind = root.get("kind")
    if kind == "assign":
        tgt = str(root.get("target") or "").strip()
        if not tgt:
            return
        _il_from_tree_node(root.get("input"), out, None)
        op_up = str(root.get("op") or "").upper()
        if op_up in ("S", "SET"):
            out.append(_make_inst("S", tgt))
        elif op_up in ("R", "RESET"):
            out.append(_make_inst("R", tgt))
        elif op_up == "JMP":
            out.append(_make_inst("JMPC", tgt))
        else:
            out.append(_make_inst("STN" if root.get("negated") else "ST", tgt))
    elif kind == "branch":
        for t in root.get("targets") or []:
            if isinstance(t, dict) and t.get("kind") == "assign":
                _il_from_root({**t, "input": root.get("input")}, out)
            else:
                _il_from_root(t, out)
    elif kind == "box":
        _il_from_box(root, out, None)


def extract_il_semantics(network_details: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract deterministic IEC 61131-3 IL instruction & operand semantics."""
    opcodes: set[str] = set()
    labels: list[str] = []
    jumps: list[str] = []
    reads: list[str] = []
    writes: list[str] = []
    calls: list[str] = []
    nets_out: list[dict[str, Any]] = []
    total = 0

    for net in network_details:
        if not isinstance(net, dict):
            continue
        net_label = str(net.get("label") or "").strip()
        if net_label and net_label not in labels:
            labels.append(net_label)
        insts: list[dict[str, Any]] = []
        tree = net.get("fbd_tree") or []
        if tree:
            for root in tree:
                _il_from_root(root, insts)
        else:
            for op_rec in net.get("operations") or []:
                snippet = str(op_rec.get("st_snippet") or "").strip() if isinstance(op_rec, dict) else ""
                if snippet:
                    insts.extend(parse_il_instructions(snippet))
        for ins in insts:
            opcodes.add(ins["op"])
            lbl = ins.get("label")
            if lbl and lbl not in labels:
                labels.append(lbl)
            _add_unique(jumps, ins.get("jumps") or [])
            _add_unique(reads, ins.get("reads") or [])
            _add_unique(writes, ins.get("writes") or [])
            _add_unique(calls, ins.get("calls") or [])
        total += len(insts)
        nets_out.append({"index": net.get("index", len(nets_out) + 1), "label": net_label, "instructions": insts})

    return {
        "instruction_count": total, "opcodes": sorted(opcodes),
        "labels": labels, "jumps": jumps, "reads": reads,
        "writes": writes, "calls": calls, "networks": nets_out,
    }
