"""Instruction List (IL) synthesis and ``fbd_tree``-backed ST lowering."""
from __future__ import annotations

import re
from typing import Any

from .fbd_tree_st import (
    _BOX_OP,
    _data_inputs,
    _effective_node,
    _find_pin,
    _pin_expr,
    _pin_node,
    _st_expr,
    _sub_branch_ref,
    fbd_tree_to_st,
)

__all__ = ["fbd_tree_to_st", "nwl_to_il"]

_GATE_IL = {"&": ("AND", "ANDN"), ">=1": ("OR", "ORN"), "=1": ("XOR", "XORN")}
_IL_ARITH = {"+": "ADD", "-": "SUB", "*": "MUL", "/": "DIV", "MOD": "MOD", "=": "EQ",
             "<>": "NE", ">": "GT", ">=": "GE", "<": "LT", "<=": "LE"}
_IL_READ_OPS = {"LD", "LDN", "AND", "ANDN", "&", "&N", "OR", "ORN", "XOR", "XORN", "NOT", "ADD",
                "SUB", "MUL", "DIV", "MOD", "GT", "GE", "EQ", "NE", "LE", "LT", "JMP", "JMPC",
                "JMPCN", "RET", "RETC", "RETCN"}
_IL_WRITE_OPS = {"ST", "STN", "S", "R", "S1", "R1"}
_IL_CAL_OPS = {"CAL", "CALC", "CALCN"}
_IL_OPCODES = _IL_READ_OPS | _IL_WRITE_OPS | _IL_CAL_OPS
_LABEL_RE = re.compile(r"^(?:[A-Za-z_]\w*\s*:\s*(?!=))+")
_OPCODE_RE = re.compile(r"^(&N?|[A-Za-z_][A-Za-z0-9_]*)\(?(?=\s|$|\()")


def _is_il_snippet(snippet: str) -> bool:
    cleaned = re.sub(r"\(\*.*?\*\)", " ", snippet, flags=re.DOTALL)
    for raw in cleaned.splitlines():
        line = _LABEL_RE.sub("", re.sub(r"//.*", " ", raw).strip()).strip()
        if line:
            match = _OPCODE_RE.match(line)
            return bool(match and match.group(1).upper() in _IL_OPCODES)
    return False


def _il_execute(node: dict[str, Any], lines: list[str]) -> None:
    snippet = str(node.get("st_snippet") or "").strip()
    if not snippet:
        return
    if _is_il_snippet(snippet):
        lines.extend(line.rstrip() for line in snippet.splitlines() if line.strip())
        return
    lines.append("(* EXECUTE (ST) *)")
    lines.extend(f"(* {raw.strip()} *)" for raw in snippet.splitlines() if raw.strip())


def _il_gate_into(gate: dict[str, Any], lines: list[str], pair: tuple[str, str]) -> None:
    inputs = [ch for ch in gate.get("inputs") or [] if isinstance(ch, dict)]
    if not inputs:
        lines.append("LD TRUE")
        return
    _il_emit(inputs[0], lines, None)
    for child in inputs[1:]:
        if child.get("kind") == "operand":
            _il_emit(child, lines, pair)
        else:
            lines.append(f"{pair[0]}(")
            _il_emit(child, lines, None)
            lines.append(")")


def _il_emit(node: Any, lines: list[str], lead: tuple[str, str] | None = None) -> None:
    if not isinstance(node, dict):
        name = str(node or "").strip()
        if name:
            lines.append(f"{lead[0] if lead else 'LD'} {name}")
        return
    kind = node.get("kind")
    if kind == "operand":
        name = str(node.get("name") or "").strip()
        if not name:
            return
        neg = bool(node.get("negated"))
        mnemonic = ("LDN" if neg else "LD") if lead is None else (lead[1] if neg else lead[0])
        lines.append(f"{mnemonic} {name}")
    elif kind == "gate":
        pair = _GATE_IL.get(str(node.get("op") or "&"), ("AND", "ANDN"))
        if lead is not None:
            lines.append(f"{lead[0]}(")
            _il_gate_into(node, lines, pair)
            lines.append(")")
        else:
            _il_gate_into(node, lines, pair)
        if node.get("negated"):
            lines.append("NOT")
    elif kind == "box":
        _il_box_expr(node, lines, lead)


