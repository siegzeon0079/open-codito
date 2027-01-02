"""IEC 61131-3:2013 Instruction List (IL) operand semantics for NWL networks."""

from __future__ import annotations

import re
from typing import Any


def _build_op_table() -> dict[str, tuple[str, str]]:
    table: dict[str, tuple[str, str]] = {
        "LD": ("load", ""), "LDN": ("load", "N"), "ST": ("store", ""), "STN": ("store", "N"),
        "S": ("latch", ""), "R": ("latch", ""), "S1": ("latch", ""), "R1": ("latch", ""),
        "NOT": ("logic", ""), ")": ("close", ""),
    }
    for op in ("AND", "&", "OR", "XOR"):
        table[op], table[f"{op}N"] = ("logic", ""), ("logic", "N")
        table[f"{op}("], table[f"{op}N("] = ("logic", "("), ("logic", "N(")
    for op in ("ADD", "SUB", "MUL", "DIV", "MOD"):
        table[op], table[f"{op}("] = ("arith", ""), ("arith", "(")
    for op in ("GT", "GE", "EQ", "NE", "LE", "LT"):
        table[op], table[f"{op}("] = ("compare", ""), ("compare", "(")
    for base, cat in (("JMP", "jump"), ("RET", "return"), ("CAL", "call")):
        table[base], table[f"{base}C"], table[f"{base}CN"] = (cat, ""), (cat, "C"), (cat, "CN")
    return table


IL_OP_TABLE: dict[str, tuple[str, str]] = _build_op_table()
_IEC_LITERALS = frozenset({"TRUE", "FALSE", "NULL"})
_TYPED_LIT_NAMES = (
    r"T|TIME|LT|LTIME|D|DATE|LD|LDATE|TOD|TIME_OF_DAY|DT|DATE_AND_TIME|"
    r"BOOL|BYTE|WORD|DWORD|LWORD|SINT|INT|DINT|LINT|USINT|UINT|UDINT|ULINT|"
    r"REAL|LREAL|STRING|WSTRING|2|8|16"
)
_TYPED_LIT_RE = re.compile(rf"^(?:{_TYPED_LIT_NAMES})#", re.IGNORECASE)
_TYPED_LIT_INLINE_RE = re.compile(rf"\b(?:{_TYPED_LIT_NAMES})#[A-Za-z0-9_.:+-]+", re.IGNORECASE)
_TYPED_STR_RE = re.compile(r"\bW?STRING\s*#\s*(?:'[^']*'|\"[^\"]*\")", re.IGNORECASE)
_SCI_FLOAT_RE = re.compile(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?e[+-]?\d+\b", re.IGNORECASE)
_LABEL_RE = re.compile(r"^([A-Za-z_]\w*)\s*:\s*(?!=)")
_OP_RE = re.compile(r"^(\)|&N?\(|[A-Za-z_][A-Za-z0-9_]*\(|(?:&N?|[A-Za-z_][A-Za-z0-9_]*)(?=\s|$))")
_IDENT_RE = re.compile(r"%[IQM][XBWDL]?[0-9.]+|[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")
_GATE_IL = {"&": ("AND", "ANDN"), ">=1": ("OR", "ORN"), "=1": ("XOR", "XORN")}
_BOX_LOGIC = {"AND": ("AND", "ANDN"), "OR": ("OR", "ORN"), "XOR": ("XOR", "XORN")}
_BOX_IL = {k: k for k in ("ADD", "SUB", "MUL", "DIV", "MOD", "GT", "GE", "EQ", "NE", "LE", "LT")}


def _scan_text(text: str, *, mask_str: bool = False) -> str:
    """Strip comments (or mask quoted string contents when ``mask_str=True``)."""
    out: list[str] = []
    i, n, in_str = 0, len(text), ""
    while i < n:
        ch = text[i]
        if in_str:
            if ch == "$" and i + 1 < n:
                out.append("  " if mask_str else text[i : i + 2])
                i += 2
                continue
            out.append(ch if (ch == in_str or not mask_str) else " ")
            if ch == in_str:
                in_str = ""
            i += 1
        elif ch in ("'", '"'):
            in_str = ch
            out.append(ch)
            i += 1
        elif not mask_str and ch == "(" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*)", i + 2)
            if end < 0:
                break
            out.append(" ")
            i = end + 2
        elif not mask_str and ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i + 2)
            if nl < 0:
                break
            i = nl
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _paren_delta(text: str) -> int:
    masked = _scan_text(text, mask_str=True)
    return masked.count("(") - masked.count(")")


