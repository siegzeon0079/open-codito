"""Structured FBD expression-tree extractor for CODESYS NWL networks.

Preserves nested logic gates (``&``, ``>=1``, ``=1``), per-pin negation/edge
flags, chained ``EN``/``ENO`` boxes, ``EXECUTE`` ST snippets, and
``BranchVar`` parallel fan-out buses in a JSON-serializable AST stored on
``network_details[i]["fbd_tree"]``.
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
from .wire import extract_text_document

_GATE_OPS = {"And": "&", "Or": ">=1", "Xor": "=1"}


def _flags(node: dict[str, Any] | None) -> int:
    if not isinstance(node, dict):
        return 0
    fl = node.get("Flags")
    if isinstance(fl, dict):
        return int(fl.get("Flags") or 0)
    return int(fl or 0)


def _edge_from_contact(flags: int) -> str:
    if flags & 0x08:
        return "P"
    if flags & 0x10:
        return "N"
    return ""


def _edge_from_input(flags: int) -> str:
    if flags & 0x10:
        return "P"
    if flags & 0x20:
        return "N"
    return ""


def _coil_op(flags: int) -> str:
    if (flags & 0x03) == 0x03 or (flags & 0x04):
        return "R"
    if flags & 0x02:
        return "S"
    return ""


def _operand_node(op: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(op, dict):
        return None
    name = str(op.get("Operand") or "").strip()
    if not name:
        return None
    fb = _flags(op)
    return {
        "kind": "operand",
        "name": name,
        "negated": bool(fb & 0x01),
        "edge": _edge_from_contact(fb),
    }


def _apply_input_flags(node: dict[str, Any] | None, fbits: int) -> tuple[dict[str, Any] | None, bool, str]:
    if not fbits:
        return node, False, ""
    neg = bool(fbits & 0x01)
    edge = _edge_from_input(fbits)
    if node is not None and node.get("kind") == "operand":
        if neg:
            node = {**node, "negated": not bool(node.get("negated"))}
            neg = False
        if edge and not node.get("edge"):
            node = {**node, "edge": edge}
            edge = ""
    return node, neg, edge


def _collect_branch_refs(node: Any, out: list[int], bound: set[int] | None = None) -> None:
    bound_ids = bound or set()
    if isinstance(node, dict):
        kind = node.get("kind")
        if kind == "branch_ref":
            vid = node.get("var_id")
            if isinstance(vid, int) and vid not in bound_ids and vid not in out:
                out.append(vid)
            return
        if kind == "branch":
            _collect_branch_refs(node.get("input"), out, bound_ids)
            vid = node.get("var_id")
            inner = bound_ids | ({vid} if isinstance(vid, int) else set())
            _collect_branch_refs(node.get("targets"), out, inner)
            return
        for k, v in node.items():
            if k in ("input", "inputs", "targets", "eno_targets", "node"):
                _collect_branch_refs(v, out, bound_ids)
    elif isinstance(node, list):
        for item in node:
            _collect_branch_refs(item, out, bound_ids)


def _inline_branch_ref(node: Any, defs: dict[int, dict[str, Any]], target_vid: int) -> Any:
    if isinstance(node, dict):
        if node.get("kind") == "branch_ref" and node.get("var_id") == target_vid:
            return defs.get(target_vid, node)
        if node.get("kind") == "branch" and node.get("var_id") == target_vid:
            return {**node, "input": _inline_branch_ref(node.get("input"), defs, target_vid)}
        return {k: _inline_branch_ref(v, defs, target_vid) for k, v in node.items()}
    if isinstance(node, list):
        return [_inline_branch_ref(item, defs, target_vid) for item in node]
    return node


def _extract_st_snippet(node: dict[str, Any]) -> str:
    if node.get("ProvidesSTSnippet") and isinstance(node.get("STSnippet"), dict):
        st_holder = node["STSnippet"]
        if isinstance(st_holder.get("STSnippet"), dict):
            st_holder = st_holder["STSnippet"]
        return extract_text_document(st_holder).strip()
    return ""


def _build_node(node: Any, branch_defs: dict[int, dict[str, Any]]) -> dict[str, Any] | None:
    if node is None:
        return None
    if not isinstance(node, dict):
        return {"kind": "operand", "name": str(node), "negated": False, "edge": ""}
    ntype = str(node.get("_type") or "")

    if ntype == NWL_TYPE_RAIL_PASS:
        inp = _build_node(node.get("Input"), branch_defs)
        if inp is not None and (_flags(node) & 0x01):
            return {**inp, "negated": not bool(inp.get("negated"))}
        return inp

    if ntype == NWL_TYPE_OPERAND_REF:
        return _operand_node(node.get("Operand"))

    if ntype == NWL_TYPE_OPERAND:
        return _operand_node(node)

    if ntype == NWL_TYPE_BRANCH_VAR:
        vid = int(node.get("VarId") or 0)
        inp = node.get("Input")
        if inp is not None:
            built = _build_node(inp, branch_defs)
            if built is not None:
                branch_defs[vid] = built
            return {"kind": "branch_def", "var_id": vid}
        return {"kind": "branch_ref", "var_id": vid}

    if ntype == NWL_TYPE_PARALLEL_BRANCH:
        inp = _build_node(node.get("Input"), branch_defs)
        trees = [t for t in (_build_node(x, branch_defs) for x in (node.get("Trees") or [])) if t is not None]
        if not trees:
            return inp
        gate = trees[0] if len(trees) == 1 else {"kind": "gate", "op": ">=1", "inputs": trees, "negated": False}
        if inp is not None:
            return {"kind": "gate", "op": "&", "inputs": [inp, gate], "negated": False}
        return gate

    if ntype == NWL_TYPE_EXEC_ST:
        return {
            "kind": "box",
            "name": "EXECUTE",
            "instance": "",
            "call_type": "Execute",
            "en": False,
            "eno": False,
            "inputs": [],
            "outputs": [],
            "eno_targets": [],
            "st_snippet": extract_text_document(node.get("STSnippet")).strip(),
        }

    if ntype == NWL_TYPE_ASSIGN:
        rval = _build_node(node.get("RValue"), branch_defs)
        af = _flags(node)
        out_items = (node.get("OutputItems") or {}).get("OutputItems") or []
        assigns: list[dict[str, Any]] = []
        for o in out_items:
            if not isinstance(o, dict):
                continue
            oname = str(o.get("Operand") or "").strip()
            if not oname:
                continue
            cf = af | _flags(o)
            op = "JMP" if (o.get("Boolean") is False and (cf & 0x04)) else _coil_op(cf)
            assigns.append({
                "kind": "assign",
                "target": oname,
                "op": op,
                "negated": bool(cf & 0x01) and op != "R",
                "edge": _edge_from_contact(cf),
                "input": rval,
            })
        if not assigns:
            return None
        if len(assigns) == 1:
            return assigns[0]
        return {
            "kind": "branch",
            "var_id": -1,
            "input": rval,
            "targets": [{**a, "input": {"kind": "branch_ref", "var_id": -1}} for a in assigns],
        }

    if ntype == NWL_TYPE_BOX:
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

        if ctype in _GATE_OPS and not inst_name:
            parts: list[dict[str, Any]] = []
            for idx, item in enumerate(in_items):
                built = _build_node(item, branch_defs)
                if built is None:
                    continue
                fb_d = in_flags_list[idx] if idx < len(in_flags_list) else None
                fbits = int(fb_d.get("Flags") or 0) if isinstance(fb_d, dict) else 0
                built, neg, edge = _apply_input_flags(built, fbits)
                if built is None:
                    continue
                if neg or edge:
                    built = {
                        **built,
                        "negated": neg or bool(built.get("negated")),
                        "edge": edge or str(built.get("edge") or ""),
                    }
                parts.append(built)
            if not parts:
                return None
            if len(parts) == 1:
                return parts[0]
            return {"kind": "gate", "op": _GATE_OPS[ctype], "inputs": parts, "negated": False}

        inputs: list[dict[str, Any]] = []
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
            built = _build_node(item, branch_defs)
            fb_d = in_flags_list[idx] if idx < len(in_flags_list) else None
            fbits = int(fb_d.get("Flags") or 0) if isinstance(fb_d, dict) else 0
            built, neg, edge = _apply_input_flags(built, fbits)
            inputs.append({"pin": pname, "node": built, "negated": neg, "edge": edge})

        outputs: list[dict[str, Any]] = []
        out_flags_list = node.get("OutputFlags") or []
        for idx in range(max(len(out_names), len(out_items))):
            oitem = out_items[idx] if idx < len(out_items) else None
            has_name = idx < len(out_names) and bool(out_names[idx])
            pname = str(out_names[idx]) if has_name else ("ENO" if eno and idx == 0 else "OUT")
            oname = str(oitem.get("Operand") or "").strip() if isinstance(oitem, dict) else ""
            if not oname and not has_name:
                continue
            of_d = out_flags_list[idx] if idx < len(out_flags_list) else None
            ofbits = int(of_d.get("Flags") or 0) if isinstance(of_d, dict) else 0
            outputs.append({"pin": pname, "target": oname, "negated": bool((_flags(oitem) | ofbits) & 0x01)})

        return {
            "kind": "box",
            "name": btype,
            "instance": inst_name,
            "call_type": ctype,
            "en": en,
            "eno": eno,
            "inputs": inputs,
            "outputs": outputs,
            "eno_targets": [],
            "st_snippet": _extract_st_snippet(node),
        }

    return None


def build_fbd_tree(net: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract the structured FBD expression tree for one raw NWL network."""
    branch_defs: dict[int, dict[str, Any]] = {}
    roots: list[dict[str, Any]] = []
    for item in net.get("NetworkItems") or []:
        built = _build_node(item, branch_defs)
        if built is not None and built.get("kind") != "branch_def":
            roots.append(built)

    if not branch_defs:
        return roots

    # Iteratively group roots sharing a BranchVar (innermost first) into nested branch trees.
    cur = roots
    for _ in range(len(branch_defs) + 1):
        ref_map: dict[int, list[int]] = {}
        for ri, root in enumerate(cur):
            refs: list[int] = []
            _collect_branch_refs(root, refs)
            for vid in refs:
                if vid in branch_defs:
                    ref_map.setdefault(vid, []).append(ri)
        shared = {vid for vid, users in ref_map.items() if len(users) > 1}
        if not shared:
            break
        consumed: set[int] = set()
        nxt: list[dict[str, Any]] = []
        for ri, root in enumerate(cur):
            if ri in consumed:
                continue
            refs = []
            _collect_branch_refs(root, refs)
            pick = next((v for v in reversed(refs) if v in shared), None)
            if pick is not None:
                users = [u for u in ref_map[pick] if u not in consumed]
                if len(users) > 1:
                    consumed.update(users)
                    nxt.append({
                        "kind": "branch",
                        "var_id": pick,
                        "input": branch_defs[pick],
                        "targets": [cur[u] for u in users],
                    })
                    continue
            nxt.append(root)
        if len(nxt) == len(cur):
            break
        cur = nxt

    final_roots: list[dict[str, Any]] = []
    for root in cur:
        inlined = root
        for _ in range(len(branch_defs) + 1):
            refs = []
            _collect_branch_refs(inlined, refs)
            pending = [v for v in refs if v in branch_defs]
            if not pending:
                break
            for vid in pending:
                inlined = _inline_branch_ref(inlined, branch_defs, vid)
        final_roots.append(inlined)
    return final_roots
