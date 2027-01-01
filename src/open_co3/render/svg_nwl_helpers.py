"""Shared display helpers for NWL/FBD box, contact, coil, and fan-out rendering."""

from __future__ import annotations

import re
from typing import Any

from ..ir.graphs import IdSequencer
from .svg_common import COIL_MOD, STRUCTURE, clip, line, sim_attrs, text

TAG_CLIP = 34
MIN_LAD_WIDTH = 920.0
RAIL_L = 32.0
FANOUT_ROW_H = 48.0
_Q_OUT_FBS = {"TON", "TOF", "TP", "CTU", "CTD", "R_TRIG", "F_TRIG"}
_Q1_OUT_FBS = {"SR", "RS"}
_COIL_MODS = {
    "SET": "S", "S": "S", "RESET": "R", "R": "R",
    "NEG": "/", "NOT": "/", "P": "P", "R_TRIG": "P", "N": "N", "F_TRIG": "N",
}
_CONTACT_MODS = {"P": "P", "R_TRIG": "P", "N": "N", "F_TRIG": "N"}


def _segment(x0: float, y0: float, x1: float, y1: float, wid: str) -> str:
    """A rung wire segment with its deterministic ``data-sim-wire-id``."""
    return line(x0, y0, x1, y1, extra=sim_attrs(wire_id=wid))