def _extract_operand_tokens(expr: str) -> list[str]:
    """Extract variable/address tokens from an IL operand expression, skipping literals."""
    if not (s := expr.strip()):
        return []
    masked = _scan_text(_TYPED_STR_RE.sub(" ", s), mask_str=True).replace("'", " ").replace('"', " ")
    masked = _SCI_FLOAT_RE.sub(" ", _TYPED_LIT_INLINE_RE.sub(" ", masked))
    tokens: list[str] = []
    for m in _IDENT_RE.finditer(masked):
        tok = m.group(0)
        if tok.upper() not in _IEC_LITERALS and tok.upper() not in IL_OP_TABLE and tok not in tokens:
            tokens.append(tok)
    return tokens


def _split_balanced(text: str, sep: str = ",") -> list[str]:
    masked = _scan_text(text, mask_str=True)
    parts: list[str] = []
    start, depth = 0, 0
    for idx, ch in enumerate(masked):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif ch == sep and depth == 0:
            if part := text[start:idx].strip():
                parts.append(part)
            start = idx + 1
    if tail := text[start:].strip():
        parts.append(tail)
    return parts


def _add_unique(dst: list[str], items: list[str]) -> None:
    for item in items:
        if item and item not in dst:
            dst.append(item)


def _parse_call_args(rest: str) -> tuple[str, list[dict[str, str]], list[str], list[str]]:
    """Split ``CAL inst(IN := x, Q => y)`` into target, args, reads, writes."""
    if (open_i := rest.find("(")) < 0:
        return rest.strip(), [], [], []
    close_i = rest.rfind(")")
    inst = rest[:open_i].strip()
    inner = rest[open_i + 1 : close_i] if close_i > open_i else rest[open_i + 1 :]
    args, reads, writes = [], [], []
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
    raw_lines = _scan_text(text).splitlines()
    instructions: list[dict[str, Any]] = []
    pending_label = ""
    li = 0
    while li < len(raw_lines):
        line = raw_lines[li].strip()
        li += 1
        if not line or line == "_IL_BODY":
            continue
        label, pending_label = pending_label, ""
        while (lm := _LABEL_RE.match(line)) is not None:
            label, line = lm.group(1), line[lm.end() :].strip()
        if not line:
            pending_label = label
            continue
        if (om := _OP_RE.match(line)) is None:
            continue
        op, rest = om.group(1).upper(), line[om.end() :].strip()
        if op.endswith("(") and op not in IL_OP_TABLE and op[:-1] in IL_OP_TABLE:
            op, rest = op[:-1], f"({rest}"
        if op not in IL_OP_TABLE:
            continue
        if IL_OP_TABLE[op][0] == "call":
            while li < len(raw_lines) and (
                ("(" not in rest and raw_lines[li].lstrip().startswith("(")) or _paren_delta(rest) > 0
            ):
                if nxt := raw_lines[li].strip():
                    rest = f"{rest} {nxt}".strip()
                li += 1
            inst_name, args, reads, writes = _parse_call_args(rest)
            rec = _make_inst(op, inst_name, label=label)
            if args:
                rec["args"] = args
            rec["reads"], rec["writes"] = reads, writes
            if inst_name and not _TYPED_LIT_RE.match(inst_name):
                rec["calls"] = [inst_name]
            instructions.append(rec)
            continue
        if op == ")":
            instructions.append(_make_inst(")", label=label))
            while rest.lstrip().startswith(")"):
                rest = rest.lstrip()[1:]
                instructions.append(_make_inst(")"))
            continue
        closes = 0
        while rest.endswith(")") and _paren_delta(rest) < 0:
            rest, closes = rest[:-1].rstrip(), closes + 1
        instructions.append(_make_inst(op, rest, label=label))
        instructions.extend(_make_inst(")") for _ in range(closes))
    return instructions


def _eff_pin(item: dict[str, Any]) -> Any:
    node = item.get("node")
    if item.get("negated") and isinstance(node, dict) and node.get("kind") == "operand":
        return {**node, "negated": not bool(node.get("negated"))}
    return node


