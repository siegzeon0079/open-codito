"""Generalized IEC 61131-3 LD fan-out branch layout and SVG rendering.

Handles shared trunks (contacts and/or boxes) splitting into parallel arms of
contacts, boxes, OR sub-branches, coils/jumps, and nested fan-outs with exact
vertical clearance so boxes and tags never overlap.
"""

from __future__ import annotations

import itertools
from typing import Any

from ..ir.graphs import IdSequencer
from . import svg_nwl_helpers as h
from .svg_common import clip

ItemTuple = tuple[str, str, dict[str, Any]]
ChainStep = tuple[str, Any]
ARM_GAP = 14.0
OR_GAP = 12.0
_OR_OPS = ("|", "OR", ">=1")


def _tag_hw(operand: Any) -> float:
    return max(34.0, len(clip(str(operand or ""), h.TAG_CLIP)) * 3.5 + 8.0)


def _collect_and_operands(node: Any, skip_vid: int | None) -> list[str] | None:
    if node is None:
        return []
    if not isinstance(node, dict):
        return None
    kind = node.get("kind")
    if kind == "branch_ref":
        return [] if skip_vid is not None and node.get("var_id") == skip_vid else None
    if kind == "operand":
        name = str(node.get("name") or "").strip()
        return [name] if name else None
    if kind == "gate" and node.get("op") == "&" and not node.get("negated"):
        out: list[str] = []
        for child in node.get("inputs") or []:
            sub = _collect_and_operands(child, skip_vid)
            if sub is None:
                return None
            out.extend(sub)
        return out
    return None


def _pop_operand(pool: list[ItemTuple], name: str, negated: bool | None = None) -> ItemTuple | None:
    if negated is not None:
        for idx, item in enumerate(pool):
            if str(item[2].get("operand") or "").strip() == name and h._is_negated(item[2]) == negated:
                return pool.pop(idx)
    for idx, item in enumerate(pool):
        if str(item[2].get("operand") or "").strip() == name:
            return pool.pop(idx)
    return None


def _pop_box(pool: list[ItemTuple], node: dict[str, Any]) -> ItemTuple | None:
    want_type, want_inst = str(node.get("name") or "").strip().upper(), str(node.get("instance") or "").strip()
    want_outs = {
        str(o.get("pin") or "").upper(): str(o.get("target") or "").strip()
        for o in (node.get("outputs") or []) if str(o.get("target") or "").strip()
    }
    want_ins = {
        str(i.get("pin") or "").upper(): str((i.get("node") or {}).get("name") or "").strip()
        for i in (node.get("inputs") or [])
        if isinstance(i.get("node"), dict) and i["node"].get("kind") == "operand"
    }
    best_idx, best_score = None, -1
    for idx, (_, _, rec) in enumerate(pool):
        if str(rec.get("box_type") or "").strip().upper() != want_type:
            continue
        if str(rec.get("instance") or "").strip() != want_inst:
            continue
        rec_outs = {str(k).upper(): str(v or "").strip() for k, v in (rec.get("outputs") or {}).items()}
        rec_ins = {str(k).upper(): str(v or "").strip() for k, v in (rec.get("inputs") or {}).items()}
        score = sum(4 for p, t in want_outs.items() if rec_outs.get(p) == t)
        score += sum(2 for p, op in want_ins.items() if rec_ins.get(p) == op)
        if score > best_score:
            best_score, best_idx = score, idx
    return pool.pop(best_idx) if best_idx is not None else None


def _flatten_or_inputs(node: dict[str, Any]) -> list[Any]:
    out: list[Any] = []
    for child in node.get("inputs") or []:
        if (
            isinstance(child, dict)
            and child.get("kind") == "gate"
            and child.get("op") in _OR_OPS
            and not child.get("negated")
        ):
            out.extend(_flatten_or_inputs(child))
        else:
            out.append(child)
    return out


