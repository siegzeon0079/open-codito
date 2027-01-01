"""Lower Structured Text AST statements into NWL-compatible FBD trees."""

from __future__ import annotations

from typing import Any

from ..iec_decl import parse_iec_var_decls
from .parser import parse_st

_GATES = {"AND": "&", "OR": ">=1", "XOR": "=1"}
_BOX_OPS = {"=": "EQ", "<>": "NE", "<": "LT", "<=": "LE", ">": "GT", ">=": "GE",
            "+": "ADD", "-": "SUB", "*": "MUL", "/": "DIV", "MOD": "MOD"}
_OP_PREC = {
    "OR": 1, "OR_ELSE": 1, "XOR": 2, "AND": 3, "AND_THEN": 3, "&": 3,
    "=": 4, "<>": 4, "<": 4, "<=": 4, ">": 4, ">=": 4,
    "+": 5, "-": 5, "*": 6, "/": 6, "MOD": 6,
}
_NON_ASSOC = frozenset({"-", "/", "MOD"})


def _operand(name: str) -> dict[str, Any]:
    return {"kind": "operand", "name": str(name), "negated": False, "edge": ""}


def _pin(pin: str, node: dict[str, Any]) -> dict[str, Any]:
    return {"pin": str(pin), "node": node, "negated": False, "edge": ""}


def _output(pin: str, target: str) -> dict[str, Any]:
    return {"pin": str(pin), "target": str(target), "negated": False}


def _box(name: str, *, instance: str = "", call_type: str = "", inputs: list[dict[str, Any]] | None = None,
         outputs: list[dict[str, Any]] | None = None, en: bool = False, eno: bool = False, snippet: str = "",
         en_input: dict[str, Any] | None = None) -> dict[str, Any]:
    node: dict[str, Any] = {
        "kind": "box", "name": str(name), "instance": str(instance), "call_type": str(call_type or name),
        "en": bool(en), "eno": bool(eno), "inputs": list(inputs or []), "outputs": list(outputs or []),
        "eno_targets": [], "st_snippet": str(snippet),
    }
    if en_input is not None:
        node["en_input"] = en_input
    return node


def _lit_text(value: Any) -> str:
    return ("TRUE" if value else "FALSE") if isinstance(value, bool) else str(value)


def _expr_target(expr: Any) -> str:
    if isinstance(expr, dict) and expr.get("kind") == "var":
        return str(expr.get("name") or "")
    return _fmt_expr(expr)


def _fmt_expr(expr: Any) -> str:
    if not isinstance(expr, dict):
        return str(expr)
    kind = expr.get("kind")
    if kind == "var":
        return str(expr.get("name") or "")
    if kind == "lit":
        return _lit_text(expr.get("value"))
    if kind == "unary":
        operand = expr.get("operand")
        inner = _fmt_expr(operand)
        if isinstance(operand, dict) and operand.get("kind") == "binary":
            inner = f"({inner})"
        return f"{expr.get('op') or ''} {inner}".strip()
    if kind == "binary":
        op = str(expr.get("op") or "")
        op_up = op.upper()
        prec = _OP_PREC.get(op_up, 0)
        left, right = expr.get("left"), expr.get("right")
        ltxt, rtxt = _fmt_expr(left), _fmt_expr(right)
        if isinstance(left, dict) and left.get("kind") == "binary":
            lprec = _OP_PREC.get(str(left.get("op") or "").upper(), 0)
            if lprec < prec:
                ltxt = f"({ltxt})"
        if isinstance(right, dict) and right.get("kind") == "binary":
            rprec = _OP_PREC.get(str(right.get("op") or "").upper(), 0)
            if rprec < prec or (rprec == prec and op_up in _NON_ASSOC):
                rtxt = f"({rtxt})"
        return f"{ltxt} {op} {rtxt}".strip()
    if kind == "call":
        base = f"{expr.get('name') or ''}({_fmt_args(expr.get('args') or [])})"
        return base + str(expr.get("postfix") or "")
    if kind == "postfix":
        return f"{_fmt_expr(expr.get('base'))}{expr.get('postfix') or ''}"
    return str(kind or "")


