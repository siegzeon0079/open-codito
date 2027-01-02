"""NWL (LD / FBD / IL) network decoding from 0x28092002 NetworkList objects.

Turns the binary network graph into plain deterministic dicts: contacts,
coils, FB calls, operations, parallel branches and readable rung
expressions.
"""

from __future__ import annotations

from typing import Any

from .guids import (
    NWL_TYPE_ASSIGN,
    NWL_TYPE_BOX,
    NWL_TYPE_BRANCH_VAR,
    NWL_TYPE_EXEC_ST,
    NWL_TYPE_OPERAND,
    NWL_TYPE_OPERAND_REF,
    NWL_TYPE_PARALLEL_BRANCH,
    NWL_TYPE_RAIL_PASS,
)
from .il_ops import extract_il_semantics
from .nwl_tree import build_fbd_tree
from .wire import extract_text_document


def flag_bits(node: dict[str, Any] | None) -> int:
    if not isinstance(node, dict):
        return 0
    fl = node.get("Flags")
    if isinstance(fl, dict):
        return int(fl.get("Flags") or 0)
    return int(fl or 0)


def contact_kind(flags: int) -> str:
    if flags & 0x08:
        return "P"
    if flags & 0x10:
        return "N"
    if flags & 0x01:
        return "NC"
    return "NO"


def coil_kind(flags: int) -> str:
    if (flags & 0x03) == 0x03 or (flags & 0x04):
        return "R"
    if flags & 0x02:
        return "S"
    if flags & 0x08:
        return "P"
    if flags & 0x10:
        return "N"
    if flags & 0x01:
        return "NOT"
    return "OUT"