def _box_power_input(node: dict[str, Any], rem_c: list[ItemTuple]) -> Any:
    inputs = list(node.get("inputs") or [])
    if node.get("en"):
        return next((i.get("node") for i in inputs if str(i.get("pin") or "").upper() == "EN"), None)
    cand = inputs[0].get("node") if inputs else None
    if not isinstance(cand, dict):
        return None
    if cand.get("kind") in ("box", "gate", "branch_ref"):
        return cand
    if cand.get("kind") == "operand":
        cname = str(cand.get("name") or "").strip()
        if any(str(c[2].get("operand") or "").strip() == cname for c in rem_c):
            return cand
    return None


def _extract_chain(
    node: Any,
    rem_c: list[ItemTuple],
    rem_b: list[ItemTuple],
    rem_o: list[ItemTuple],
    skip_vids: set[int],
    skip_node: dict[str, Any] | None = None,
) -> list[ChainStep] | None:
    if node is None or (skip_node is not None and node == skip_node):
        return []
    if not isinstance(node, dict):
        return None
    kind = node.get("kind")
    if kind == "branch_ref":
        return [] if node.get("var_id") in skip_vids else None
    if kind == "operand":
        name = str(node.get("name") or "").strip()
        found = _pop_operand(rem_c, name, bool(node.get("negated"))) if name else None
        return [("contact", found)] if found is not None else None
    if kind == "gate" and not node.get("negated"):
        op = node.get("op")
        if op == "&":
            chain: list[ChainStep] = []
            for child in node.get("inputs") or []:
                sub = _extract_chain(child, rem_c, rem_b, rem_o, skip_vids, skip_node)
                if sub is None:
                    return None
                chain.extend(sub)
            return chain
        if op in _OR_OPS:
            or_inputs = _flatten_or_inputs(node)
            or_chains = [_extract_chain(ch, rem_c, rem_b, rem_o, skip_vids, skip_node) for ch in or_inputs]
            if any(not sub for sub in or_chains):
                return None
            return [("or", or_chains)] if len(or_chains) >= 2 else (or_chains[0] if or_chains else [])
        return None
    if kind == "box":
        prefix = _extract_chain(_box_power_input(node, rem_c), rem_c, rem_b, rem_o, skip_vids, skip_node)
        box_item = _pop_box(rem_b, node) if prefix is not None else None
        return [*prefix, ("box", box_item)] if prefix is not None and box_item is not None else None
    if kind == "assign":
        prefix = _extract_chain(node.get("input"), rem_c, rem_b, rem_o, skip_vids, skip_node)
        coil_name = str(node.get("target") or "").strip()
        coil_item = _pop_operand(rem_o, coil_name) if prefix is not None and coil_name else None
        return [*prefix, ("coil", coil_item)] if prefix is not None and coil_item is not None else None
    return None


def _find_branch_refs(node: Any) -> set[int]:
    if not isinstance(node, dict):
        return set()
    if node.get("kind") == "branch_ref" and isinstance(node.get("var_id"), int):
        return {node["var_id"]}
    found: set[int] = set()
    for key in ("inputs", "targets"):
        for ch in node.get(key) or []:
            found |= _find_branch_refs(ch.get("node") if isinstance(ch, dict) and "node" in ch else ch)
    for key in ("input", "node"):
        if key in node:
            found |= _find_branch_refs(node[key])
    return found


def _leading_and_child(node: Any) -> dict[str, Any] | None:
    if not isinstance(node, dict):
        return None
    if node.get("kind") == "box":
        inputs = node.get("inputs") or []
        en_node = next((i.get("node") for i in inputs if str(i.get("pin") or "").upper() == "EN"), None)
        return _leading_and_child(en_node)
    if node.get("kind") == "gate" and node.get("op") == "&" and (node.get("inputs") or []):
        return node["inputs"][0] if isinstance(node["inputs"][0], dict) else None
    return None