def _sub_branch(node: Any, vid: int, repl: Any) -> Any:
    if isinstance(node, dict):
        if node.get("kind") == "branch_ref" and node.get("var_id") == vid:
            return repl
        if node.get("kind") == "branch" and node.get("var_id") == vid:
            return {**node, "input": _sub_branch(node.get("input"), vid, repl)}
        return {k: _sub_branch(v, vid, repl) for k, v in node.items()}
    return [_sub_branch(x, vid, repl) for x in node] if isinstance(node, list) else node


def _emit_rhs(rhs: Any, out: list[dict[str, Any]], *, pair: tuple[str, str] | None = None, op: str = "") -> None:
    if pair is not None:
        if isinstance(rhs, dict) and rhs.get("kind") == "operand":
            _il_from_tree_node(rhs, out, pair)
        else:
            out.append(_make_inst(f"{pair[0]}("))
            _il_from_tree_node(rhs, out, None)
            out.append(_make_inst(")"))
    elif isinstance(rhs, dict) and rhs.get("kind") == "operand" and not rhs.get("negated"):
        out.append(_make_inst(op, str(rhs.get("name") or "").strip()))
    else:
        out.append(_make_inst(f"{op}("))
        _il_from_tree_node(rhs, out, None)
        out.append(_make_inst(")"))


def _il_from_tree_node(node: Any, out: list[dict[str, Any]], lead: tuple[str, str] | None = None) -> None:
    if not isinstance(node, dict):
        return
    kind = node.get("kind")
    if kind == "operand":
        if name := str(node.get("name") or "").strip():
            neg = bool(node.get("negated"))
            out.append(_make_inst(("LDN" if neg else "LD") if lead is None else (lead[1] if neg else lead[0]), name))
    elif kind == "gate":
        pair = _GATE_IL.get(str(node.get("op") or "&"), ("AND", "ANDN"))
        children = [c for c in (node.get("inputs") or []) if isinstance(c, dict)]
        if lead is not None:
            out.append(_make_inst(f"{lead[0]}("))
        if children:
            _il_from_tree_node(children[0], out, None)
            for child in children[1:]:
                _emit_rhs(child, out, pair=pair)
        if lead is not None:
            out.append(_make_inst(")"))
        if node.get("negated"):
            out.append(_make_inst("NOT"))
    elif kind == "box":
        _il_from_box(node, out, lead)


def _il_from_box(node: dict[str, Any], out: list[dict[str, Any]], lead: tuple[str, str] | None = None) -> None:
    bname = str(node.get("name") or "").upper()
    raw_in = [it for it in (node.get("inputs") or []) if isinstance(it, dict)]
    en_item = next((it for it in raw_in if str(it.get("pin") or "").upper() == "EN"), None)
    has_en = en_item is not None and en_item.get("node") is not None
    if has_en and en_item is not None:
        raw_en = en_item.get("node")
        _il_from_tree_node(_eff_pin(en_item), out, None)
        if en_item.get("negated") and not (isinstance(raw_en, dict) and raw_en.get("kind") == "operand"):
            out.append(_make_inst("NOT"))
    if bname == "EXECUTE":
        if snippet := str(node.get("st_snippet") or "").strip():
            out.extend(parse_il_instructions(snippet))
        return
    items = [it for it in raw_in if str(it.get("pin") or "").upper() != "EN" and it.get("node") is not None]
    is_fb = False
    if bname == "MOVE" and items:
        _il_from_tree_node(_eff_pin(items[-1]), out, lead)
    elif bname == "NOT" and items:
        _il_from_tree_node(_eff_pin(items[0]), out, lead)
        out.append(_make_inst("NOT"))
    elif bname in _BOX_LOGIC and items:
        _il_from_tree_node(_eff_pin(items[0]), out, lead)
        for it in items[1:]:
            _emit_rhs(_eff_pin(it), out, pair=_BOX_LOGIC[bname])
    elif bname in _BOX_IL and len(items) >= 2:
        _il_from_tree_node(_eff_pin(items[0]), out, lead)
        for it in items[1:]:
            _emit_rhs(_eff_pin(it), out, op=_BOX_IL[bname])
    else:
        is_fb = True
        inst = str(node.get("instance") or node.get("name") or "FB").strip()
        rec = _make_inst("CALC" if has_en else "CAL", inst)
        rec["calls"] = [inst] if inst else []
        args: list[dict[str, str]] = []
        for it in items:
            pin, inner = str(it.get("pin") or ""), _eff_pin(it)
            if isinstance(inner, dict) and inner.get("kind") != "operand":
                _il_from_tree_node(inner, out, None)
            if val := (str(inner.get("name") or "").strip() if isinstance(inner, dict) else ""):
                args.append({"pin": pin, "dir": "in" if pin else "pos", "value": val})
                _add_unique(rec["reads"], _extract_operand_tokens(val))
        if args:
            rec["args"] = args
        out.append(rec)
    inst_lbl = str(node.get("instance") or node.get("name") or "FB").strip()
    for oitem in node.get("outputs") or []:
        if isinstance(oitem, dict) and (tgt := str(oitem.get("target") or "").strip()):
            pin = str(oitem.get("pin") or "").strip()
            if is_fb and pin:
                out.append(_make_inst("LDN" if oitem.get("negated") else "LD", f"{inst_lbl}.{pin}"))
                out.append(_make_inst("ST", tgt))
            else:
                out.append(_make_inst("STN" if oitem.get("negated") else "ST", tgt))