def decode_network(net: dict[str, Any], index: int) -> dict[str, Any]:
    contacts: list[dict[str, Any]] = []
    coils: list[dict[str, Any]] = []
    fb_calls: list[dict[str, Any]] = []
    operations: list[dict[str, Any]] = []
    parallel_branches: list[dict[str, Any]] = []
    branch_defs: dict[int, str] = {}
    rungs: list[str] = []
    box_count = 0
    seq_order = 0

    def fmt_operand(op: dict[str, Any] | None, *, is_contact_ctx: bool = False) -> tuple[str, dict[str, Any] | None]:
        nonlocal seq_order
        if not isinstance(op, dict):
            return "", None
        name = str(op.get("Operand") or "").strip()
        flags = flag_bits(op)
        # SP13/SP14 binary operands carry no ``Boolean`` marker at all.
        no_marker = is_contact_ctx and "Boolean" not in op and str(op.get("Type") or "").upper() == "BOOL"
        is_bool = bool(op.get("Boolean")) or no_marker
        if is_contact_ctx and is_bool and name:
            kind = contact_kind(flags)
            rec = {
                "operand": name,
                "type": str(op.get("Type") or "BOOL"),
                "kind": kind,
                "flags": flags,
                "id": op.get("Id"),
                "order": seq_order,
            }
            seq_order += 1
            contacts.append(rec)
            if kind == "NC":
                return f"NOT {name}", rec
            if kind in ("P", "N"):
                return f"{kind}({name})", rec
            return name, rec
        if flags & 0x01 and name:
            return f"NOT {name}", None
        return name, None

    def eval_node(node: Any, *, bool_ctx: bool = True) -> str:
        nonlocal box_count, seq_order
        if node is None:
            return "RAIL"
        if not isinstance(node, dict):
            return str(node)
        ntype = str(node.get("_type") or "")

        if ntype == NWL_TYPE_RAIL_PASS:
            inp = node.get("Input")
            if inp is None:
                return "RAIL"
            expr = eval_node(inp, bool_ctx=bool_ctx)
            if flag_bits(node) & 0x01:
                return f"NOT ({expr})"
            return expr

        if ntype == NWL_TYPE_OPERAND_REF:
            op = node.get("Operand")
            expr, _ = fmt_operand(op, is_contact_ctx=bool_ctx)
            return expr or "?"

        if ntype == NWL_TYPE_OPERAND:
            expr, _ = fmt_operand(node, is_contact_ctx=bool_ctx)
            return expr or "?"

        if ntype == NWL_TYPE_BRANCH_VAR:
            vid = int(node.get("VarId") or 0)
            inp = node.get("Input")
            if inp is not None:
                expr = eval_node(inp, bool_ctx=True)
                branch_defs[vid] = expr
                return f"B{vid} := {expr}"
            return f"B{vid}"

        if ntype == NWL_TYPE_PARALLEL_BRANCH:
            mode = str(node.get("Mode") or "Sequential")
            inp_expr = eval_node(node.get("Input"), bool_ctx=True) if node.get("Input") is not None else "RAIL"
            tree_exprs = [eval_node(t, bool_ctx=True) for t in (node.get("Trees") or [])]
            parallel_branches.append(
                {
                    "mode": mode,
                    "input": inp_expr,
                    "branches": tree_exprs,
                    "id": node.get("Id"),
                }
            )
            if len(tree_exprs) > 1:
                joined = " OR ".join(f"({e})" for e in tree_exprs)
            else:
                joined = tree_exprs[0] if tree_exprs else "RAIL"
            if inp_expr and inp_expr != "RAIL":
                return f"({inp_expr}) AND ({joined})"
            return joined

        if ntype == NWL_TYPE_EXEC_ST:
            st_text = extract_text_document(node.get("STSnippet")).strip()
            return f"EXECUTE({st_text})"

        if ntype == NWL_TYPE_ASSIGN:
            rval = eval_node(node.get("RValue"), bool_ctx=True)
            assign_flags = flag_bits(node)
            out_items = (node.get("OutputItems") or {}).get("OutputItems") or []
            targets: list[str] = []
            for o in out_items:
                if not isinstance(o, dict):
                    continue
                oname = str(o.get("Operand") or "").strip()
                if not oname:
                    continue
                cflags = assign_flags | flag_bits(o)
                ckind = "JMP" if (o.get("Boolean") is False and (cflags & 0x04)) else coil_kind(cflags)
                coils.append(
                    {
                        "operand": oname,
                        "type": str(o.get("Type") or "BOOL"),
                        "kind": ckind,
                        "flags": cflags,
                        "condition": rval,
                        "id": o.get("Id"),
                    }
                )
                targets.append(f"{oname}[{ckind}]" if ckind != "OUT" else oname)
            tgt_str = ", ".join(targets) or "?"
            return f"{tgt_str} := {rval}"

        if ntype == NWL_TYPE_BOX:
            box_count += 1
            btype = str(node.get("BoxType") or "")
            ctype = str(node.get("CallType") or "")
            en = bool(node.get("EN"))
            eno = bool(node.get("ENO"))
            inst_obj = node.get("Instance")
            inst_name = str(inst_obj.get("Operand") or "").strip() if isinstance(inst_obj, dict) else ""

            in_names = (node.get("InputParam") or {}).get("Names") or []
            in_items = node.get("InputItems") or []
            out_names = (node.get("OutputParam") or {}).get("Names") or []
            out_items = (node.get("OutputItems") or {}).get("OutputItems") or []

            in_flags_list = node.get("InputFlags") or []

            def _apply_input_flag(expr: str, idx: int) -> str:
                if idx >= len(in_flags_list) or not isinstance(in_flags_list[idx], dict):
                    return expr
                fbits = int(in_flags_list[idx].get("Flags") or 0)
                if not fbits or expr == "RAIL":
                    return expr
                if fbits & 0x01:
                    expr = f"NOT {expr}"
                if fbits & 0x10:
                    expr = f"P({expr})"
                elif fbits & 0x20:
                    expr = f"N({expr})"
                return expr

            # Ladder/FBD boolean combinators (AND / OR)
            if ctype in ("And", "Or") and not inst_name:
                op_sep = " AND " if ctype == "And" else " OR "
                parts: list[str] = []
                for idx, item in enumerate(in_items):
                    pe = _apply_input_flag(eval_node(item, bool_ctx=True), idx)
                    if pe and pe != "RAIL":
                        parts.append(pe)
                if ctype == "Or" and len(parts) > 1:
                    parallel_branches.append({"mode": "OR", "input": "RAIL", "branches": parts, "id": node.get("Id")})
                return "RAIL" if not parts else (parts[0] if len(parts) == 1 else "(" + op_sep.join(parts) + ")")

            # Map formal / positional inputs
            inputs: dict[str, str] = {}
            pos_idx = 1
            for idx, item in enumerate(in_items):
                if idx < len(in_names) and in_names[idx]:
                    pname = str(in_names[idx])
                elif en and idx == 0:
                    pname = "EN"
                else:
                    non_en_total = len(in_items) - (1 if en else 0)
                    pname = "IN" if non_en_total == 1 else f"IN{pos_idx}"
                    pos_idx += 1
                is_bool_pin = pname in ("EN", "CLK", "IN") and (ctype == "FunctionBlock" or pname == "EN")
                inputs[pname] = _apply_input_flag(eval_node(item, bool_ctx=is_bool_pin), idx)

            # Map formal outputs (1:1 aligned with OutputParam.Names)
            outputs: dict[str, str] = {}
            for idx, oitem in enumerate(out_items):
                if idx < len(out_names) and out_names[idx]:
                    pname = str(out_names[idx])
                else:
                    pname = "ENO" if eno and idx == 0 else "OUT"
                if isinstance(oitem, dict):
                    oname = str(oitem.get("Operand") or "").strip()
                    if oname:
                        outputs[pname] = oname

            st_snippet = ""
            if node.get("ProvidesSTSnippet") and isinstance(node.get("STSnippet"), dict):
                st_holder = node["STSnippet"]
                if isinstance(st_holder.get("STSnippet"), dict):
                    st_holder = st_holder["STSnippet"]
                st_snippet = extract_text_document(st_holder).strip()

            rec: dict[str, Any] = {
                "box_type": btype,
                "call_type": ctype,
                "instance": inst_name,
                "en": en,
                "eno": eno,
                "inputs": inputs,
                "outputs": outputs,
                "id": node.get("Id"),
                "order": seq_order,
            }
            seq_order += 1
            declared_out_pins = [str(n) for n in out_names if n]
            if declared_out_pins:
                rec["output_pins"] = declared_out_pins
            if st_snippet:
                rec["st_snippet"] = st_snippet

            if ctype == "FunctionBlock":
                fb_calls.append(rec)
            else:
                operations.append(rec)

            # Build readable expression
            cmp_ops = {"Eq": "=", "Ne": "<>", "Ge": ">=", "Le": "<=", "Gt": ">", "Lt": "<"}
            if ctype in cmp_ops and "IN1" in inputs and "IN2" in inputs:
                expr = f"({inputs['IN1']} {cmp_ops[ctype]} {inputs['IN2']})"
                en_expr = inputs.get("EN", "")
                if en_expr and en_expr != "RAIL":
                    return f"({en_expr} AND {expr})"
                return expr

            if ctype == "Move":
                en_expr = inputs.get("EN", "")
                src_v = inputs.get("IN", inputs.get("IN1", "?"))
                dst_v = outputs.get("OUT", next(iter(outputs.values()), "?"))
                step = f"MOVE({src_v} -> {dst_v})"
                if en_expr and en_expr != "RAIL":
                    return f"[{en_expr}] {step}"
                return step

            if btype == "EXECUTE":
                en_expr = inputs.get("EN", "")
                one_line = " ".join(st_snippet.splitlines()) if st_snippet else ""
                step = f"EXECUTE({one_line})"
                if en_expr and en_expr != "RAIL":
                    return f"[{en_expr}] {step}"
                return step

            head = f"{inst_name}:{btype}" if inst_name else btype
            in_str = ", ".join(f"{k}:={v}" for k, v in inputs.items() if not (k == "EN" and v == "RAIL"))
            out_str = ", ".join(f"{k}=>{v}" for k, v in outputs.items())
            if out_str:
                return f"{head}({in_str} | {out_str})"
            return f"{head}({in_str})"

        return f"<{ntype[:8]}>"

    for item in net.get("NetworkItems") or []:
        expr = eval_node(item, bool_ctx=True)
        if expr:
            rungs.append(expr)

    # Record fan-out parallel branches when a network has BranchVar definitions
    if branch_defs:
        for vid, vexpr in branch_defs.items():
            consumers = [r for r in rungs if f"B{vid}" in r and not r.startswith(f"B{vid} :=")]
            if len(consumers) > 1:
                parallel_branches.append(
                    {
                        "mode": "FanOut",
                        "input": vexpr,
                        "branches": consumers,
                        "var_id": vid,
                    }
                )

    return {
        "index": index,
        "id": net.get("Id"),
        "title": str(net.get("Title") or "").strip(),
        "comment": str(net.get("Comment") or "").strip(),
        "label": str(net.get("Label") or "").strip(),
        "out_commented": bool(net.get("OutCommented")),
        "branch_defs": branch_defs,
        "contacts": contacts,
        "coils": coils,
        "fb_calls": fb_calls,
        "operations": operations,
        "parallel_branches": parallel_branches,
        "rungs": rungs,
        "box_count": box_count,
        "fbd_tree": build_fbd_tree(net),
    }