def _extract_branch_node(
    branch: dict[str, Any], rem_c: list[ItemTuple], rem_b: list[ItemTuple], rem_o: list[ItemTuple], outer_vids: set[int]
) -> dict[str, Any] | None:
    vid, targets = branch.get("var_id"), branch.get("targets") or []
    if not isinstance(vid, int) or len(targets) < 2:
        return None
    trunk = _extract_chain(branch.get("input"), rem_c, rem_b, rem_o, outer_vids)
    if trunk is None:
        return None
    child_vids, arms = outer_vids | {vid}, []
    for tgt in targets:
        if isinstance(tgt, dict) and tgt.get("kind") == "branch":
            sub = _extract_branch_node(tgt, rem_c, rem_b, rem_o, child_vids)
            if sub is None:
                return None
            arms.append(sub)
        else:
            chain = _extract_chain(tgt, rem_c, rem_b, rem_o, child_vids)
            if not chain:
                return None
            arms.append({"kind": "chain", "steps": chain})
    return {"kind": "fanout", "trunk": trunk, "arms": arms}


def _extract_flat_assign_fanout(tree: list[Any], net_ids: dict[str, list[ItemTuple]]) -> dict[str, Any] | None:
    raw_arms: list[tuple[list[str], str]] = []
    for tgt in tree:
        ops, coil = _collect_and_operands(tgt.get("input"), None), str(tgt.get("target") or "").strip()
        if ops is None or not coil:
            return None
        raw_arms.append((ops, coil))
    prefix = list(raw_arms[0][0])
    for ops, _ in raw_arms[1:]:
        cut = next((k for k in range(min(len(prefix), len(ops))) if prefix[k] != ops[k]), min(len(prefix), len(ops)))
        prefix = prefix[:cut]
    arm_specs = [(ops[len(prefix) :], coil) for ops, coil in raw_arms]
    if not any(a for a, _ in arm_specs):
        return None
    rem_c, rem_o = list(net_ids["contacts"]), list(net_ids["coils"])
    trunk_steps = [("contact", _pop_operand(rem_c, n)) for n in prefix]
    if any(it is None for _, it in trunk_steps):
        return None
    arms_out: list[dict[str, Any]] = []
    for arm_names, coil_name in arm_specs:
        steps: list[ChainStep] = [("contact", _pop_operand(rem_c, n)) for n in arm_names]
        steps.append(("coil", _pop_operand(rem_o, coil_name)))
        if any(it is None for _, it in steps):
            return None
        arms_out.append({"kind": "chain", "steps": steps})
    return {"kind": "fanout", "trunk": trunk_steps, "arms": arms_out} if not rem_c and not rem_o else None