def _fmt_args(args: list[Any]) -> str:
    parts: list[str] = []
    for arg in args:
        if not isinstance(arg, dict):
            continue
        pin = arg.get("pin")
        sep = f"{pin} := " if pin and arg.get("dir") != "out" else (f"{pin} => " if pin else "")
        parts.append(sep + _fmt_expr(arg.get("expr")))
    return ", ".join(parts)


def _fmt_stmt(stmt: Any, level: int = 0) -> list[str]:
    if not isinstance(stmt, dict):
        return [str(stmt)]
    ind, kind = "    " * level, stmt.get("kind")
    if kind == "assign":
        op = "REF=" if stmt.get("op") == "REF=" else ":="
        return [f"{ind}{stmt.get('target') or ''} {op} {_fmt_expr(stmt.get('expr'))};"]
    if kind == "call":
        return [f"{ind}{_fmt_expr(stmt)};"]
    if kind == "if":
        lines: list[str] = []
        for idx, branch in enumerate(stmt.get("branches") or []):
            cond = branch.get("cond")
            if idx == 0:
                lines.append(f"{ind}IF {_fmt_expr(cond)} THEN")
            elif cond is None:
                lines.append(f"{ind}ELSE")
            else:
                lines.append(f"{ind}ELSIF {_fmt_expr(cond)} THEN")
            for child in branch.get("body") or []:
                lines.extend(_fmt_stmt(child, level + 1))
        return [*lines, f"{ind}END_IF;"]
    if kind == "case":
        lines = [f"{ind}CASE {_fmt_expr(stmt.get('selector'))} OF"]
        for arm in stmt.get("arms") or []:
            labels = ", ".join(str(x) for x in (arm.get("labels") or []))
            lines.append(f"{ind}    {labels}:")
            for child in arm.get("body") or []:
                lines.extend(_fmt_stmt(child, level + 2))
        if stmt.get("else_body"):
            lines.append(f"{ind}ELSE")
            for child in stmt.get("else_body") or []:
                lines.extend(_fmt_stmt(child, level + 1))
        return [*lines, f"{ind}END_CASE;"]
    if kind == "for":
        step = f" BY {_fmt_expr(stmt.get('step'))}" if stmt.get("step") is not None else ""
        lines = [f"{ind}FOR {stmt.get('var') or ''} := {_fmt_expr(stmt.get('start'))} "
                 f"TO {_fmt_expr(stmt.get('end'))}{step} DO"]
        for child in stmt.get("body") or []:
            lines.extend(_fmt_stmt(child, level + 1))
        return [*lines, f"{ind}END_FOR;"]
    if kind == "while":
        lines = [f"{ind}WHILE {_fmt_expr(stmt.get('cond'))} DO"]
        for child in stmt.get("body") or []:
            lines.extend(_fmt_stmt(child, level + 1))
        return [*lines, f"{ind}END_WHILE;"]
    if kind == "repeat":
        lines = [f"{ind}REPEAT"]
        for child in stmt.get("body") or []:
            lines.extend(_fmt_stmt(child, level + 1))
        lines.append(f"{ind}UNTIL {_fmt_expr(stmt.get('until'))}")
        return [*lines, f"{ind}END_REPEAT;"]
    if kind in ("return", "exit"):
        return [f"{ind}{str(kind).upper()};"]
    if kind == "raw":
        raw = str(stmt.get("text") or "").strip()
        if not raw:
            return [ind]
        return [ind + line if line.strip() else "" for line in raw.splitlines()]
    return [ind + str(stmt)]