def summarize(impl: dict[str, Any]) -> dict[str, Any]:
    """Aggregate all NWL networks of one implementation into a summary dict."""
    raw_nets = impl.get("NetworkList") or []
    mode = str(impl.get("DefaultViewMode") or "Ld")
    decoded_nets: list[dict[str, Any]] = []
    titles: list[str] = []
    boxes = 0
    contacts = 0
    nc_contacts = 0
    coils = 0
    branches = 0
    fb_calls = 0
    executes = 0

    for idx, net in enumerate(raw_nets, start=1):
        if not isinstance(net, dict):
            continue
        dn = decode_network(net, idx)
        decoded_nets.append(dn)
        if dn["title"]:
            titles.append(dn["title"])
        boxes += dn["box_count"]
        contacts += len(dn["contacts"])
        nc_contacts += sum(1 for c in dn["contacts"] if c["kind"] == "NC")
        coils += len(dn["coils"])
        branches += len(dn["parallel_branches"])
        fb_calls += len(dn["fb_calls"])
        executes += sum(1 for op in dn["operations"] if op["box_type"] == "EXECUTE")

    result: dict[str, Any] = {
        "mode": mode, "networks": len(decoded_nets), "boxes": boxes,
        "contacts": contacts, "nc_contacts": nc_contacts, "coils": coils,
        "branches": branches, "fb_calls": fb_calls, "executes": executes,
        "titles": titles, "network_details": decoded_nets,
    }
    if mode.upper() == "IL":
        result["il_ops"] = extract_il_semantics(decoded_nets)
    return result