def extract_fanout_plan(net: dict[str, Any], net_ids: dict[str, list[ItemTuple]]) -> dict[str, Any] | None:
    """Extract a verified 1-to-1 LD fan-out plan (contacts, boxes, ORs, coils)."""
    tree = list(net.get("fbd_tree") or [])
    if not tree:
        return None
    rail_vids = {
        int(k) for k, v in (net.get("branch_defs") or {}).items()
        if isinstance(k, int) and str(v or "").strip().upper() == "RAIL"
    }

    if len(tree) == 1 and isinstance(tree[0], dict) and tree[0].get("kind") == "branch":
        rem_c, rem_b, rem_o = list(net_ids["contacts"]), list(net_ids["boxes"]), list(net_ids["coils"])
        plan = _extract_branch_node(tree[0], rem_c, rem_b, rem_o, rail_vids)
        if plan is not None and not rem_c and not rem_b and not rem_o:
            if not net_ids["boxes"] and not any(
                a["kind"] == "fanout" or any(st[0] != "coil" for st in a["steps"]) for a in plan["arms"]
            ):
                return None
            return plan

    if len(tree) >= 2 and isinstance(tree[0], dict) and tree[0].get("kind") == "branch":
        outer_refs, trunk_ast = _find_branch_refs(tree[0].get("input")) - rail_vids, _leading_and_child(tree[1])
        if len(outer_refs) == 1 and trunk_ast is not None:
            rem_c, rem_b, rem_o = list(net_ids["contacts"]), list(net_ids["boxes"]), list(net_ids["coils"])
            outer_trunk = _extract_chain(trunk_ast, rem_c, rem_b, rem_o, rail_vids)
            arm0 = _extract_branch_node(tree[0], rem_c, rem_b, rem_o, rail_vids | outer_refs) if outer_trunk else None
            if outer_trunk and arm0 is not None:
                arms: list[dict[str, Any]] = [arm0]
                for sibling in tree[1:]:
                    chain = _extract_chain(sibling, rem_c, rem_b, rem_o, rail_vids, skip_node=trunk_ast)
                    if not chain:
                        arms = []
                        break
                    arms.append({"kind": "chain", "steps": chain})
                if arms and not rem_c and not rem_b and not rem_o:
                    return {"kind": "fanout", "trunk": outer_trunk, "arms": arms}

    if len(tree) >= 2 and all(isinstance(t, dict) and t.get("kind") == "assign" for t in tree):
        if not net_ids["boxes"]:
            return _extract_flat_assign_fanout(tree, net_ids)
        rem_c, rem_b, rem_o = list(net_ids["contacts"]), list(net_ids["boxes"]), list(net_ids["coils"])
        arms_out = [{"kind": "chain", "steps": _extract_chain(t, rem_c, rem_b, rem_o, rail_vids)} for t in tree]
        if all(a["steps"] for a in arms_out) and not rem_c and not rem_b and not rem_o:
            return {"kind": "fanout", "trunk": [], "arms": arms_out}

    if len(tree) == 1 and net_ids["boxes"] and isinstance(tree[0], dict) and tree[0].get("kind") in ("assign", "box"):
        rem_c, rem_b, rem_o = list(net_ids["contacts"]), list(net_ids["boxes"]), list(net_ids["coils"])
        steps = _extract_chain(tree[0], rem_c, rem_b, rem_o, rail_vids)
        if steps and any(st[0] == "or" for st in steps) and not rem_c and not rem_b and not rem_o:
            return {"kind": "chain", "steps": steps}
    return None


def _chain_extents(steps: list[ChainStep]) -> tuple[float, float]:
    above, below = 34.0, 18.0
    for idx, (kind, payload) in enumerate(steps):
        if kind == "box":
            ba, bb = h._box_extents(payload[2])
            above, below = max(above, ba), max(below, bb)
        elif kind == "or":
            _, oa, ob = _stack_offsets([{"kind": "chain", "steps": ch} for ch in payload], OR_GAP)
            above, below = max(above, oa), max(below, ob)
        elif kind == "coil" and idx < len(steps) - 1:
            below = max(below, 52.0)
    return above, below


def _node_extents(node: dict[str, Any]) -> tuple[float, float]:
    if node["kind"] == "chain":
        return _chain_extents(node["steps"])
    ta, tb = _chain_extents(node["trunk"]) if node["trunk"] else (34.0, 18.0)
    _, aa, ab = _stack_offsets(node["arms"], ARM_GAP)
    return max(ta, aa), max(tb, ab)


def _stack_offsets(nodes: list[dict[str, Any]], gap: float) -> tuple[list[float], float, float]:
    extents = [_node_extents(n) for n in nodes]
    offsets = [0.0]
    for prev_ext, cur_ext in itertools.pairwise(extents):
        pitch = h.FANOUT_ROW_H if prev_ext[1] <= 20.0 and cur_ext[0] <= 36.0 else prev_ext[1] + gap + cur_ext[0]
        offsets.append(offsets[-1] + max(h.FANOUT_ROW_H, pitch))
    return offsets, extents[0][0], offsets[-1] + extents[-1][1]


def fanout_vertical_bounds(plan: dict[str, Any]) -> tuple[float, float]:
    """Return ``(above_ry, below_ry)`` vertical space required for ``plan``."""
    return _node_extents(plan)


