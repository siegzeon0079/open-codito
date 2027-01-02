"""Structured Text expression formatting from FBD trees."""
from __future__ import annotations

import re
from typing import Any

_OP_PREC = {"OR": 1, "XOR": 2, "AND": 3, "=": 4, "<>": 4, "<": 4, "<=": 4, ">": 4, ">=": 4,
            "+": 5, "-": 5, "*": 6, "/": 6, "MOD": 6}
_BOX_OP = {"ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/", "MOD": "MOD", "EQ": "=", "NE": "<>",
           "GT": ">", "GE": ">=", "LT": "<", "LE": "<=", "AND": "AND", "OR": "OR", "XOR": "XOR"}
_GATE_ST = {"&": "AND", ">=1": "OR", "=1": "XOR"}
_SIMPLE_RE = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*$")


def _inputs(node: dict[str, Any]) -> list[dict[str, Any]]:
    return [it for it in node.get("inputs") or [] if isinstance(it, dict) and it.get("node") is not None]


def _data_inputs(node: dict[str, Any]) -> list[dict[str, Any]]:
    return [it for it in _inputs(node) if str(it.get("pin") or "").upper() != "EN"]


def _pin_node(item: Any) -> Any:
    return item.get("node") if isinstance(item, dict) else item


def _find_pin(node: dict[str, Any], pin: str) -> dict[str, Any] | None:
    return next((it for it in node.get("inputs") or [] if isinstance(it, dict)
                 and str(it.get("pin") or "").upper() == pin), None)


def _effective_node(item: Any) -> Any:
    node = _pin_node(item)
    if (isinstance(item, dict) and item.get("negated") and isinstance(node, dict)
            and node.get("kind") == "operand"):
        return {**node, "negated": not bool(node.get("negated"))}
    return node


def _sub_branch_ref(node: Any, vid: int, repl: Any) -> Any:
    if isinstance(node, dict):
        if node.get("kind") == "branch_ref" and node.get("var_id") == vid:
            return repl
        if node.get("kind") == "branch" and node.get("var_id") == vid:
            return {**node, "input": _sub_branch_ref(node.get("input"), vid, repl)}
        return {k: _sub_branch_ref(v, vid, repl) for k, v in node.items()}
    if isinstance(node, list):
        return [_sub_branch_ref(x, vid, repl) for x in node]
    return node


def _negate_text(expr: str) -> str:
    return (f"NOT {expr}" if _SIMPLE_RE.match(expr) else f"NOT ({expr})") if expr else expr


def _prec_of(node: Any) -> int:
    if not isinstance(node, dict):
        return 0
    if node.get("kind") == "gate":
        return _OP_PREC.get(_GATE_ST.get(str(node.get("op") or ""), ""), 0)
    if node.get("kind") == "box":
        return _OP_PREC.get(_BOX_OP.get(str(node.get("name") or "").upper(), ""), 0)
    return 0


def _pin_expr(item: Any, parent_prec: int = 0) -> str:
    expr = _st_expr(_pin_node(item), parent_prec)
    if isinstance(item, dict) and item.get("negated") and expr:
        return _negate_text(expr)
    return expr


def _st_box_expr(node: dict[str, Any], parent_prec: int = 0) -> str:
    name, items = str(node.get("name") or "").upper(), _data_inputs(node)
    if name in _BOX_OP:
        op = _BOX_OP[name]
        prec = _OP_PREC.get(op, 0)
        if len(items) >= 2:
            if op in ("AND", "OR", "XOR", "+", "*") and len(items) > 2:
                expr = f" {op} ".join(_pin_expr(it, prec) for it in items)
            else:
                left_item, right_item = items[0], items[1]
                left, right = _pin_expr(left_item, prec), _pin_expr(right_item, prec)
                if _prec_of(_pin_node(right_item)) == prec and op in ("-", "/", "MOD"):
                    right = f"({right})"
                expr = f"{left} {op} {right}".strip()
        elif items:
            expr = _pin_expr(items[0], 0)
        else:
            expr = name
        return f"({expr})" if prec and prec < parent_prec else expr
    if name == "MOVE":
        item = _find_pin(node, "IN") or (items[-1] if items else None)
        return _pin_expr(item, parent_prec) if item is not None else ""
    if name in ("NEG", "NOT") and items:
        inner = _pin_expr(items[0], 0)
        return f"-{inner}" if name == "NEG" else _negate_text(inner)
    call_name = str(node.get("instance") or node.get("name") or "FB")
    args = []
    for item in items:
        pin = str(item.get("pin") or "")
        val = _pin_expr(item, 0)
        if val and pin.upper() not in ("EN", "ENO"):
            args.append(f"{pin} := {val}" if pin else val)
    return f"{call_name}({', '.join(args)})"