def _lower_expr(expr: Any, var_types: dict[str, str]) -> dict[str, Any]:
    if not isinstance(expr, dict):
        return _operand(_lit_text(expr))
    kind = expr.get("kind")
    if kind == "var":
        return _operand(str(expr.get("name") or ""))
    if kind == "lit":
        return _operand(_lit_text(expr.get("value")))
    if kind == "unary":
        op = str(expr.get("op") or "").upper()
        child = _lower_expr(expr.get("operand"), var_types)
        if op == "NOT":
            if child.get("kind") == "operand":
                return {**child, "negated": not bool(child.get("negated"))}
            return {"kind": "gate", "op": "&", "inputs": [child], "negated": True}
        if op == "+":
            return child
        if op == "-":
            return _box("NEG", call_type="Neg", inputs=[_pin("IN", child)])
        return child
    if kind == "binary":
        op = str(expr.get("op") or "").upper()
        if op in _GATES:
            gate_op, parts = _GATES[op], []
            for side in (expr.get("left"), expr.get("right")):
                node = _lower_expr(side, var_types)
                if node.get("kind") == "gate" and node.get("op") == gate_op and not node.get("negated"):
                    parts.extend(node.get("inputs") or [])
                else:
                    parts.append(node)
            return {"kind": "gate", "op": gate_op, "inputs": parts, "negated": False}
        box_name = _BOX_OPS.get(op, op or "OP")
        left = _lower_expr(expr.get("left"), var_types)
        right = _lower_expr(expr.get("right"), var_types)
        return _box(box_name, call_type=box_name, inputs=[_pin("IN1", left), _pin("IN2", right)])
    if kind == "call":
        return _lower_call_expr(expr, var_types)
    return _operand(_fmt_expr(expr))