def _render_chain_steps(
    steps: list[ChainStep], start_x: float, start_nid: str, ry: float, wires: IdSequencer
) -> tuple[list[str], float, str, float, ItemTuple | None]:
    out: list[str] = []
    px, pnid, label_r, clear_r, terminal_coil = start_x, start_nid, start_x + 8.0, start_x + 12.0, None
    for idx, (kind, payload) in enumerate(steps):
        if kind == "coil":
            if idx == len(steps) - 1:
                terminal_coil = payload
                break
            nid, tg, rec = payload
            hw, tap_x = _tag_hw(rec.get("operand")), max(px + 20.0, label_r + 6.0)
            cx, cy = tap_x + max(26.0, hw), ry + 34.0
            out.append(h._segment(px, ry, tap_x, ry, wires.next_wire_id(pnid, f"{nid}-tap")))
            out.append(h._segment(tap_x, ry, tap_x, cy, wires.next_wire_id(f"{nid}-tap", f"{nid}-drop")))
            out.append(h._segment(tap_x, cy, cx - 14, cy, wires.next_wire_id(f"{nid}-drop", nid)))
            out.extend(h._coil(cx, cy, rec, nid, tg))
            px, label_r, clear_r = tap_x, max(label_r, cx + hw), max(clear_r, cx + hw + 8.0)
            continue
        if kind == "contact":
            nid, tg, rec = payload
            hw = _tag_hw(rec.get("operand"))
            cx = max(px + 56.0, label_r + hw)
            out.append(h._segment(px, ry, cx - 12, ry, wires.next_wire_id(pnid, nid)))
            out.extend(h._contact(cx, ry, rec, nid, tg))
            px, pnid, label_r, clear_r = cx + 12, nid, cx + hw, max(clear_r, cx + hw + 6.0)
        elif kind == "box":
            nid, tg, rec = payload
            inputs, outputs = h._box_pins(rec)
            box_w = h._box_width(rec, inputs, outputs)
            in_w = h._operand_width(inputs[1:] if (pnid != "rail" and inputs) else inputs)
            bx = max(px + 56.0, clear_r + in_w)
            out.append(h._segment(px, ry, bx, ry, wires.next_wire_id(pnid, nid)))
            out.extend(h._box(bx, ry, box_w, rec, nid, tg, in0_wired=True, out0_wired=True, prev_nid=pnid))
            px, pnid, clear_r = bx + box_w, nid, bx + box_w + h._operand_width(outputs)
            label_r = max(label_r, clear_r)
        elif kind == "or":
            offsets, _, _ = _stack_offsets([{"kind": "chain", "steps": ch} for ch in payload], OR_GAP)
            split_x = px if pnid == "rail" else max(px + 18.0, clear_r + 10.0)
            if pnid != "rail":
                out.append(h._segment(px, ry, split_x, ry, wires.next_wire_id(pnid, "or-split")))
                out.append(h._segment(split_x, ry, split_x, ry + offsets[-1], wires.next_wire_id("or-split", "or-end")))
            branch_ends: list[tuple[float, float, str, float]] = []
            for dy, ch in zip(offsets, payload, strict=True):
                sub_out, sx, snid, sclear, _ = _render_chain_steps(ch, split_x, "or-split", ry + dy, wires)
                out.extend(sub_out)
                branch_ends.append((ry + dy, sx, snid, sclear))
            merge_x = max(max(b[1] + 24.0 for b in branch_ends), max(b[3] + 12.0 for b in branch_ends))
            for by, sx, snid, _ in branch_ends:
                out.append(h._segment(sx, by, merge_x, by, wires.next_wire_id(snid, "or-merge")))
            out.append(h._segment(merge_x, ry, merge_x, ry + offsets[-1], wires.next_wire_id("or-merge", "or-mend")))
            px, pnid, label_r, clear_r = merge_x, "or-merge", merge_x + 6.0, merge_x + 12.0
    return out, px, pnid, clear_r, terminal_coil