def _box_pins(rec: dict[str, Any]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    raw_in = list((rec.get("inputs") or {}).items())
    raw_out = list((rec.get("outputs") or {}).items())
    inputs = [(str(k), str(v or "")) for k, v in raw_in if str(k).upper() != "EN"]
    outputs = [(str(k), str(v or "")) for k, v in raw_out if str(k).upper() != "ENO"]
    en_op = next((str(v or "") for k, v in raw_in if str(k).upper() == "EN"), "")
    eno_op = next((str(v or "") for k, v in raw_out if str(k).upper() == "ENO"), "")
    is_exec = str(rec.get("box_type") or "").upper() == "EXECUTE"
    if rec.get("en") or is_exec or any(str(k).upper() == "EN" for k, _ in raw_in):
        inputs.insert(0, ("EN", en_op))
    if rec.get("eno") or is_exec or any(str(k).upper() == "ENO" for k, _ in raw_out):
        outputs.insert(0, ("ENO", eno_op))
    existing_out = {p.upper() for p, _ in outputs}
    for pname in rec.get("output_pins") or []:
        if str(pname).upper() not in existing_out:
            outputs.append((str(pname), ""))
            existing_out.add(str(pname).upper())
    if not outputs:
        box_type = str(rec.get("box_type") or "").upper()
        if box_type in _Q_OUT_FBS:
            outputs.append(("Q", ""))
        elif box_type == "CTUD":
            outputs.append(("QU", ""))
        elif box_type in _Q1_OUT_FBS:
            outputs.append(("Q1", ""))
    return inputs, outputs


def _skip_pin_operand(pin: str, operand: str) -> bool:
    return pin.upper() in ("EN", "ENO") and (operand.upper() in ("", "RAIL") or "(" in operand)


def _operand_width(pins: list[tuple[str, str]]) -> float:
    max_chars = max((len(clip(op, TAG_CLIP)) for pin, op in pins if op and not _skip_pin_operand(pin, op)), default=0)
    return max_chars * 6.4 + 26.0 if max_chars else 0.0


def _is_negated(rec: dict[str, Any]) -> bool:
    return str(rec.get("kind") or "NO").upper() in ("NC", "NOT")


def _condition_operand(value: object) -> tuple[str, bool]:
    condition = str(value or "").strip()
    if condition.upper().startswith("NOT "):
        return condition[4:].strip(), True
    return condition, False


def _st_snippet_lines(rec: dict[str, Any]) -> list[str]:
    if str(rec.get("box_type") or "").upper() != "EXECUTE":
        return []
    raw = rec.get("st_snippet")
    if not isinstance(raw, str) or not raw.strip():
        return []
    lines = [ln.expandtabs(4) for ln in raw.strip().splitlines()]
    return lines[:10] + (["..."] if len(lines) > 10 else [])


def _box_width(
    rec: dict[str, Any], inputs: list[tuple[str, str]], outputs: list[tuple[str, str]]
) -> float:
    box_type = str(rec.get("box_type") or "FB")
    max_in = max((len(pin) for pin, _ in inputs), default=0)
    max_out = max((len(pin) for pin, _ in outputs), default=0)
    snippet_width = max((len(clip(item, 48)) * 6.2 + 20 for item in _st_snippet_lines(rec)), default=0)
    base_width = min(340.0, max(140.0, len(box_type) * 7.8 + 24.0, (max_in + max_out) * 6.5 + 32.0))
    return max(base_width, min(420.0, snippet_width))


def _st_snippet_elements(rec: dict[str, Any], x: float, y: float) -> list[str]:
    return [
        text(x, y + 12 + index * 14, line_text, size=10)
        for index, line_text in enumerate(_st_snippet_lines(rec))
    ]


def _st_snippet_height(rec: dict[str, Any]) -> int:
    lines = _st_snippet_lines(rec)
    return len(lines) * 14 + 6 if lines else 0


def _branch_inputs(net: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        (str(group.get("mode") or "").upper(), str(value or "").strip())
        for group in net.get("parallel_branches") or []
        for value in (group.get("branches") or [])
        if str(value or "").strip()
    ]


def _branch_contact(x: float, y: float, value: str, *, tag: str) -> list[str]:
    operand, negated = _condition_operand(value)
    out = [
        line(x - 12, y - 12, x - 12, y + 12, stroke=STRUCTURE, sw=2),
        line(x + 12, y - 12, x + 12, y + 12, stroke=STRUCTURE, sw=2),
    ]
    if negated:
        out.append(line(x - 11, y + 11, x + 11, y - 11, stroke=STRUCTURE, sw=1.5))
    out.append(text(x, y - 20, clip(operand, 26), size=11, anchor="middle", extra=sim_attrs(tag=tag)))
    return out


def _contact(cx: float, ry: float, rec: dict[str, Any], nid: str, tg: str) -> list[str]:
    """IEC 61131-3 contact: flush 24px vertical bars, slash for NC, P/N for edges."""
    kind = str(rec.get("kind") or "NO").upper()
    operand = str(rec.get("operand") or "")
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    out.append(line(cx - 12, ry - 12, cx - 12, ry + 12, sw=2))
    out.append(line(cx + 12, ry - 12, cx + 12, ry + 12, sw=2))
    if kind in ("NC", "NOT"):
        out.append(line(cx - 11, ry + 11, cx + 11, ry - 11, sw=1.5))
    elif kind in _CONTACT_MODS:
        out.append(text(cx, ry + 4, _CONTACT_MODS[kind], size=11, fill=COIL_MOD, anchor="middle"))
    out.append(text(cx, ry - 20, clip(operand, TAG_CLIP), size=11, anchor="middle", extra=sim_attrs(tag=operand)))
    out.append("</g>")
    return out


def _coil(cx: float, ry: float, rec: dict[str, Any], nid: str, tg: str) -> list[str]:
    """IEC 61131-3 coil: twin curved arcs with modifier letter centered inside."""
    kind = str(rec.get("kind") or "OUT").upper()
    operand = str(rec.get("operand") or "")
    mod = _COIL_MODS.get(kind, "")
    arc = f'fill="none" stroke="{STRUCTURE}" stroke-width="2"'
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    out.append(f'<path d="M {cx - 9:.0f} {ry - 12:.0f} q -10 12 0 24" {arc}/>')
    out.append(f'<path d="M {cx + 9:.0f} {ry - 12:.0f} q 10 12 0 24" {arc}/>')
    if mod:
        out.append(text(cx, ry + 4, mod, size=11, fill=COIL_MOD, anchor="middle"))
    out.append(text(cx, ry - 20, clip(operand, TAG_CLIP), size=11, anchor="middle", extra=sim_attrs(tag=operand)))
    out.append("</g>")
    return out


def _jump_coil(cx: float, ry: float, rec: dict[str, Any], nid: str, tg: str) -> list[str]:
    """IEC 61131-3 Table 50 / CODESYS LD conditional jump (``▶ Label``)."""
    operand = str(rec.get("operand") or "")
    pts = f"{cx - 10:.0f},{ry - 6:.0f} {cx:.0f},{ry:.0f} {cx - 10:.0f},{ry + 6:.0f}"
    return [
        f"<g{sim_attrs(node_id=nid, tag=tg)}>",
        f'<polygon points="{pts}" fill="{STRUCTURE}" stroke="{STRUCTURE}" stroke-width="1" class="ld-jump"/>',
        text(cx + 6, ry + 4, clip(operand, TAG_CLIP), size=11, extra=f' font-weight="600"{sim_attrs(tag=operand)}'),
        "</g>",
    ]


def _svg_parts(svg: str) -> tuple[int, int, str]:
    root = re.search(r"<svg\b[^>]*>", svg)
    if not root:
        raise ValueError("renderer produced an SVG without a root element")
    attrs = root.group(0)
    dims = [re.search(rf'\b{name}="(\d+)"', attrs) for name in ("width", "height")]
    end = svg.rfind("</svg>")
    if not all(dims) or end < root.end():
        raise ValueError("renderer produced an incomplete SVG document")
    fragment = re.sub(
        r'^<rect x="0" y="0" width="100%" height="100%" fill="[^"]*"/>',
        "",
        svg[root.end():end],
        count=1,
    )
    return int(dims[0].group(1)), int(dims[1].group(1)), fragment


def _group_parallel_contacts(
    contacts: list[tuple[str, str, dict[str, Any]]],
    parallel_branches: list[dict[str, Any]],
) -> tuple[list[list[tuple[str, str, dict[str, Any]]]], list[dict[str, Any]]]:
    """Group contiguous contacts matched by simple ``parallel_branches`` into stacks."""
    if not contacts or not parallel_branches:
        return [[c] for c in contacts], list(parallel_branches)

    groups: list[list[tuple[str, str, dict[str, Any]]]] = []
    used: set[int] = set()
    i = 0
    while i < len(contacts):
        matched: int | None = None
        matched_len = 0
        for bi, br in enumerate(parallel_branches):
            if bi in used:
                continue
            b_ops = [
                _condition_operand(b)[0]
                for b in (br.get("branches") or [])
                if str(b or "").strip()
            ]
            if len(b_ops) < 2 or i + len(b_ops) > len(contacts):
                continue
            if [str(contacts[i + k][2].get("operand") or "") for k in range(len(b_ops))] == b_ops:
                matched = bi
                matched_len = len(b_ops)
                break
        if matched is not None:
            used.add(matched)
            groups.append(contacts[i : i + matched_len])
            i += matched_len
        else:
            groups.append([contacts[i]])
            i += 1
    remaining = [br for bi, br in enumerate(parallel_branches) if bi not in used]
    return groups, remaining


def _collect_and_operands(node: Any, skip_vid: int | None) -> list[str] | None:
    """Flatten a series AND expression tree into operand names, stripping ``skip_vid``."""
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


def _pop_by_operand(
    pool: list[tuple[str, str, dict[str, Any]]], operand: str
) -> tuple[str, str, dict[str, Any]] | None:
    for idx, item in enumerate(pool):
        if str(item[2].get("operand") or "").strip() == operand:
            return pool.pop(idx)
    return None


def _fanout_specs_from_tree(tree: list[Any]) -> tuple[list[str], list[tuple[list[str], str]], int] | None:
    """Extract ``(trunk_names, [(arm_names, coil_name), ...], var_id)`` from NWL or LD2 ``fbd_tree``."""
    if len(tree) == 1 and isinstance(tree[0], dict) and tree[0].get("kind") == "branch":
        branch = tree[0]
        vid = branch.get("var_id")
        targets = branch.get("targets") or []
        if not isinstance(vid, int) or len(targets) < 2:
            return None
        trunk_names = _collect_and_operands(branch.get("input"), None)
        if trunk_names is None:
            return None
        arm_specs: list[tuple[list[str], str]] = []
        for tgt in targets:
            if not isinstance(tgt, dict) or tgt.get("kind") != "assign":
                return None
            arm_names = _collect_and_operands(tgt.get("input"), vid)
            coil_name = str(tgt.get("target") or "").strip()
            if arm_names is None or not coil_name:
                return None
            arm_specs.append((arm_names, coil_name))
        return trunk_names, arm_specs, vid

    if len(tree) >= 2 and all(isinstance(t, dict) and t.get("kind") == "assign" for t in tree):
        raw_arms: list[tuple[list[str], str]] = []
        for tgt in tree:
            ops = _collect_and_operands(tgt.get("input"), None)
            coil_name = str(tgt.get("target") or "").strip()
            if ops is None or not coil_name:
                return None
            raw_arms.append((ops, coil_name))
        prefix = list(raw_arms[0][0])
        for ops, _ in raw_arms[1:]:
            cut = 0
            while cut < len(prefix) and cut < len(ops) and prefix[cut] == ops[cut]:
                cut += 1
            prefix = prefix[:cut]
        arm_specs = [(ops[len(prefix) :], coil) for ops, coil in raw_arms]
        return prefix, arm_specs, -1
    return None


def _extract_fanout_plan(
    net: dict[str, Any],
    net_ids: dict[str, list[tuple[str, str, dict[str, Any]]]],
) -> dict[str, Any] | None:
    """Extract a verified 1-to-1 LD fan-out branch tree (trunk -> parallel arms)."""
    if net_ids["boxes"] or len(net_ids["coils"]) < 2:
        return None
    specs = _fanout_specs_from_tree(list(net.get("fbd_tree") or []))
    if specs is None:
        return None
    trunk_names, arm_specs, vid = specs
    if not any(arm_names for arm_names, _ in arm_specs):
        return None

    rem_contacts = list(net_ids["contacts"])
    rem_coils = list(net_ids["coils"])
    trunk: list[tuple[str, str, dict[str, Any]]] = []
    for name in trunk_names:
        found = _pop_by_operand(rem_contacts, name)
        if found is None:
            return None
        trunk.append(found)
    arms: list[tuple[list[tuple[str, str, dict[str, Any]]], tuple[str, str, dict[str, Any]]]] = []
    for arm_names, coil_name in arm_specs:
        arm_contacts: list[tuple[str, str, dict[str, Any]]] = []
        for name in arm_names:
            found = _pop_by_operand(rem_contacts, name)
            if found is None:
                return None
            arm_contacts.append(found)
        coil = _pop_by_operand(rem_coils, coil_name)
        if coil is None:
            return None
        arms.append((arm_contacts, coil))
    if rem_contacts or rem_coils:
        return None
    return {"trunk": trunk, "arms": arms, "var_id": vid}


def _render_fanout_body(
    plan: dict[str, Any],
    ry: float,
    wires: IdSequencer,
    min_width: float = MIN_LAD_WIDTH,
) -> tuple[list[str], float, float]:
    """Render a shared LD trunk splitting into parallel arms with per-arm contacts."""
    out: list[str] = []
    prev_x, prev_nid, prev_label_r, prev_clear = RAIL_L, "rail", RAIL_L + 8.0, RAIL_L + 12.0
    for nid, tg, rec in plan["trunk"]:
        hw = max(34.0, len(clip(str(rec.get("operand") or ""), TAG_CLIP)) * 3.5 + 8.0)
        cx = max(prev_x + 56.0, prev_label_r + hw)
        out.append(_segment(prev_x, ry, cx - 12, ry, wires.next_wire_id(prev_nid, nid)))
        out.extend(_contact(cx, ry, rec, nid, tg))
        prev_x, prev_nid, prev_label_r = cx + 12, nid, cx + hw
        prev_clear = max(prev_clear, prev_label_r + 6.0)

    arms = plan["arms"]
    last_y = ry + (len(arms) - 1) * FANOUT_ROW_H
    split_x = RAIL_L if not plan["trunk"] else max(prev_x + 24.0, prev_clear + 16.0)
    if plan["trunk"]:
        out.append(_segment(prev_x, ry, split_x, ry, wires.next_wire_id(prev_nid, "branch-split")))
        out.append(_segment(split_x, ry, split_x, last_y, wires.next_wire_id("branch-split", "branch-split-end")))

    arm_ends: list[tuple[float, float, str, float, tuple[str, str, dict[str, Any]]]] = []
    for idx, (arm_contacts, coil) in enumerate(arms):
        row_y = ry + idx * FANOUT_ROW_H
        ax, anid, alabel_r, aclear = split_x, "branch-split", split_x + 10.0, split_x + 14.0
        for nid, tg, rec in arm_contacts:
            hw = max(34.0, len(clip(str(rec.get("operand") or ""), TAG_CLIP)) * 3.5 + 8.0)
            cx = max(ax + 56.0, alabel_r + hw)
            out.append(_segment(ax, row_y, cx - 12, row_y, wires.next_wire_id(anid, nid)))
            out.extend(_contact(cx, row_y, rec, nid, tg))
            ax, anid, alabel_r = cx + 12, nid, cx + hw
            aclear = max(aclear, alabel_r + 6.0)
        arm_ends.append((row_y, ax, anid, aclear, coil))

    max_arm_clear = max(item[3] for item in arm_ends)
    coil_hws = [
        max(34.0, len(clip(str(c[2].get("operand") or ""), TAG_CLIP)) * 3.5 + 8.0)
        for _, c in arms if str(c[2].get("kind") or "").upper() != "JMP"
    ]
    jump_ws = [
        len(clip(str(c[2].get("operand") or ""), TAG_CLIP)) * 6.6 + 24.0
        for _, c in arms if str(c[2].get("kind") or "").upper() == "JMP"
    ]
    max_coil_hw, max_jump_w = max(coil_hws, default=34.0), max(jump_ws, default=0.0)
    coil_x = max(max_arm_clear + max_coil_hw + 12.0, min_width - 32.0 - max(44.0, max_coil_hw + 8.0))
    rail_r = max(min_width - 32.0, coil_x + max(32.0, max_coil_hw + 8.0), max_arm_clear + 28.0 + max_jump_w + 16.0)
    for row_y, ax, anid, _, (cnid, ctg, crec) in arm_ends:
        if str(crec.get("kind") or "").upper() == "JMP":
            jx = max(ax + 28.0, max_arm_clear + 20.0)
            out.append(_segment(ax, row_y, jx - 10, row_y, wires.next_wire_id(anid, cnid)))
            out.extend(_jump_coil(jx, row_y, crec, cnid, ctg))
        else:
            out.append(_segment(ax, row_y, coil_x - 14, row_y, wires.next_wire_id(anid, cnid)))
            out.extend(_coil(coil_x, row_y, crec, cnid, ctg))
            out.append(_segment(coil_x + 14, row_y, rail_r, row_y, wires.next_wire_id(cnid, "end")))
    return out, rail_r + 32.0, rail_r
