"""CODESYS LD2 ``LadderDataModel`` JSON decoding."""

from __future__ import annotations

import json
from typing import Any


def _records(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return next((value[k] for k in ("Elements", "InnerList", "Items", "Branches")
                     if isinstance(value.get(k), list)), [])
    return []


def _truthy(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes")
    return bool(value)


def _first_text(el: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = el.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _operand_expr(node: Any) -> str:
    if isinstance(node, str):
        return node.strip()
    if not isinstance(node, dict):
        return ""
    for key in ("Expression", "Operand", "VariableName", "Variable", "Identifier", "Address", "Name"):
        value = node.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _op_expr(el: dict[str, Any]) -> str:
    op = el.get("Operand")
    if isinstance(op, dict) and (expr := _operand_expr(op)):
        return expr
    if isinstance(op, str) and op.strip():
        return op.strip()
    return _first_text(el, "Expression", "VariableName", "Variable", "Operand", "Identifier", "Address")


def _modifier(el: dict[str, Any]) -> dict[str, Any]:
    op = el.get("Operand")
    mod = op.get("Modifier") if isinstance(op, dict) else None
    if not isinstance(mod, dict):
        mod = el.get("Modifier")
    return mod if isinstance(mod, dict) else {}


def _marker(el: dict[str, Any]) -> str:
    keys = ("$type", "ElementType", "ContactType", "CoilType", "ContactKind", "CoilKind", "Kind", "Type")
    return " ".join(str(el.get(key) or "") for key in keys).lower()


def _edge(marker: str, mod: dict[str, Any]) -> str:
    raw = str(mod.get("Edge") or mod.get("EdgeType") or "").strip().upper()
    if _truthy(mod.get("Falling")) or any(t in marker for t in ("falling", "negativeedge", "f_trig")):
        return "N"
    if _truthy(mod.get("Rising")) or any(t in marker for t in ("rising", "positiveedge", "r_trig")):
        return "P"
    if raw in ("P", "RISING", "POSITIVE"):
        return "P"
    return "N" if raw in ("N", "FALLING", "NEGATIVE") else ""


def _negated(marker: str, mod: dict[str, Any]) -> bool:
    if any(_truthy(mod.get(k)) for k in ("Negation", "Negated", "Not", "Invert", "Inverted")):
        return True
    return any(tok in marker for tok in ("normallyclosed", "contactnc", "coilneg", "coilnot", "negated"))


def _contact_info(el: dict[str, Any]) -> tuple[str, str, bool, str]:
    marker, mod = _marker(el), _modifier(el)
    edge, neg = _edge(marker, mod), _negated(marker, mod)
    return _op_expr(el), ("NC" if neg else (edge or "NO")), neg, edge


def _coil_info(el: dict[str, Any]) -> tuple[str, str, bool, str]:
    marker, mod = _marker(el), _modifier(el)
    edge, neg = _edge(marker, mod), _negated(marker, mod)
    if "reset" in marker or "coilr" in marker or _truthy(mod.get("Reset")):
        kind = "R"
    elif "set" in marker or "coils" in marker or _truthy(mod.get("Set")):
        kind = "S"
    else:
        kind = "NOT" if neg else (edge or "OUT")
    return _op_expr(el), kind, neg, edge


def _operand_node(name: str, negated: bool = False, edge: str = "") -> dict[str, Any]:
    return {"kind": "operand", "name": name, "negated": bool(negated), "edge": edge}


def _call_type(raw: Any, marker: str, instance: str) -> str:
    if isinstance(raw, str) and raw.strip():
        if not raw.strip().isdigit():
            return raw.strip()
        raw = int(raw.strip())
    if isinstance(raw, int) and not isinstance(raw, bool):
        return "FunctionBlock" if raw == 2 else "Function"
    if "functionblock" in marker or "function_block" in marker:
        return "FunctionBlock"
    return "FunctionBlock" if instance else "Function"


def _gate(op: str, parts: list[dict[str, Any] | None]) -> dict[str, Any] | None:
    flat: list[dict[str, Any]] = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        if part.get("kind") == "gate" and part.get("op") == op and not part.get("negated"):
            flat.extend(x for x in part.get("inputs") or [] if isinstance(x, dict))
        else:
            flat.append(part)
    if not flat:
        return None
    return flat[0] if len(flat) == 1 else {"kind": "gate", "op": op, "inputs": flat, "negated": False}


def _node_text(node: Any) -> str:
    if not isinstance(node, dict):
        return ""
    kind = node.get("kind")
    if kind == "operand":
        name, edge = str(node.get("name") or ""), str(node.get("edge") or "")
        text = f"{edge}({name})" if edge in ("P", "N") else name
        return f"NOT {text}" if node.get("negated") and name else text
    if kind == "gate":
        op = str(node.get("op") or "&")
        sep = {"&": " AND ", ">=1": " OR ", "=1": " XOR "}.get(op, f" {op} ")
        inner = sep.join(_node_text(x) for x in node.get("inputs") or [] if isinstance(x, dict))
        return f"NOT ({inner})" if node.get("negated") else inner
    if kind == "box":
        name = str(node.get("name") or "FB")
        if name.upper() == "EXECUTE":
            return "EXECUTE(" + " ".join(str(node.get("st_snippet") or "").split()) + ")"
        inst = str(node.get("instance") or "")
        args = [f"{p.get('pin')} := {_node_text(p.get('node'))}" for p in node.get("inputs") or []
                if isinstance(p, dict) and p.get("node") is not None
                and str(p.get("pin") or "").upper() != "EN" and _node_text(p.get("node"))]
        outs = [f"{o.get('pin')}=>{o.get('target')}" for o in node.get("outputs") or []
                if isinstance(o, dict) and o.get("target")]
        head = f"{inst}:{name}" if inst else name
        return f"{head}({', '.join(args)}" + (f" | {', '.join(outs)})" if outs else ")")
    if kind == "assign":
        target, cond = str(node.get("target") or ""), _node_text(node.get("input")) or "TRUE"
        op = node.get("op")
        return f"{target}{f'[{op}]' if op else ''} := {cond}"
    return ""


def _empty_summary() -> dict[str, Any]:
    return {"mode": "LD", "networks": 0, "boxes": 0, "contacts": 0, "nc_contacts": 0,
            "coils": 0, "branches": 0, "fb_calls": 0, "executes": 0, "titles": [],
            "network_details": []}


def _decode_network(network: dict[str, Any], index: int) -> dict[str, Any]:
    seq = network.get("Sequence")
    elements = _records(seq) if isinstance(seq, dict) else _records(network)
    detail: dict[str, Any] = {
        "index": index, "id": network.get("Id"),
        "title": _first_text(network, "Title", "Name", "Label"),
        "comment": "", "label": _first_text(network, "Label"), "out_commented": False,
        "branch_defs": {}, "contacts": [], "coils": [], "boxes": [],
        "parallel_branches": [], "comments": [], "fb_calls": [], "operations": [],
        "rungs": [], "box_count": 0, "fbd_tree": [],
    }

    def build_box(el: dict[str, Any], base_chain: dict[str, Any] | None) -> dict[str, Any]:
        marker = _marker(el)
        box_type = _first_text(el, "BlockType", "TypeName", "FunctionName", "BoxType") or marker.strip()
        inst_raw = el.get("Instance")
        instance = (_operand_expr(inst_raw) if isinstance(inst_raw, dict)
                    else _first_text(el, "InstanceName", "Instance"))
        if isinstance(inst_raw, str) and inst_raw.strip():
            instance = inst_raw.strip()
        raw_inputs = el.get("Inputs") if isinstance(el.get("Inputs"), list) else []
        raw_outputs = el.get("Outputs") if isinstance(el.get("Outputs"), list) else []
        en = _truthy(el.get("En")) or _truthy(el.get("EN"))
        eno = _truthy(el.get("Eno")) or _truthy(el.get("ENO"))

        def pin_name(container: Any) -> str:
            pin = container.get("Pin") if isinstance(container, dict) else None
            return _first_text(pin, "Name") if isinstance(pin, dict) else ""

        pin_names = [pin_name(item) for item in raw_inputs]
        en = en or any(name.upper() == "EN" for name in pin_names)
        non_en = len(raw_inputs) - (1 if en and any(name.upper() == "EN" for name in pin_names) else 0)
        ast_inputs: list[dict[str, Any]] = []
        pos = 1
        for idx, item in enumerate(raw_inputs):
            pname = pin_names[idx]
            if not pname:
                if en and idx == 0:
                    pname = "EN"
                else:
                    pname = "IN" if non_en == 1 else f"IN{pos}"
                    pos += 1
            seq_obj = item.get("Sequence") if isinstance(item, dict) else None
            node = None
            if isinstance(seq_obj, dict):
                is_rail_pin = pname.upper() == "EN" or (not en and idx == 0)
                node_chain, _ = run(_records(seq_obj), None, [], record_contacts=is_rail_pin)
                node = node_chain
            ast_inputs.append({"pin": pname, "node": node, "negated": False, "edge": ""})

        if base_chain is not None:
            slot = next(
                (p for p in ast_inputs if p["pin"].upper() == "EN" and p["node"] is None),
                None,
            )
            if slot is None:
                slot = next(
                    (p for p in ast_inputs if p["node"] is None and p["pin"].upper() not in ("EN", "ENO")),
                    None,
                )
            if slot is None:
                slot = next((p for p in ast_inputs if p["node"] is None), None)
            if slot is not None:
                slot["node"] = base_chain

        ast_outputs: list[dict[str, Any]] = []
        declared_out_pins: list[str] = []
        for idx, item in enumerate(raw_outputs):
            if not isinstance(item, dict):
                continue
            raw_pname = pin_name(item)
            if raw_pname:
                declared_out_pins.append(raw_pname)
            pname = raw_pname or ("ENO" if eno and idx == 0 else "OUT")
            ov = item.get("OutVariable")
            target = _op_expr(ov) if isinstance(ov, dict) else (ov.strip() if isinstance(ov, str) else "")
            if not target:
                target = _op_expr(item)
            if target:
                ast_outputs.append({"pin": pname, "target": target, "negated": False})

        ctype = _call_type(el.get("CallType"), marker, instance)
        box_node = {
            "kind": "box", "name": box_type, "instance": instance, "call_type": ctype,
            "en": en, "eno": eno, "inputs": ast_inputs, "outputs": ast_outputs,
            "eno_targets": [], "st_snippet": "",
        }
        flat_inputs = {
            p["pin"]: _node_text(p.get("node"))
            for p in ast_inputs
            if _node_text(p.get("node"))
        }
        flat_outputs = {o["pin"]: o["target"] for o in ast_outputs if o.get("target")}
        rec: dict[str, Any] = {
            "box_type": box_type, "call_type": ctype, "instance": instance,
            "en": en, "eno": eno, "inputs": flat_inputs, "outputs": flat_outputs,
            "id": el.get("Id"),
        }
        if declared_out_pins:
            rec["output_pins"] = declared_out_pins
        detail["boxes"].append(rec)
        detail["fb_calls" if ctype.lower() == "functionblock" else "operations"].append(rec)
        return box_node

    def build_st_box(el: dict[str, Any]) -> dict[str, Any]:
        code = str(el.get("Code") or "").strip()
        rec = {
            "box_type": "EXECUTE", "call_type": "Execute", "instance": "",
            "en": False, "eno": False, "inputs": {}, "outputs": {},
            "id": el.get("Id"), "st_snippet": code,
        }
        detail["operations"].append(rec)
        detail["boxes"].append(rec)
        return {
            "kind": "box", "name": "EXECUTE", "instance": "", "call_type": "Execute",
            "en": False, "eno": False, "inputs": [], "outputs": [],
            "eno_targets": [], "st_snippet": code,
        }

    def run(
        items: list[Any],
        base: dict[str, Any] | None,
        roots: list[dict[str, Any]],
        *,
        record_contacts: bool = True,
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        chain = base
        for el in items:
            if not isinstance(el, dict):
                continue
            marker = _marker(el)
            if "comment" in marker and "contact" not in marker:
                text = _first_text(el, "Text", "Comment", "Content", "Value")
                if text:
                    detail["comments"].append(text)
                continue
            if "structuredtext" in marker:
                ex = build_st_box(el)
                chain = ex if chain is None else _gate("&", [chain, ex])
                continue
            if "contact" in marker:
                name, kind, neg, edge = _contact_info(el)
                if name:
                    if record_contacts:
                        detail["contacts"].append(
                            {"operand": name, "type": "BOOL", "kind": kind, "id": el.get("Id")}
                        )
                    node = _operand_node(name, neg, edge)
                    chain = node if chain is None else _gate("&", [chain, node])
                continue
            if "coil" in marker:
                name, kind, neg, edge = _coil_info(el)
                if name:
                    detail["coils"].append(
                        {"operand": name, "type": "BOOL", "kind": kind,
                         "condition": _node_text(chain) or "TRUE", "id": el.get("Id")}
                    )
                    roots.append(
                        {
                            "kind": "assign", "target": name,
                            "op": kind if kind in ("S", "R") else "",
                            "negated": neg, "edge": edge if kind in ("P", "N") else "",
                            "input": chain if chain is not None else _operand_node("TRUE"),
                        }
                    )
                chain = None
                continue
            if "parallel" in marker or "branch" in marker:
                branches = el.get("Branches")
                if isinstance(branches, list) and branches:
                    branch_texts: list[str] = []
                    for branch in branches:
                        branch_roots: list[dict[str, Any]] = []
                        br_chain, _ = run(_records(branch), chain, branch_roots, record_contacts=record_contacts)
                        roots.extend(branch_roots)
                        text = " ; ".join(_node_text(r) for r in branch_roots if _node_text(r))
                        branch_texts.append(text or _node_text(br_chain))
                    detail["parallel_branches"].append(
                        {"mode": _first_text(el, "Mode", "Kind") or "Parallel",
                         "input": _node_text(chain) or "RAIL",
                         "branches": branch_texts, "id": el.get("Id")}
                    )
                    chain = None
                else:
                    detail["parallel_branches"].append(
                        {"mode": _first_text(el, "Mode", "Kind") or "Parallel",
                         "input": _node_text(chain) or "RAIL", "branches": [], "id": el.get("Id")}
                    )
                continue
            if "box" in marker or "block" in marker or "function" in marker:
                chain = build_box(el, chain)
                continue
            name = _op_expr(el)
            if name:
                node = _operand_node(name)
                chain = node if chain is None else _gate("&", [chain, node])
        return chain, roots

    roots: list[dict[str, Any]] = []
    tail, _ = run(elements, None, roots)
    if tail is not None:
        roots.append(tail)
    detail["comment"] = "\n".join(detail["comments"])
    detail["box_count"] = len(detail["boxes"])
    detail["rungs"] = [_node_text(r) for r in roots if _node_text(r)]
    detail["fbd_tree"] = roots
    return detail


def summarize(impl: dict[str, Any]) -> dict[str, Any]:
    """Decode ``Implementation.ModelJson`` into the standard NWL summary shape."""
    model: Any = impl.get("ModelJson")
    if isinstance(model, str):
        try:
            model = json.loads(model)
        except json.JSONDecodeError:
            return _empty_summary()
    if not isinstance(model, dict) or (
        model.get("$type") and not str(model["$type"]).startswith("LadderDataModel")
    ):
        return _empty_summary()

    networks: list[dict[str, Any]] = []
    for index, network in enumerate(_records(model.get("Networks")), 1):
        if isinstance(network, dict):
            networks.append(_decode_network(network, index))

    result = _empty_summary()
    result.update(
        networks=len(networks),
        boxes=sum(net["box_count"] for net in networks),
        contacts=sum(len(net["contacts"]) for net in networks),
        nc_contacts=sum(sum(contact["kind"] == "NC" for contact in net["contacts"]) for net in networks),
        coils=sum(len(net["coils"]) for net in networks),
        branches=sum(len(net["parallel_branches"]) for net in networks),
        fb_calls=sum(len(net["fb_calls"]) for net in networks),
        executes=sum(
            1 for net in networks for op in net["operations"] if op.get("box_type") == "EXECUTE"
        ),
        titles=[net["title"] for net in networks if net["title"]],
        network_details=networks,
    )
    return result
