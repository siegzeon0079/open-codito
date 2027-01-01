"""Ladder / FBD network SVG rendering from ``ir`` NWL graph dicts.

The NWL decoders emit no coordinates, so this module synthesizes a
deterministic rung layout: a left power rail, series/parallel contacts,
inline FB/operator boxes with named pins, post-box contacts in topological
order, fan-out parallel branch trees, and right-aligned coils or conditional
jumps.  Every element carries the simulator seams from :mod:`open_co3.ir.graphs`.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ..ir.graphs import IdSequencer, iter_pou_nodes
from ..ir.models import PouInfo
from .svg_common import (
    BOX_BG,
    BOX_HDR,
    MARGIN,
    TEXT_MUTED,
    clip,
    line,
    rect,
    section_label,
    sim_attrs,
    svg_document,
    text,
)
from .svg_nwl_helpers import (
    FANOUT_ROW_H,
    MIN_LAD_WIDTH,
    RAIL_L,
    TAG_CLIP,
    _box_pins,
    _box_width,
    _branch_contact,
    _branch_inputs,
    _coil,
    _condition_operand,
    _contact,
    _extract_fanout_plan,
    _group_parallel_contacts,
    _jump_coil,
    _operand_width,
    _render_fanout_body,
    _segment,
    _skip_pin_operand,
    _st_snippet_elements,
    _st_snippet_height,
)

BOX_HDR_H = 24
PIN_H = 20
BRANCH_ROW_H = 44.0


def _net_height(net: dict[str, Any], *, fanout_rows: int = 0) -> int:
    """Vertical space for one network band (rails, labels, boxes, branches)."""
    boxes = list(net.get("fb_calls") or []) + list(net.get("operations") or [])
    coils = list(net.get("coils") or [])
    has_graphics = bool(boxes or net.get("contacts") or coils or net.get("parallel_branches"))
    max_pins = max((max(len(_box_pins(b)[0]), len(_box_pins(b)[1])) for b in boxes), default=0)
    below_ry = max(48, (max_pins - 1) * PIN_H + 34) if max_pins else 48
    snippet_height = max((_st_snippet_height(box) for box in boxes), default=0)
    raw_contacts = [("", "", c) for c in (net.get("contacts") or [])]
    contact_groups, rem_branches = _group_parallel_contacts(raw_contacts, list(net.get("parallel_branches") or []))
    max_par_rows = max((len(g) for g in contact_groups), default=1)
    if max_par_rows > 1:
        below_ry = max(below_ry, (max_par_rows - 1) * int(BRANCH_ROW_H) + 48)
    if fanout_rows > 1:
        below_ry = max(below_ry, (fanout_rows - 1) * int(FANOUT_ROW_H) + 48)
    elif len(coils) > 1:
        below_ry = max(below_ry, (len(coils) - 1) * int(BRANCH_ROW_H) + 48)
    branch_inputs = _branch_inputs(net) if not net.get("contacts") else []
    label_pad = 18 if str(net.get("label") or "").strip() else 0
    height = max(72 + label_pad + below_ry + snippet_height, 90 + label_pad + max(0, len(branch_inputs) - 1) * 36)
    if net.get("rungs") and not has_graphics:
        height += 20
    if not branch_inputs and not fanout_rows and rem_branches:
        height += 16 * max(0, len(rem_branches) - 1)
    return height


def _box(
    bx: float, ry: float, box_w: float, rec: dict[str, Any], nid: str, tg: str,
    in0_wired: bool = True, out0_wired: bool = True, prev_nid: str = "rail",
) -> list[str]:
    """IEC 61131-3 FB/operator box with shaded header and external operand tags."""
    inputs, outputs = _box_pins(rec)
    rows = max(1, max(len(inputs), len(outputs)))
    bh = BOX_HDR_H + rows * PIN_H + 8 + _st_snippet_height(rec)
    by = ry - BOX_HDR_H - 12  # Align EN/ENO (row 0) dead flush with rung wire ry.
    box_type = str(rec.get("box_type") or "FB")
    hdr_limit = max(8, int((box_w - 16.0) / 7.2))
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    if rec.get("instance"):
        out.append(text(bx + box_w / 2, by - 6, str(rec["instance"]), size=10, fill=TEXT_MUTED, anchor="middle"))
    out.append(rect(bx, by, box_w, bh, fill=BOX_BG, rx=0, sw=1.5))
    out.append(rect(bx, by, box_w, BOX_HDR_H, fill=BOX_HDR, rx=0, sw=1.0))
    out.append(line(bx, by + BOX_HDR_H, bx + box_w, by + BOX_HDR_H, sw=1))
    hdr_lbl = clip(box_type, hdr_limit)
    out.append(text(bx + box_w / 2, by + 16, hdr_lbl, size=12, anchor="middle", extra=' font-weight="700"'))
    for i, (pin, operand) in enumerate(inputs):
        py = by + BOX_HDR_H + 12 + i * PIN_H
        out.append(line(bx, py, bx - 10, py, sw=1.5))
        out.append(text(bx + 7, py + 4, pin, size=10))
        if not operand or _skip_pin_operand(pin, operand):
            continue
        if i == 0 and in0_wired and (prev_nid != "rail" or operand.upper() == "RAIL" or pin.upper() == "EN"):
            continue
        iy = py - 6 if (i == 0 and in0_wired) else py + 4
        out.append(text(bx - 14, iy, clip(operand, TAG_CLIP), size=10, anchor="end", extra=sim_attrs(tag=operand)))
    for i, (pin, operand) in enumerate(outputs):
        py = by + BOX_HDR_H + 12 + i * PIN_H
        out.append(line(bx + box_w, py, bx + box_w + 10, py, sw=1.5))
        out.append(text(bx + box_w - 7, py + 4, pin, size=10, anchor="end"))
        if operand and not _skip_pin_operand(pin, operand):
            oy = py - 6 if (i == 0 and out0_wired) else py + 4
            out.append(
                text(
                    bx + box_w + 14, oy, clip(operand, TAG_CLIP),
                    size=10, anchor="start", extra=sim_attrs(tag=operand),
                )
            )
    out.extend(_st_snippet_elements(rec, bx + 8, by + BOX_HDR_H + rows * PIN_H + 2))
    out.append("</g>")
    return out


def _net_ids(
    net: dict[str, Any], ids: Iterator[tuple[str, str]]
) -> dict[str, list[tuple[str, str, dict[str, Any]]]]:
    """Allocate IR node ids in the exact ``iter_pou_nodes`` order."""
    out: dict[str, list[tuple[str, str, dict[str, Any]]]] = {"contacts": [], "coils": [], "boxes": []}
    for key, target in (("contacts", "contacts"), ("coils", "coils"), ("fb_calls", "boxes"), ("operations", "boxes")):
        for rec in net.get(key) or []:
            nid, tg = next(ids)
            out[target].append((nid, tg, rec))
    return out


def _split_ordered_elements(
    contacts: list[tuple[str, str, dict[str, Any]]],
    boxes: list[tuple[str, str, dict[str, Any]]],
) -> tuple[list[tuple[str, str, dict[str, Any]]], list[tuple[str, tuple[str, str, dict[str, Any]]]]]:
    """Split pre-box contacts from an interleaved box/post-box-contact stream."""
    box_orders = [b[2]["order"] for b in boxes if isinstance(b[2].get("order"), int)]
    if not box_orders or not any(isinstance(c[2].get("order"), int) for c in contacts):
        return contacts, [("box", b) for b in boxes]
    first_box = min(box_orders)
    pre = [c for c in contacts if not isinstance(c[2].get("order"), int) or c[2]["order"] < first_box]
    post = [c for c in contacts if isinstance(c[2].get("order"), int) and c[2]["order"] > first_box]
    stream: list[tuple[int, str, tuple[str, str, dict[str, Any]]]] = [
        (int(b[2].get("order", first_box)), "box", b) for b in boxes
    ] + [(int(c[2]["order"]), "contact", c) for c in post]
    stream.sort(key=lambda item: item[0])
    return pre, [(kind, item) for _, kind, item in stream]


def _render_outputs(
    coils: list[tuple[str, str, dict[str, Any]]],
    ry: float,
    prev_x: float,
    prev_nid: str,
    prev_right_clear: float,
    wires: IdSequencer,
    min_width: float = MIN_LAD_WIDTH,
) -> tuple[list[str], float, float]:
    """Render single or parallel LD coils and conditional jumps on the right rail."""
    out: list[str] = []
    if not coils:
        width = max(min_width, prev_right_clear + 48.0, prev_x + 64.0)
        rail_r = width - 32.0
        out.append(_segment(prev_x, ry, rail_r, ry, wires.next_wire_id(prev_nid, "end")))
        return out, width, rail_r

    coil_hws = [
        max(34.0, len(clip(str(r.get("operand") or ""), TAG_CLIP)) * 3.5 + 8.0)
        for _, _, r in coils if str(r.get("kind") or "").upper() != "JMP"
    ]
    jump_ws = [
        len(clip(str(r.get("operand") or ""), TAG_CLIP)) * 6.6 + 24.0
        for _, _, r in coils if str(r.get("kind") or "").upper() == "JMP"
    ]
    max_coil_hw = max(coil_hws, default=34.0)
    max_jump_w = max(jump_ws, default=0.0)

    if len(coils) == 1:
        nid, tg, rec = coils[0]
        if str(rec.get("kind") or "").upper() == "JMP":
            cx = max(prev_right_clear + 28.0, min_width - 32.0 - max_jump_w - 16.0)
            width = max(min_width, cx + max_jump_w + 48.0)
            rail_r = width - 32.0
            out.append(_segment(prev_x, ry, cx - 10, ry, wires.next_wire_id(prev_nid, nid)))
            out.extend(_jump_coil(cx, ry, rec, nid, tg))
            return out, width, rail_r
        cx = max(prev_right_clear + max_coil_hw + 8.0, min_width - 32.0 - max(44.0, max_coil_hw + 8.0))
        rail_r = max(min_width - 32.0, cx + max(32.0, max_coil_hw + 8.0))
        width = rail_r + 32.0
        out.append(_segment(prev_x, ry, cx - 14, ry, wires.next_wire_id(prev_nid, nid)))
        out.extend(_coil(cx, ry, rec, nid, tg))
        out.append(_segment(cx + 14, ry, rail_r, ry, wires.next_wire_id(nid, "end")))
        return out, width, rail_r

    right_span = max(max_coil_hw * 2.0 + 28.0, max_jump_w + 40.0)
    split_x = max(prev_right_clear + 20.0, min_width - 32.0 - right_span)
    coil_x = max(split_x + 36.0, split_x + max_coil_hw + 12.0)
    rail_r = max(min_width - 32.0, coil_x + max(32.0, max_coil_hw + 8.0), split_x + 28.0 + max_jump_w + 16.0)
    width = rail_r + 32.0
    last_y = ry + (len(coils) - 1) * BRANCH_ROW_H
    out.append(_segment(prev_x, ry, split_x, ry, wires.next_wire_id(prev_nid, "out-split")))
    out.append(_segment(split_x, ry, split_x, last_y, wires.next_wire_id("out-split", "out-split-end")))
    for idx, (nid, tg, rec) in enumerate(coils):
        row_y = ry + idx * BRANCH_ROW_H
        if str(rec.get("kind") or "").upper() == "JMP":
            jx = split_x + 28.0
            out.append(_segment(split_x, row_y, jx - 10, row_y, wires.next_wire_id("out-split", nid)))
            out.extend(_jump_coil(jx, row_y, rec, nid, tg))
        else:
            out.append(_segment(split_x, row_y, coil_x - 14, row_y, wires.next_wire_id("out-split", nid)))
            out.extend(_coil(coil_x, row_y, rec, nid, tg))
            out.append(_segment(coil_x + 14, row_y, rail_r, row_y, wires.next_wire_id(nid, "end")))
    return out, width, rail_r


def _render_network_body(
    net: dict[str, Any],
    net_ids: dict[str, list[tuple[str, str, dict[str, Any]]]],
    wires: IdSequencer,
    top_y: float,
    min_width: float = MIN_LAD_WIDTH,
) -> tuple[list[str], float, int]:
    """Render one network rung (rails, label, contacts, boxes, right-aligned outputs)."""
    if net.get("out_commented"):
        return [text(MARGIN, top_y + 28, "network commented out", size=11, fill=TEXT_MUTED)], min_width, 52

    fanout_plan = _extract_fanout_plan(net, net_ids)
    height = _net_height(net, fanout_rows=len(fanout_plan["arms"]) if fanout_plan else 0)
    net_label = str(net.get("label") or "").strip()
    label_pad = 18.0 if net_label else 0.0
    branch_inputs = _branch_inputs(net) if not net_ids["contacts"] else []
    ry = top_y + 68.0 + label_pad + max(0, len(branch_inputs) - 1) * 18.0
    body: list[str] = []
    if net_label:
        body.append(
            text(RAIL_L + 10, top_y + 20, f"{net_label}:", size=11.5, extra=' font-weight="600" class="ld-label"')
        )

    if fanout_plan is not None:
        fan_elems, width, rail_r = _render_fanout_body(fanout_plan, ry, wires, min_width=min_width)
        body.extend(fan_elems)
        rails = [
            line(RAIL_L, top_y + 8, RAIL_L, top_y + height - 8, sw=2.5),
            line(rail_r, top_y + 8, rail_r, top_y + height - 8, sw=2.5),
        ]
        return rails + body, width, height

    prev_x, prev_nid = RAIL_L, "rail"
    prev_right_clear = RAIL_L + 12.0
    prev_label_right = RAIL_L + 8.0
    if branch_inputs:
        start_bus, contact_x, merge_x = RAIL_L + 28.0, RAIL_L + 76.0, RAIL_L + 132.0
        first_y = ry - (len(branch_inputs) - 1) * 18.0
        last_y = ry + (len(branch_inputs) - 1) * 18.0
        body.append(_segment(RAIL_L, ry, start_bus, ry, wires.next_wire_id("rail", "branch-input")))
        bid_end = wires.next_wire_id("branch-input", "branch-input-end")
        body.append(_segment(start_bus, first_y, start_bus, last_y, bid_end))
        body.append(_segment(merge_x, first_y, merge_x, last_y, wires.next_wire_id("branch-merge", "branch-merge-end")))
        for i, (_, value) in enumerate(branch_inputs):
            by, bid = first_y + i * 36.0, f"branch{i + 1}"
            body.append(_segment(start_bus, by, contact_x - 12, by, wires.next_wire_id("branch-input", bid)))
            body.extend(_branch_contact(contact_x, by, value, tag=_condition_operand(value)[0]))
            body.append(_segment(contact_x + 12, by, merge_x, by, wires.next_wire_id(bid, "branch-merge")))
        prev_x, prev_nid, prev_right_clear, prev_label_right = merge_x, "branch-merge", merge_x + 12.0, merge_x + 8.0

    pre_contacts, ordered_tail = _split_ordered_elements(net_ids["contacts"], net_ids["boxes"])
    contact_groups, rem_branches = _group_parallel_contacts(pre_contacts, list(net.get("parallel_branches") or []))
    for group in contact_groups:
        if len(group) == 1:
            nid, tg, rec = group[0]
            half_w = max(34.0, len(clip(str(rec.get("operand") or ""), TAG_CLIP)) * 3.5 + 8.0)
            cx = max(prev_x + 56.0, prev_label_right + half_w)
            body.append(_segment(prev_x, ry, cx - 12, ry, wires.next_wire_id(prev_nid, nid)))
            body.extend(_contact(cx, ry, rec, nid, tg))
            prev_x, prev_nid, prev_label_right = cx + 12, nid, cx + half_w
            prev_right_clear = max(prev_right_clear, prev_label_right + 6.0)
            continue
        max_hw = max(max(34.0, len(clip(str(r.get("operand") or ""), TAG_CLIP)) * 3.5 + 8.0) for _, _, r in group)
        split_x = RAIL_L if prev_nid == "rail" else prev_x + 16.0
        last_y = ry + (len(group) - 1) * BRANCH_ROW_H
        if prev_nid != "rail":
            body.append(_segment(prev_x, ry, split_x, ry, wires.next_wire_id(prev_nid, f"{group[0][0]}-split")))
            body.append(_segment(split_x, ry, split_x, last_y, wires.next_wire_id(f"{group[0][0]}-split", "split-end")))
        cx = max(split_x + 48.0, prev_label_right + max_hw)
        merge_x, merge_id = max(cx + 36.0, cx + max_hw + 10.0), f"{group[-1][0]}-merge"
        for row_idx, (nid, tg, rec) in enumerate(group):
            by = ry + row_idx * BRANCH_ROW_H
            body.append(_segment(split_x, by, cx - 12, by, wires.next_wire_id(prev_nid, nid)))
            body.extend(_contact(cx, by, rec, nid, tg))
            body.append(_segment(cx + 12, by, merge_x, by, wires.next_wire_id(nid, merge_id)))
        body.append(_segment(merge_x, ry, merge_x, last_y, wires.next_wire_id(merge_id, "merge-end")))
        prev_x, prev_nid, prev_label_right = merge_x, merge_id, merge_x + 6.0
        prev_right_clear = max(prev_right_clear, merge_x + 12.0)

    for elem_kind, (nid, tg, rec) in ordered_tail:
        if elem_kind == "box":
            inputs, outputs = _box_pins(rec)
            box_w = _box_width(rec, inputs, outputs)
            in_for_width = inputs[1:] if (prev_nid != "rail" and inputs) else inputs
            bx = max(prev_x + 56.0, prev_right_clear + _operand_width(in_for_width))
            body.append(_segment(prev_x, ry, bx, ry, wires.next_wire_id(prev_nid, nid)))
            body.extend(_box(bx, ry, box_w, rec, nid, tg, in0_wired=True, out0_wired=True, prev_nid=prev_nid))
            prev_x, prev_nid = bx + box_w, nid
            prev_right_clear = bx + box_w + _operand_width(outputs)
            prev_label_right = max(prev_label_right, prev_right_clear)
        else:
            half_w = max(34.0, len(clip(str(rec.get("operand") or ""), TAG_CLIP)) * 3.5 + 8.0)
            cx = max(prev_x + 56.0, prev_label_right + half_w)
            body.append(_segment(prev_x, ry, cx - 12, ry, wires.next_wire_id(prev_nid, nid)))
            body.extend(_contact(cx, ry, rec, nid, tg))
            prev_x, prev_nid, prev_label_right = cx + 12, nid, cx + half_w
            prev_right_clear = max(prev_right_clear, prev_label_right + 6.0)

    if net_ids["coils"] and not net_ids["contacts"] and not net_ids["boxes"] and not branch_inputs:
        condition = str(net_ids["coils"][0][2].get("condition") or "").strip()
        operand, _ = _condition_operand(condition)
        if operand and not any(char.isspace() or char in "()+*/<>=&|" for char in operand):
            half_w = len(clip(operand, TAG_CLIP)) * 3.5 + 8.0
            contact_x = max(prev_x + 56.0, prev_label_right + half_w)
            body.append(_segment(prev_x, ry, contact_x - 12, ry, wires.next_wire_id(prev_nid, "condition")))
            body.extend(_branch_contact(contact_x, ry, condition, tag=operand))
            prev_x, prev_nid, prev_label_right = contact_x + 12, "condition", contact_x + half_w
            prev_right_clear = prev_label_right + 6.0

    out_elems, width, rail_r = _render_outputs(
        net_ids["coils"], ry, prev_x, prev_nid, prev_right_clear, wires, min_width=min_width
    )
    body.extend(out_elems)
    rails = [
        line(RAIL_L, top_y + 8, RAIL_L, top_y + height - 8, sw=2.5),
        line(rail_r, top_y + 8, rail_r, top_y + height - 8, sw=2.5),
    ]
    body = rails + body
    has_graphics = bool(net_ids["contacts"] or net_ids["boxes"] or net_ids["coils"] or branch_inputs)
    branches = [] if branch_inputs else rem_branches
    for bi, br in enumerate(branches):
        label = f"parallel: {br.get('input', '')} -> {', '.join(str(b) for b in (br.get('branches') or []))}"
        by_lbl = top_y + height - 14 - (len(branches) - 1 - bi) * 16
        body.append(text(MARGIN + 16, by_lbl, label, size=10, fill=TEXT_MUTED))
    if net.get("rungs") and not has_graphics:
        body.append(text(MARGIN + 16, top_y + height - 10, str(net["rungs"][0]), size=11, fill=TEXT_MUTED))
    return body, width, height


def render_nwl_networks(pou: PouInfo, view_mode: str = "auto") -> list[dict[str, Any]]:
    """Return one standalone IEC 61131-3 SVG card dict per NWL network."""
    is_fbd = view_mode == "fbd" or (
        view_mode == "auto"
        and ((pou.language or "").upper() == "FBD" or str((pou.nwl or {}).get("mode") or "").lower() == "fbd")
    )
    if is_fbd:
        from .svg_fbd import render_fbd_networks

        return render_fbd_networks(pou)
    nets = list((pou.nwl or {}).get("network_details") or [])
    ids: Iterator[tuple[str, str]] = iter((nid, tg) for nid, tg, _ in iter_pou_nodes(pou) if tg.startswith("nwl."))
    wires = IdSequencer(pou.name)
    out: list[dict[str, Any]] = []
    for i, net in enumerate(nets):
        idx, title, commented = net.get("index", i + 1), str(net.get("title") or ""), bool(net.get("out_commented"))
        net_ids = {"contacts": [], "coils": [], "boxes": []} if commented else _net_ids(net, ids)
        elems, width, height = _render_network_body(net, net_ids, wires, 0.0)
        label = f"{pou.name} Rung {idx}" + (f" - {title}" if title else "")
        svg = svg_document(label, int(width), int(height), elems, css_class="logic-svg lad-svg")
        out.append({"index": idx, "title": title, "commented": commented, "svg": svg})
    return out


def render_nwl_svg(pou: PouInfo) -> str:
    """Render an NWL (LD/FBD) POU body as a combined ISA-101.01 SVG document."""
    nets = list((pou.nwl or {}).get("network_details") or [])
    ids: Iterator[tuple[str, str]] = iter((nid, tg) for nid, tg, _ in iter_pou_nodes(pou) if tg.startswith("nwl."))
    entries = [
        (i, net, {"contacts": [], "coils": [], "boxes": []} if bool(net.get("out_commented")) else _net_ids(net, ids))
        for i, net in enumerate(nets)
    ]
    probe_wires = IdSequencer(pou.name)
    widths = [_render_network_body(net, nids, probe_wires, 0.0)[1] for _, net, nids in entries]
    max_w = max([MIN_LAD_WIDTH, *widths])
    wires = IdSequencer(pou.name)
    mode = str((pou.nwl or {}).get("mode") or "?")
    body = section_label(MARGIN, 28, f"{pou.name} ({pou.language})", f"Mode: {mode} - {len(nets)} network(s)")
    cur_y = 52.0
    for i, net, nids in entries:
        title = str(net.get("title") or "")
        body.append(text(MARGIN, cur_y + 16, f"N{net.get('index', i + 1)}" + (f" - {title}" if title else ""), size=13))
        elems, _, height = _render_network_body(net, nids, wires, cur_y + 22, min_width=max_w)
        body.extend(elems)
        cur_y += height + 30
    return svg_document(f"{pou.name} NWL", int(max_w), int(cur_y + 16), body)