def _render_fanout_node(
    node: dict[str, Any], start_x: float, start_nid: str, ry: float,
    wires: IdSequencer, leaves: list[tuple[float, float, str, float, ItemTuple | None]],
) -> list[str]:
    if node["kind"] == "chain":
        elems, ax, anid, aclear, coil = _render_chain_steps(node["steps"], start_x, start_nid, ry, wires)
        leaves.append((ry, ax, anid, aclear, coil))
        return elems
    out: list[str] = []
    px, pnid, clear_r = start_x, start_nid, start_x + 12.0
    if node["trunk"]:
        t_elems, px, pnid, clear_r, _ = _render_chain_steps(node["trunk"], start_x, start_nid, ry, wires)
        out.extend(t_elems)
    offsets, _, _ = _stack_offsets(node["arms"], ARM_GAP)
    split_x = start_x if not node["trunk"] else max(px + 24.0, clear_r + 16.0)
    if node["trunk"] or start_x > h.RAIL_L:
        if node["trunk"]:
            out.append(h._segment(px, ry, split_x, ry, wires.next_wire_id(pnid, "branch-split")))
        out.append(h._segment(split_x, ry, split_x, ry + offsets[-1], wires.next_wire_id("branch-split", "br-end")))
    for dy, arm in zip(offsets, node["arms"], strict=True):
        out.extend(_render_fanout_node(arm, split_x, "branch-split", ry + dy, wires, leaves))
    return out


def render_fanout_body(
    plan: dict[str, Any], ry: float, wires: IdSequencer, min_width: float = h.MIN_LAD_WIDTH
) -> tuple[list[str], float, float]:
    """Render a generalized LD fan-out tree and return ``(elements, width, rail_r)``."""
    leaves: list[tuple[float, float, str, float, ItemTuple | None]] = []
    out = _render_fanout_node(plan, h.RAIL_L, "rail", ry, wires, leaves)
    max_arm_clear = max((leaf[3] for leaf in leaves), default=h.RAIL_L + 64.0)
    max_arm_x = max((leaf[1] for leaf in leaves), default=h.RAIL_L + 64.0)
    coils = [leaf[4] for leaf in leaves if leaf[4] is not None]
    if not coils:
        rail_r = max(min_width - 32.0, max_arm_clear + 24.0, max_arm_x + 48.0)
        for row_y, ax, anid, _, _ in leaves:
            out.append(h._segment(ax, row_y, rail_r, row_y, wires.next_wire_id(anid, "end")))
        return out, rail_r + 32.0, rail_r

    non_jmp = [c for c in coils if str(c[2].get("kind") or "").upper() != "JMP"]
    max_coil_hw = max((_tag_hw(c[2].get("operand")) for c in non_jmp), default=34.0)
    jmps = [c for c in coils if str(c[2].get("kind") or "").upper() == "JMP"]
    max_jump_w = max((len(clip(str(c[2].get("operand") or ""), h.TAG_CLIP)) * 6.6 + 24.0 for c in jmps), default=0.0)
    coil_x = max(max_arm_clear + max_coil_hw + 12.0, min_width - 32.0 - max(44.0, max_coil_hw + 8.0))
    rail_r = max(min_width - 32.0, coil_x + max(32.0, max_coil_hw + 8.0), max_arm_clear + 28.0 + max_jump_w + 16.0)
    for row_y, ax, anid, _, coil in leaves:
        if coil is None:
            out.append(h._segment(ax, row_y, rail_r, row_y, wires.next_wire_id(anid, "end")))
            continue
        cnid, ctg, crec = coil
        if str(crec.get("kind") or "").upper() == "JMP":
            jx = max(ax + 28.0, max_arm_clear + 20.0)
            out.append(h._segment(ax, row_y, jx - 10, row_y, wires.next_wire_id(anid, cnid)))
            out.extend(h._jump_coil(jx, row_y, crec, cnid, ctg))
        else:
            out.append(h._segment(ax, row_y, coil_x - 14, row_y, wires.next_wire_id(anid, cnid)))
            out.extend(h._coil(coil_x, row_y, crec, cnid, ctg))
            out.append(h._segment(coil_x + 14, row_y, rail_r, row_y, wires.next_wire_id(cnid, "end")))
    return out, rail_r + 32.0, rail_r