def _call_pins(args: list[Any],
               var_types: dict[str, str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    in_args = [a for a in args if isinstance(a, dict) and a.get("dir") != "out"]
    inputs = [_pin(str(a.get("pin") or ("IN" if len(in_args) == 1 else f"IN{i}")),
                   _lower_expr(a.get("expr"), var_types)) for i, a in enumerate(in_args, 1)]
    outputs = [_output(str(a.get("pin") or "OUT"), _expr_target(a.get("expr")))
               for a in args if isinstance(a, dict) and a.get("dir") == "out"]
    return inputs, outputs


def _lower_call_expr(call: dict[str, Any], var_types: dict[str, str]) -> dict[str, Any]:
    inputs, outputs = _call_pins(call.get("args") or [], var_types)
    name = str(call.get("name") or "FUNCTION") + str(call.get("postfix") or "")
    return _box(name, call_type="Function", inputs=inputs, outputs=outputs)


def _type_for(name: str, var_types: dict[str, str] | None) -> str:
    if not var_types:
        return ""
    if name in var_types:
        return str(var_types[name] or "").strip()
    low = name.lower()
    for key, value in var_types.items():
        if str(key).lower() == low:
            return str(value or "").strip()
    return ""


def _lower_call_stmt(stmt: dict[str, Any], var_types: dict[str, str]) -> dict[str, Any]:
    name, args = str(stmt.get("name") or ""), stmt.get("args") or []
    declared = _type_for(name, var_types)
    has_named = any(isinstance(a, dict) and a.get("pin") for a in args)
    if declared:
        box_name, instance, ctype = declared, name, "FunctionBlock"
    elif has_named:
        box_name, instance, ctype = name, name, "FunctionBlock"
    else:
        box_name, instance, ctype = name, "", "Function"
    inputs, outputs = _call_pins(args, var_types)
    return _box(box_name, instance=instance, call_type=ctype, inputs=inputs, outputs=outputs)


def _is_bool_lit(expr: Any, value: bool) -> bool:
    return (isinstance(expr, dict) and expr.get("kind") == "lit"
            and isinstance(expr.get("value"), bool) and expr.get("value") is value)


def _is_simple_if(stmt: dict[str, Any]) -> bool:
    branches = stmt.get("branches") or []
    if len(branches) != 1 or branches[0].get("cond") is None:
        return False
    body = branches[0].get("body") or []
    return 1 <= len(body) <= 3 and all(
        isinstance(s, dict) and s.get("kind") in ("assign", "call") for s in body)


def _lower_simple_if(stmt: dict[str, Any], var_types: dict[str, str]) -> list[dict[str, Any]]:
    branch = (stmt.get("branches") or [{}])[0]
    cond_node: dict[str, Any] = _lower_expr(branch.get("cond"), var_types)
    roots: list[dict[str, Any]] = []
    for child in branch.get("body") or []:
        if child.get("kind") == "assign":
            target, expr = str(child.get("target") or ""), child.get("expr")
            if _is_bool_lit(expr, True) or _is_bool_lit(expr, False):
                op = "S" if _is_bool_lit(expr, True) else "R"
                roots.append({"kind": "assign", "target": target, "op": op, "negated": False,
                              "edge": "", "input": cond_node})
                continue
            roots.append(_box("MOVE", call_type="Move", en=True, en_input=cond_node,
                              inputs=[_pin("EN", cond_node), _pin("IN", _lower_expr(expr, var_types))],
                              outputs=[_output("OUT", target)]))
            continue
        node = _lower_call_stmt(child, var_types)
        node["en_input"], node["en"] = cond_node, True
        node["inputs"].insert(0, _pin("EN", cond_node))
        roots.append(node)
    return roots


def _execute_box(stmt: dict[str, Any]) -> dict[str, Any]:
    snippet = "\n".join(_fmt_stmt(stmt, 0)).strip()
    return _box("EXECUTE", instance="", call_type="None", inputs=[], outputs=[], snippet=snippet)


def _lower_stmt(stmt: dict[str, Any], var_types: dict[str, str]) -> list[dict[str, Any]]:
    kind = stmt.get("kind")
    if kind == "assign":
        target = str(stmt.get("target") or "")
        if stmt.get("op") == "REF=":
            return [_execute_box(stmt)]
        return [{"kind": "assign", "target": target, "op": "", "negated": False,
                 "edge": "", "input": _lower_expr(stmt.get("expr"), var_types)}]
    if kind == "call":
        return [_lower_call_stmt(stmt, var_types)]
    if kind == "if" and _is_simple_if(stmt):
        return _lower_simple_if(stmt, var_types)
    return [_execute_box(stmt)]


def _title(stmt: dict[str, Any]) -> str:
    kind = stmt.get("kind")
    if kind == "assign":
        return str(stmt.get("target") or "Assign")
    if kind == "call":
        return str(stmt.get("name") or "Call")
    if kind == "raw":
        text = str(stmt.get("text") or "")
        return next((ln.strip() for ln in text.splitlines() if ln.strip()), "EXECUTE")[:48]
    return str(kind or "ST").upper()


def lower_st_to_networks(
    code: str, *, var_types: dict[str, str] | None = None
) -> list[dict[str, Any]]:
    """Parse and lower ST source into virtual NWL network dicts."""
    types = {str(k): str(v) for k, v in (var_types or {}).items() if str(k)}
    networks: list[dict[str, Any]] = []
    for idx, stmt in enumerate(parse_st(code), 1):
        if isinstance(stmt, dict):
            networks.append({"index": idx, "title": _title(stmt), "fbd_tree": _lower_stmt(stmt, types)})
    return networks


def _pou_var_types(pou: dict[str, Any]) -> dict[str, str]:
    types: dict[str, str] = {}
    given = pou.get("var_types")
    if isinstance(given, dict):
        types.update({str(k): str(v) for k, v in given.items() if str(k) and v})
    variables = pou.get("variables")
    if isinstance(variables, (list, tuple)):
        for var in variables:
            if isinstance(var, dict):
                name = var.get("name") or var.get("Name")
                dtype = var.get("data_type") or var.get("type") or var.get("DataType")
            else:
                name, dtype = getattr(var, "name", None), getattr(var, "data_type", None)
            if name and dtype:
                types.setdefault(str(name), str(dtype))
    raw_decl = pou.get("raw_decl")
    if isinstance(raw_decl, str) and raw_decl.strip():
        for decl in parse_iec_var_decls(raw_decl):
            types.setdefault(decl.name, decl.data_type)
    return types


def st_pou_to_flow_pou(pou: dict[str, Any]) -> dict[str, Any]:
    """Build a virtual FBD-flow POU dict from an ST POU dict."""
    networks = lower_st_to_networks(str(pou.get("st_code") or ""), var_types=_pou_var_types(pou))
    name = str(pou.get("name") or pou.get("pou_name") or "ST")
    return {"name": name, "pou_type": str(pou.get("pou_type") or "PROGRAM"), "language": "ST",
            "nwl": {"network_details": networks, "mode": "FBD"}}