def _il_emit_en(node: dict[str, Any], lines: list[str]) -> bool:
    en_item = _find_pin(node, "EN")
    if en_item is None or _pin_node(en_item) is None:
        return False
    en_node = _effective_node(en_item)
    if isinstance(en_node, dict) and en_node.get("kind") == "box" and en_node.get("outputs"):
        _il_root_box(en_node, lines)
    else:
        raw_en = _pin_node(en_item)
        _il_emit(en_node, lines, None)
        if en_item.get("negated") and not (isinstance(raw_en, dict) and raw_en.get("kind") == "operand"):
            lines.append("NOT")
    return True


def _il_cal(node: dict[str, Any], lines: list[str], *, has_en: bool = False) -> None:
    inst = str(node.get("instance") or node.get("name") or "FB").strip()
    args = []
    for item in _data_inputs(node):
        pin, val = str(item.get("pin") or ""), _pin_expr(item, 0)
        if val and pin.upper() not in ("EN", "ENO"):
            args.append(f"{pin} := {val}" if pin else val)
    lines.append(f"{'CALC' if has_en else 'CAL'} {inst}({', '.join(args)})")
    for out in node.get("outputs") or []:
        if not isinstance(out, dict):
            continue
        target, pin = str(out.get("target") or "").strip(), str(out.get("pin") or "")
        if target:
            if pin:
                lines.append(f"{'LDN' if out.get('negated') else 'LD'} {inst}.{pin}")
            lines.append(f"ST {target}")


def _il_value_text(item: Any) -> str:
    node = _effective_node(item)
    if isinstance(node, dict) and node.get("kind") == "operand":
        name = str(node.get("name") or "").strip()
        return f"NOT {name}" if node.get("negated") and name else name
    return _st_expr(node, 0)


def _il_box_expr(node: dict[str, Any], lines: list[str], lead: tuple[str, str] | None) -> None:
    name, items = str(node.get("name") or "").upper(), _data_inputs(node)
    has_en = _il_emit_en(node, lines)
    if name == "EXECUTE":
        _il_execute(node, lines)
    elif name == "MOVE":
        if items:
            _il_emit(_effective_node(items[-1]), lines, lead)
    elif name == "NOT":
        if items:
            _il_emit(_effective_node(items[0]), lines, lead)
        lines.append("NOT")
    elif name == "NEG":
        if items:
            _il_emit(_effective_node(items[0]), lines, lead)
            lines.append("MUL -1")
    elif name in _BOX_OP:
        op = _BOX_OP[name]
        if op in ("AND", "OR", "XOR"):
            pair = {"AND": ("AND", "ANDN"), "OR": ("OR", "ORN"), "XOR": ("XOR", "XORN")}[op]
            if items:
                _il_emit(_effective_node(items[0]), lines, lead)
                for item in items[1:]:
                    child = _effective_node(item)
                    if isinstance(child, dict) and child.get("kind") == "operand":
                        _il_emit(child, lines, pair)
                    else:
                        lines.append(f"{pair[0]}(")
                        _il_emit(child, lines, None)
                        lines.append(")")
        elif len(items) >= 2:
            _il_emit(_effective_node(items[0]), lines, lead)
            mnemonic = _IL_ARITH.get(op, name)
            for item in items[1:]:
                rhs = _effective_node(item)
                if isinstance(rhs, dict) and rhs.get("kind") == "operand" and not rhs.get("negated"):
                    val = _il_value_text(item)
                    lines.append(f"{mnemonic} {val}" if val else mnemonic)
                else:
                    lines.append(f"{mnemonic}(")
                    _il_emit(rhs, lines, None)
                    lines.append(")")
        elif items:
            _il_emit(_effective_node(items[0]), lines, lead)
            lines.append(_IL_ARITH.get(op, name))
    else:
        _il_cal(node, lines, has_en=has_en)


def _il_root_box(node: dict[str, Any], lines: list[str]) -> None:
    name = str(node.get("name") or "").upper()
    if name == "EXECUTE":
        _il_emit_en(node, lines)
        _il_execute(node, lines)
    elif name in _BOX_OP or name in ("MOVE", "NEG", "NOT"):
        _il_box_expr(node, lines, None)
        for out in node.get("outputs") or []:
            target = str(out.get("target") or "").strip() if isinstance(out, dict) else ""
            if target:
                lines.append(f"{'STN' if out.get('negated') else 'ST'} {target}")
    else:
        has_en = _il_emit_en(node, lines)
        _il_cal(node, lines, has_en=has_en)


