"""PLCopen XML (TC6 v2.0/v2.01) SFC graph decoder with structured branch-tree reconstruction."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from .helpers import find_children, find_first, local_name, xhtml_text


def _pos_x(el: ET.Element) -> float:
    pos = find_first(el, "position")
    if pos is not None:
        try:
            return float(pos.attrib.get("x", "0"))
        except ValueError:
            return 0.0
    return 0.0


def _in_refs(el: ET.Element) -> list[str]:
    refs: list[str] = []
    for cpi in find_children(el, "connectionPointIn"):
        for conn in find_children(cpi, "connection"):
            ref = conn.attrib.get("refLocalId", "")
            if ref:
                refs.append(ref)
    return refs


def _transition_condition(child: ET.Element, in_vars: dict[str, str]) -> str:
    cond_el = find_first(child, "condition")
    if cond_el is None:
        return ""
    ccpi = find_first(cond_el, "connectionPointIn")
    if ccpi is not None:
        cconn = find_first(ccpi, "connection")
        if cconn is not None:
            return in_vars.get(cconn.attrib.get("refLocalId", ""), "")
    ref = find_first(cond_el, "reference")
    if ref is not None:
        return ref.attrib.get("name", "").strip()
    inline = find_first(cond_el, "inline")
    if inline is not None:
        st_el = find_first(inline, "ST")
        if st_el is not None:
            return xhtml_text(st_el).strip()
    return ""


def _build_tree(
    nodes: dict[str, dict[str, Any]],
    children: dict[str, list[str]],
    step_list: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not step_list:
        return []
    root_id = next((s["localId"] for s in step_list if s.get("initial")), step_list[0]["localId"])
    visited: set[str] = set()

    def walk(nid: str | None) -> tuple[list[dict[str, Any]], str | None]:
        seq: list[dict[str, Any]] = []
        while nid and nid in nodes:
            node = nodes[nid]
            kind = node["kind"]
            if kind in {"sel_conv", "sim_conv"}:
                return seq, nid
            if nid in visited:
                break
            visited.add(nid)

            if kind in {"step", "transition"}:
                seq.append(node["tree_node"])
                outs = children.get(nid, [])
                if not outs:
                    break
                if len(outs) == 1:
                    nid = outs[0]
                    continue
                arms: list[list[dict[str, Any]]] = []
                conv_id: str | None = None
                for arm_start in outs:
                    arm_seq, hit_conv = walk(arm_start)
                    if arm_seq:
                        arms.append(arm_seq)
                    if hit_conv and conv_id is None:
                        conv_id = hit_conv
                if arms:
                    seq.append({"kind": "branch", "parallel": False, "arms": arms})
                if conv_id and conv_id not in visited:
                    visited.add(conv_id)
                    c_outs = children.get(conv_id, [])
                    nid = c_outs[0] if c_outs else None
                else:
                    break
            elif kind == "jump":
                seq.append(node["tree_node"])
                return seq, None
            elif kind in {"sel_div", "sim_div"}:
                is_par = kind == "sim_div"
                arms = []
                conv_id = None
                for arm_start in children.get(nid, []):
                    arm_seq, hit_conv = walk(arm_start)
                    if arm_seq:
                        arms.append(arm_seq)
                    if hit_conv and conv_id is None:
                        conv_id = hit_conv
                if arms:
                    seq.append({"kind": "branch", "parallel": is_par, "arms": arms})
                if conv_id and conv_id not in visited:
                    visited.add(conv_id)
                    c_outs = children.get(conv_id, [])
                    nid = c_outs[0] if c_outs else None
                else:
                    break
            else:
                break
        return seq, None

    tree, _ = walk(root_id)
    return tree


def decode_sfc(sfc_el: ET.Element) -> dict[str, Any]:
    """Decode a PLCopen XML SFC body into flat lists and a structured branch tree."""
    in_vars: dict[str, str] = {}
    steps: dict[str, dict[str, Any]] = {}
    transitions: list[dict[str, Any]] = []
    jumps: list[dict[str, Any]] = []
    divergences: list[str] = []
    convergences: list[str] = []
    actions_by_step: dict[str, list[dict[str, str]]] = {}
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[tuple[str, str]] = []

    for doc_idx, child in enumerate(sfc_el):
        tag = local_name(child.tag)
        lid = child.attrib.get("localId", "")
        if tag == "inVariable":
            expr_el = find_first(child, "expression")
            in_vars[lid] = (expr_el.text or "").strip() if expr_el is not None else ""
        elif tag == "step":
            rec = {
                "localId": lid,
                "name": child.attrib.get("name", ""),
                "initial": child.attrib.get("initialStep", "false").lower() == "true",
                "actions": [],
            }
            step_idx = len(steps)
            steps[lid] = rec
            nodes[lid] = {
                "kind": "step",
                "x": _pos_x(child),
                "order": doc_idx,
                "tree_node": {"kind": "step", "step_index": step_idx, **rec},
            }
            for src in _in_refs(child):
                edges.append((src, lid))
        elif tag == "actionBlock":
            in_refs = _in_refs(child)
            src = in_refs[0] if in_refs else ""
            for act in find_children(child, "action"):
                ref = find_first(act, "reference")
                actions_by_step.setdefault(src, []).append(
                    {
                        "qualifier": act.attrib.get("qualifier", ""),
                        "duration": act.attrib.get("duration", ""),
                        "target": ref.attrib.get("name", "") if ref is not None else "",
                    }
                )
        elif tag in {"selectionDivergence", "simultaneousDivergence"}:
            divergences.append(lid)
            nodes[lid] = {
                "kind": "sim_div" if tag == "simultaneousDivergence" else "sel_div",
                "x": _pos_x(child),
                "order": doc_idx,
            }
            for src in _in_refs(child):
                edges.append((src, lid))
        elif tag in {"selectionConvergence", "simultaneousConvergence"}:
            convergences.append(lid)
            nodes[lid] = {
                "kind": "sim_conv" if tag == "simultaneousConvergence" else "sel_conv",
                "x": _pos_x(child),
                "order": doc_idx,
            }
            for src in _in_refs(child):
                edges.append((src, lid))
        elif tag == "jumpStep":
            in_refs = _in_refs(child)
            src = in_refs[0] if in_refs else ""
            j_idx = len(jumps)
            rec = {"localId": lid, "from": src, "target": child.attrib.get("targetName", "")}
            jumps.append(rec)
            nodes[lid] = {
                "kind": "jump",
                "x": _pos_x(child),
                "order": doc_idx,
                "tree_node": {"kind": "jump", "jump_index": j_idx, **rec},
            }
            for s in in_refs:
                edges.append((s, lid))

    for step_id, acts in actions_by_step.items():
        if step_id in steps:
            steps[step_id]["actions"] = acts
            nodes[step_id]["tree_node"]["actions"] = acts

    for doc_idx, child in enumerate(sfc_el):
        if local_name(child.tag) != "transition":
            continue
        lid = child.attrib.get("localId", "")
        in_refs = _in_refs(child)
        src = in_refs[0] if in_refs else ""
        cond_expr = _transition_condition(child, in_vars)
        t_idx = len(transitions)
        rec = {"localId": lid, "from": src, "condition": cond_expr}
        transitions.append(rec)
        nodes[lid] = {
            "kind": "transition",
            "x": _pos_x(child),
            "order": doc_idx,
            "tree_node": {"kind": "transition", "trans_index": t_idx, **rec},
        }
        for s in in_refs:
            edges.append((s, lid))

    children: dict[str, list[str]] = {}
    for src, dst in edges:
        if src in nodes and dst in nodes and dst not in children.get(src, []):
            children.setdefault(src, []).append(dst)
    def _sort_key(nid: str, seen: set[str] | None = None) -> tuple[float, int]:
        node = nodes[nid]
        own = (float(node["x"]), int(node.get("order", 0)))
        if node["kind"] not in {"sel_div", "sim_div"}:
            return own
        seen_ids = set() if seen is None else seen
        if nid in seen_ids:
            return own
        seen_ids.add(nid)
        sub = children.get(nid, [])
        return min((_sort_key(c, seen_ids) for c in sub), default=own)

    for outs in children.values():
        outs.sort(key=_sort_key)

    step_list = list(steps.values())
    tree = _build_tree(nodes, children, step_list)
    return {
        "steps": step_list,
        "transitions": transitions,
        "jumps": jumps,
        "divergences": len(divergences),
        "convergences": len(convergences),
        "tree": tree,
    }