def _st_expr(node: Any, parent_prec: int = 0) -> str:
    if not isinstance(node, dict):
        return str(node or "").strip()
    kind = node.get("kind")
    if kind == "operand":
        name = str(node.get("name") or "").strip()
        return f"NOT {name}" if node.get("negated") and name else name
    if kind == "gate":
        op = _GATE_ST.get(str(node.get("op") or ""), str(node.get("op") or "AND").upper())
        prec = _OP_PREC.get(op, 0)
        parts = [p for p in (_st_expr(ch, prec) for ch in node.get("inputs") or []) if p]
        expr = f" {op} ".join(parts) or "TRUE"
        if node.get("negated"):
            return f"NOT ({expr})"
        return f"({expr})" if prec and prec < parent_prec else expr
    if kind == "box":
        return _st_box_expr(node, parent_prec)
    return ""


def _unwrap_en_chain(en_item: dict[str, Any] | None) -> tuple[list[str], str]:
    if en_item is None or _pin_node(en_item) is None:
        return [], ""
    en_node = _pin_node(en_item)
    if isinstance(en_node, dict) and en_node.get("kind") == "box" and en_node.get("outputs"):
        pre = _st_box_statements(en_node)
        sub_en = _find_pin(en_node, "EN")
        _, cond = _unwrap_en_chain(sub_en) if en_node.get("en") else ([], "")
        if en_item.get("negated") and cond:
            cond = _negate_text(cond)
        return pre, cond
    return [], _pin_expr(en_item, 0)


def _st_box_statements(node: dict[str, Any]) -> list[str]:
    name = str(node.get("name") or "").upper()
    en_item = _find_pin(node, "EN") if node.get("en") else None
    pre_lines, en_cond = _unwrap_en_chain(en_item)
    if name == "EXECUTE":
        snippet = str(node.get("st_snippet") or "").strip()
        body = snippet.splitlines() if snippet else []
        if en_cond and body:
            return [*pre_lines, f"IF {en_cond} THEN", *(f"    {ln}" for ln in body), "END_IF;"]
        return [*pre_lines, *body]
    outputs = [o for o in node.get("outputs") or [] if isinstance(o, dict) and str(o.get("target") or "").strip()]
    inst, items = str(node.get("instance") or "").strip(), _data_inputs(node)
    if name in _BOX_OP or name in ("MOVE", "NEG", "NOT"):
        expr = _st_box_expr(node, 0)
        stmts = [
            f"IF {en_cond} THEN {out['target']} := {_negate_text(expr) if out.get('negated') else expr}; END_IF;"
            if en_cond
            else f"{out['target']} := {_negate_text(expr) if out.get('negated') else expr};"
            for out in outputs
        ]
        return [*pre_lines, *stmts] if outputs else pre_lines
    args = []
    for item in items:
        pin = str(item.get("pin") or "")
        val = _pin_expr(item, 0)
        if val and pin.upper() not in ("EN", "ENO"):
            args.append(f"{pin} := {val}" if pin else val)
    call_name = inst or str(node.get("name") or "FB")
    call_stmt = f"{call_name}({', '.join(args)});"
    lines = [f"IF {en_cond} THEN {call_stmt} END_IF;" if en_cond else call_stmt]
    for out in outputs:
        pin, target = str(out.get("pin") or ""), str(out.get("target"))
        rhs = f"{call_name}.{pin}" if pin else call_name
        lines.append(f"{target} := {_negate_text(rhs) if out.get('negated') else rhs};")
    return [*pre_lines, *lines]


def _st_root(root: Any) -> list[str]:
    if not isinstance(root, dict):
        return []
    kind = root.get("kind")
    if kind == "assign":
        target = str(root.get("target") or "").strip()
        if not target:
            return []
        cond, op = _st_expr(root.get("input"), 0), str(root.get("op") or "").upper()
        if op in ("S", "SET"):
            return [f"IF {cond} THEN {target} := TRUE; END_IF;"]
        if op in ("R", "RESET"):
            return [f"IF {cond} THEN {target} := FALSE; END_IF;"]
        if op == "JMP":
            jmp_cond = _negate_text(cond) if root.get("negated") else cond
            return [f"IF {jmp_cond} THEN JMP {target}; END_IF;"]
        return [f"{target} := {_negate_text(cond) if root.get('negated') else cond};"]
    if kind == "branch":
        src, vid, out = root.get("input"), root.get("var_id", -1), []
        for target in root.get("targets") or []:
            if not isinstance(target, dict):
                continue
            resolved = _sub_branch_ref(target, vid, src) if isinstance(vid, int) else target
            if resolved is target and target.get("kind") == "assign" and target.get("input") is None:
                resolved = {**target, "input": src}
            out.extend(_st_root(resolved))
        return out
    return _st_box_statements(root) if kind == "box" else []


def fbd_tree_to_st(nwl: dict) -> str:
    """Synthesize clean Structured Text statements from ``fbd_tree`` roots."""
    lines: list[str] = []
    for i, net in enumerate((nwl or {}).get("network_details") or []):
        if not isinstance(net, dict):
            continue
        idx, title = net.get("index", i + 1), str(net.get("title") or "")
        lines.append(f"(* Network {idx}" + (f": {title}" if title else "") + " *)")
        if net.get("out_commented"):
            lines.extend(["(* commented out *)", ""])
            continue
        for root in net.get("fbd_tree") or []:
            lines.extend(_st_root(root))
        lines.append("")
    return "\n".join(lines).rstrip()