def _il_assign(input_node: Any, target: str, op: str, negated: bool, lines: list[str]) -> None:
    if not target:
        return
    _il_emit(input_node, lines, None)
    op_up = op.upper()
    if op_up in ("S", "SET"):
        lines.append(f"S {target}")
    elif op_up in ("R", "RESET"):
        lines.append(f"R {target}")
    elif op_up == "JMP":
        lines.append(f"{'JMPCN' if negated else 'JMPC'} {target}")
    else:
        lines.append(f"{'STN' if negated else 'ST'} {target}")


def _il_root(root: Any, lines: list[str]) -> None:
    if not isinstance(root, dict):
        return
    kind = root.get("kind")
    if kind == "assign":
        _il_assign(root.get("input"), str(root.get("target") or "").strip(),
                   str(root.get("op") or ""), bool(root.get("negated")), lines)
    elif kind == "branch":
        source, vid = root.get("input"), root.get("var_id", -1)
        for target in root.get("targets") or []:
            if not isinstance(target, dict):
                continue
            resolved = _sub_branch_ref(target, vid, source) if isinstance(vid, int) else target
            if resolved is target and target.get("kind") == "assign" and target.get("input") is None:
                resolved = {**target, "input": source}
            _il_root(resolved, lines)
    elif kind == "box":
        _il_root_box(root, lines)


def _flat_box_node(rec: dict[str, Any]) -> dict[str, Any]:
    inputs = []
    for pin, raw in (rec.get("inputs") or {}).items():
        value = str(raw or "").strip()
        if value:
            neg = value.upper().startswith("NOT ")
            inputs.append({"pin": str(pin), "node": {"kind": "operand", "name": value[4:].strip() if neg else value,
                                                       "negated": neg, "edge": ""}, "negated": False, "edge": ""})
    outputs = [{"pin": str(pin), "target": str(raw).strip(), "negated": False}
               for pin, raw in (rec.get("outputs") or {}).items() if str(raw or "").strip()]
    return {"kind": "box", "name": str(rec.get("box_type") or rec.get("name") or "FB"),
            "instance": str(rec.get("instance") or ""), "call_type": str(rec.get("call_type") or ""),
            "inputs": inputs, "outputs": outputs, "eno_targets": [], "st_snippet": str(rec.get("st_snippet") or "")}


def _il_flat(net: dict[str, Any], lines: list[str]) -> None:
    for rec in list(net.get("fb_calls") or []) + list(net.get("operations") or []):
        if isinstance(rec, dict):
            _il_root_box(_flat_box_node(rec), lines)
    contacts = [c for c in net.get("contacts") or [] if isinstance(c, dict) and str(c.get("operand") or "").strip()]
    for i, contact in enumerate(contacts):
        neg = str(contact.get("kind") or "").upper() in ("NC", "NOT") or bool(contact.get("negated"))
        op = ("LD" if i == 0 else "AND") + ("N" if neg else "")
        lines.append(f"{op} {str(contact.get('operand') or '').strip()}")
    coil_cond = False
    for coil in net.get("coils") or []:
        if not isinstance(coil, dict):
            continue
        operand = str(coil.get("operand") or "").strip()
        if not operand:
            continue
        if not contacts and not coil_cond:
            condition = str(coil.get("condition") or "").strip()
            if condition:
                lines.append(f"LD {condition}")
                coil_cond = True
        kind = str(coil.get("kind") or "OUT").upper()
        if kind in ("S", "SET"):
            lines.append(f"S {operand}")
        elif kind in ("R", "RESET"):
            lines.append(f"R {operand}")
        elif kind == "JMP":
            lines.append(f"JMPC {operand}")
        elif kind in ("NC", "NOT") or coil.get("negated"):
            lines.append(f"STN {operand}")
        else:
            lines.append(f"ST {operand}")


def nwl_to_il(nwl: dict) -> str:
    """Synthesize clean IEC 61131-3 Instruction List mnemonics from NWL."""
    out: list[str] = []
    for i, net in enumerate((nwl or {}).get("network_details") or []):
        if not isinstance(net, dict):
            continue
        idx, title = net.get("index", i + 1), str(net.get("title") or "").strip()
        out.append(f"(* Network {idx}: {title} *)" if title else f"(* Network {idx} *)")
        if net.get("out_commented"):
            out.extend(["(* commented out *)", ""])
            continue
        lines: list[str] = []
        net_label = str(net.get("label") or "").strip()
        if net_label:
            lines.append(f"{net_label}:")
        tree = net.get("fbd_tree") or []
        if tree:
            for root in tree:
                _il_root(root, lines)
        else:
            _il_flat(net, lines)
        out.extend(lines)
        out.append("")
    return "\n".join(out).rstrip()