def _il_from_root(root: Any, out: list[dict[str, Any]]) -> None:
    if not isinstance(root, dict):
        return
    kind = root.get("kind")
    if kind == "assign" and (tgt := str(root.get("target") or "").strip()):
        _il_from_tree_node(root.get("input"), out, None)
        op_up = str(root.get("op") or "").upper()
        if op_up in ("S", "SET"):
            out.append(_make_inst("S", tgt))
        elif op_up in ("R", "RESET"):
            out.append(_make_inst("R", tgt))
        elif op_up == "JMP":
            out.append(_make_inst("JMPCN" if root.get("negated") else "JMPC", tgt))
        else:
            out.append(_make_inst("STN" if root.get("negated") else "ST", tgt))
    elif kind == "branch":
        src, vid = root.get("input"), root.get("var_id", -1)
        for t in root.get("targets") or []:
            if isinstance(t, dict):
                res = _sub_branch(t, vid, src) if isinstance(vid, int) else t
                if res is t and t.get("kind") == "assign" and t.get("input") is None:
                    res = {**t, "input": src}
                _il_from_root(res, out)
    elif kind == "box":
        _il_from_box(root, out, None)


def extract_il_semantics(network_details: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract deterministic IEC 61131-3 IL instruction & operand semantics."""
    opcodes: set[str] = set()
    labels, jumps, reads, writes, calls = [], [], [], [], []
    nets_out: list[dict[str, Any]] = []
    total = 0
    for net in network_details:
        if not isinstance(net, dict):
            continue
        net_label = str(net.get("label") or "").strip()
        if net.get("out_commented"):
            nets_out.append({"index": net.get("index", len(nets_out) + 1), "label": net_label, "instructions": []})
            continue
        if net_label and net_label not in labels:
            labels.append(net_label)
        insts: list[dict[str, Any]] = []
        if tree := (net.get("fbd_tree") or []):
            for root in tree:
                _il_from_root(root, insts)
        else:
            for op_rec in net.get("operations") or []:
                if isinstance(op_rec, dict) and (snip := str(op_rec.get("st_snippet") or "").strip()):
                    insts.extend(parse_il_instructions(snip))
        for ins in insts:
            opcodes.add(ins["op"])
            if (lbl := ins.get("label")) and lbl not in labels:
                labels.append(lbl)
            _add_unique(jumps, ins.get("jumps") or [])
            _add_unique(reads, ins.get("reads") or [])
            _add_unique(writes, ins.get("writes") or [])
            _add_unique(calls, ins.get("calls") or [])
        total += len(insts)
        nets_out.append({"index": net.get("index", len(nets_out) + 1), "label": net_label, "instructions": insts})
    return {
        "instruction_count": total, "opcodes": sorted(opcodes), "labels": labels,
        "jumps": jumps, "reads": reads, "writes": writes, "calls": calls, "networks": nets_out,
    }
