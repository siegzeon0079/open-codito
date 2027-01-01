"""IEC 61131-3 FBD network SVG renderer & NWL-to-ST lowerer.

Follows design_guidelines.md Section 3 Rules 4-6:
- No power rails and no curved coils.
- Single contact wires directly to target (no 1-input ``&`` gate).
- ``>= 2`` contacts feed a sharp (``rx=0``) IEC ``&`` gate box.
- Negated contacts (``NC``/``NOT``) draw a tangent inversion bubble.
- Outputs render as single-body sharp ``44x28`` assignment boxes.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ..ir.graphs import IdSequencer, iter_pou_nodes
from ..ir.models import PouInfo
from .il_format import fbd_tree_to_st
from .svg_common import (
    BOX_BG,
    BOX_HDR,
    COIL_MOD,
    MARGIN,
    STRUCTURE,
    TEXT_DARK,
    TEXT_MUTED,
    clip,
    line,
    rect,
    section_label,
    sim_attrs,
    svg_document,
    text,
)
from .svg_fbd_layout import render_fbd_tree_network
from .svg_nwl_helpers import (
    _box_pins,
    _box_width,
    _branch_inputs,
    _condition_operand,
    _is_negated,
    _operand_width,
    _skip_pin_operand,
    _st_snippet_elements,
    _st_snippet_height,
    _svg_parts,
)

BOX_HDR_H = 24
PIN_H = 20
ASSIGN_W = 44.0
ASSIGN_H = 28.0
TAG_CLIP = 26
MIN_FBD_W = 680.0

_ASSIGN_OPS = {
    "SET": "S", "S": "S", "RESET": "R", "R": "R",
    "NEG": "/=", "NOT": "/=", "P": "P", "R_TRIG": "P", "N": "N", "F_TRIG": "N",
}


def _coerce_pou(pou: PouInfo | dict[str, Any]) -> PouInfo:
    """Accept both ``PouInfo`` and the dict produced by ``st_pou_to_flow_pou``."""
    if isinstance(pou, PouInfo):
        return pou
    if not isinstance(pou, dict):
        raise TypeError("render_fbd_svg expects PouInfo or dict")
    nwl = pou.get("nwl") if isinstance(pou.get("nwl"), dict) else {}
    if "network_details" not in nwl:
        nwl = {"network_details": pou.get("network_details") or []}
    return PouInfo(
        name=str(pou.get("name") or pou.get("pou_name") or "FBD"),
        pou_type=str(pou.get("pou_type") or "PROGRAM"),
        language=str(pou.get("language") or "FBD"),
        st_code=str(pou.get("st_code") or ""),
        nwl=nwl,
    )


def _bubble(cx: float, cy: float) -> str:
    """Crisp IEC 61131-3 inversion bubble tangent to a target input pin."""
    return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.5" fill="{BOX_BG}" stroke="{STRUCTURE}" stroke-width="1.5"/>'


def _net_ids(net: dict[str, Any], ids: Iterator[tuple[str, str]]) -> dict[str, list[tuple[str, str, dict[str, Any]]]]:
    """Consume node ids for one network in exact ``iter_pou_nodes`` order."""
    out: dict[str, list[tuple[str, str, dict[str, Any]]]] = {"contacts": [], "coils": [], "boxes": []}
    for key, items in (
        ("contacts", net.get("contacts") or []),
        ("coils", net.get("coils") or []),
        ("boxes", list(net.get("fb_calls") or []) + list(net.get("operations") or [])),
    ):
        for rec in items:
            nid, tg = next(ids)
            out[key].append((nid, tg, rec))
    return out


def _in0_chained(first: bool, has_contacts: bool, in0_op: str, prev_out_op: str) -> bool:
    """True when the rung legitimately feeds this box's input 0 with a wire.

    The first box chains from the contact rail only when contacts exist; a
    later box chains only when its input 0 has no independent operand of
    its own (empty, RAIL, or the previous box's output signal).
    """
    if first:
        return has_contacts
    return not in0_op or in0_op.upper() == "RAIL" or in0_op == prev_out_op


def _fbd_box(
    bx: float, ry: float, box_w: float, rec: dict[str, Any], nid: str, tg: str,
    in0_wired: bool = False, out0_wired: bool = False,
) -> list[str]:
    inputs, outputs = _box_pins(rec)
    rows = max(len(inputs), len(outputs), 1)
    by = ry - BOX_HDR_H - PIN_H / 2 - 2
    snippet_height = _st_snippet_height(rec)
    box_h = BOX_HDR_H + 6 + rows * PIN_H + snippet_height
    box_type = str(rec.get("box_type") or "FB")
    inst = str(rec.get("instance") or "")
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    if inst:
        out.append(text(bx + box_w / 2, by - 6, clip(inst, 28), size=10.5, fill=TEXT_MUTED, anchor="middle"))
    out.append(rect(bx, by, box_w, box_h, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.5))
    out.append(rect(bx, by, box_w, BOX_HDR_H, fill=BOX_HDR, stroke=STRUCTURE, rx=0, sw=1.0))
    out.append(line(bx, by + BOX_HDR_H, bx + box_w, by + BOX_HDR_H, stroke=STRUCTURE, sw=1.0))
    hdr_lbl = clip(box_type, max(8, int((box_w - 16) / 7.2)))
    out.append(text(bx + box_w / 2, by + 16, hdr_lbl, size=11.5, anchor="middle", extra=' font-weight="700"'))
    for i, (pin, op) in enumerate(inputs):
        py = by + BOX_HDR_H + 12 + i * PIN_H
        out.append(line(bx - 10, py, bx, py, stroke=STRUCTURE, sw=1.5))
        out.append(text(bx + 6, py + 4, clip(pin, 12), size=10.5, extra=' font-weight="500"'))
        if op and not _skip_pin_operand(pin, op) and not (in0_wired and i == 0):
            out.append(text(bx - 14, py + 4, clip(op, TAG_CLIP), size=10.5, anchor="end", extra=sim_attrs(tag=op)))
    for i, (pin, op) in enumerate(outputs):
        py = by + BOX_HDR_H + 12 + i * PIN_H
        out.append(line(bx + box_w, py, bx + box_w + 10, py, stroke=STRUCTURE, sw=1.5))
        out.append(text(bx + box_w - 6, py + 4, clip(pin, 12), size=10.5, anchor="end", extra=' font-weight="500"'))
        if op and not _skip_pin_operand(pin, op):
            oy = py - 6 if out0_wired and i == 0 else py + 4
            out.append(text(bx + box_w + 14, oy, clip(op, TAG_CLIP), size=10.5, extra=sim_attrs(tag=op)))
    out.extend(_st_snippet_elements(rec, bx + 8, by + BOX_HDR_H + rows * PIN_H + 2))
    out.append("</g>")
    return out


def _assign_box(bx: float, ry: float, rec: dict[str, Any], nid: str, tg: str) -> list[str]:
    """Single-body sharp rectangular IEC 61131-3 FBD output assignment box."""
    kind = str(rec.get("kind") or "OUT").upper()
    op_sym = _ASSIGN_OPS.get(kind, "=")
    operand = str(rec.get("operand") or "")
    by = ry - ASSIGN_H / 2
    sym_color = COIL_MOD if op_sym != "=" else TEXT_DARK
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    out.append(text(bx + ASSIGN_W / 2, by - 7, clip(operand, TAG_CLIP), size=11, anchor="middle",
                    extra=sim_attrs(tag=operand)))
    out.append(rect(bx, by, ASSIGN_W, ASSIGN_H, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.5))
    out.append(text(bx + ASSIGN_W / 2, ry + 5, op_sym, size=13, fill=sym_color, anchor="middle",
                    extra=' font-weight="700"'))
    out.append("</g>")
    return out


def render_fbd_network(
    net: dict[str, Any], ids: Iterator[tuple[str, str]], wires: IdSequencer, title: str
) -> dict[str, Any]:
    """Render one NWL network as a standalone IEC 61131-3 FBD SVG card dict."""
    commented = bool(net.get("out_commented"))
    if not commented and net.get("fbd_tree"):
        return render_fbd_tree_network(net, wires, title)
    net_ids = {"contacts": [], "coils": [], "boxes": []} if commented else _net_ids(net, ids)
    contacts = net_ids["contacts"]
    boxes = net_ids["boxes"]
    coils = net_ids["coils"]
    elems: list[str] = []
    branch_inputs = _branch_inputs(net) if not contacts and not boxes else []

    max_c_chars = max((len(clip(str(r.get("operand") or ""), TAG_CLIP)) for _, _, r in contacts), default=0)
    in_w = max(84.0, max_c_chars * 6.5 + 24.0) if contacts else 24.0
    branch_rows = len(branch_inputs)
    max_rows = max(
        len(contacts) if len(contacts) >= 2 else 1,
        branch_rows if branch_rows >= 2 else 1,
        max((max(len(_box_pins(r)[0]), len(_box_pins(r)[1])) for _, _, r in boxes), default=1),
    )
    row_count = max(len(contacts), branch_rows)
    ry = 60.0 if row_count < 2 else max(60.0, 38.0 + (row_count - 1) * PIN_H / 2 + 12.0)
    extra_body = max((_st_snippet_height(rec) for _, _, rec in boxes), default=0)
    height = max(132.0, ry + max(48.0, max_rows * PIN_H + 18.0) + extra_body)
    cur_x = 24.0
    prev_nid = "in"
    pending_neg = False

    if len(contacts) >= 2:
        gate_x = in_w + 16.0
        gate_w = 46.0
        gate_top = ry - (len(contacts) * PIN_H + 16.0) / 2
        gate_h = len(contacts) * PIN_H + 16.0
        elems.append(rect(gate_x, gate_top, gate_w, gate_h, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.5))
        elems.append(text(gate_x + gate_w / 2, gate_top + 16, "&", size=13, anchor="middle",
                          extra=' font-weight="700"'))
        for i, (nid, tg, rec) in enumerate(contacts):
            py = gate_top + 14 + i * PIN_H
            op = str(rec.get("operand") or "")
            neg = _is_negated(rec)
            end_x = gate_x - 4.0 if neg else gate_x
            elems.append(f"<g{sim_attrs(node_id=nid, tag=tg)}>")
            elems.append(line(gate_x - 24.0, py, end_x, py, stroke=STRUCTURE, sw=1.5,
                              extra=sim_attrs(wire_id=wires.next_wire_id(prev_nid, nid))))
            if neg:
                elems.append(_bubble(gate_x - 3.5, py))
            elems.append(text(gate_x - 28.0, py + 4, clip(op, TAG_CLIP), size=10.5, anchor="end",
                              extra=sim_attrs(tag=op)))
            elems.append("</g>")
        cur_x = gate_x + gate_w
        prev_nid = "and"
    elif len(contacts) == 1:
        nid, tg, rec = contacts[0]
        op = str(rec.get("operand") or "")
        pending_neg = _is_negated(rec)
        elems.append(f"<g{sim_attrs(node_id=nid, tag=tg)}>")
        elems.append(text(in_w, ry + 4, clip(op, TAG_CLIP), size=11, anchor="end", extra=sim_attrs(tag=op)))
        elems.append("</g>")
        cur_x = in_w + 8.0
        prev_nid = nid

    if branch_inputs:
        input_width = max(len(clip(_condition_operand(value)[0], TAG_CLIP)) for _, value in branch_inputs)
        gate_x = max(132.0, input_width * 6.5 + 52.0)
        gate_w = 48.0
        gate_h = len(branch_inputs) * PIN_H + 16.0
        gate_top = ry - gate_h / 2
        gate_mode = next((mode for mode, _ in branch_inputs if mode), "OR")
        elems.append(rect(gate_x, gate_top, gate_w, gate_h, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.5))
        elems.append(text(gate_x + gate_w / 2, gate_top + 16, ">=1" if gate_mode == "OR" else "&", size=13,
                          anchor="middle", extra=' font-weight="700"'))
        for i, (_, value) in enumerate(branch_inputs):
            py = gate_top + 14 + i * PIN_H
            operand, negated = _condition_operand(value)
            end_x = gate_x - 4.0 if negated else gate_x
            src = f"branch{i + 1}"
            elems.append(line(gate_x - 24.0, py, end_x, py, stroke=STRUCTURE, sw=1.5,
                              extra=sim_attrs(wire_id=wires.next_wire_id(src, "gate"))))
            if negated:
                elems.append(_bubble(gate_x - 3.5, py))
            elems.append(text(gate_x - 28.0, py + 4, clip(operand, TAG_CLIP), size=10.5, anchor="end",
                              extra=sim_attrs(tag=operand)))
        cur_x = gate_x + gate_w
        prev_nid = "gate"

    clear_x = cur_x
    prev_out_op = ""
    for bi, (nid, tg, rec) in enumerate(boxes):
        inputs, outputs = _box_pins(rec)
        box_w = _box_width(rec, inputs, outputs)
        in0_op = inputs[0][1] if inputs else ""
        out_op = outputs[0][1] if outputs else ""
        if _in0_chained(bi == 0, len(contacts) >= 1, in0_op, prev_out_op):
            in0_wired = True
            bx = max(cur_x + 36.0, clear_x + _operand_width(inputs[1:]))
            wire_end = bx - 4.0 if pending_neg else bx
            elems.append(line(cur_x, ry, wire_end, ry, stroke=STRUCTURE, sw=1.5,
                              extra=sim_attrs(wire_id=wires.next_wire_id(prev_nid, nid))))
            if pending_neg:
                elems.append(_bubble(bx - 3.5, ry))
                pending_neg = False
        else:
            in0_wired = False
            bx = max(cur_x + 48.0, clear_x + _operand_width(inputs) + 24.0)
        if bi + 1 < len(boxes):
            nxt_inputs, _ = _box_pins(boxes[bi + 1][2])
            nxt_in0 = nxt_inputs[0][1] if nxt_inputs else ""
            out0_wired = _in0_chained(False, False, nxt_in0, out_op)
        else:
            out0_wired = bool(coils)
        elems.extend(_fbd_box(bx, ry, box_w, rec, nid, tg, in0_wired=in0_wired, out0_wired=out0_wired))
        cur_x, prev_nid = bx + box_w, nid
        clear_x = cur_x + _operand_width(outputs)
        prev_out_op = out_op

    for nid, tg, rec in coils:
        if prev_nid == "in" and not contacts and not boxes and not branch_inputs:
            condition = str(rec.get("condition") or "").strip()
            operand, pending_neg = _condition_operand(condition)
            if operand:
                elems.append(text(cur_x, ry + 4, clip(operand, TAG_CLIP), size=11,
                                  extra=sim_attrs(tag=operand)))
                cur_x += max(72.0, len(clip(operand, TAG_CLIP)) * 6.5 + 10.0)
                clear_x = cur_x
                prev_nid = "condition"
        ax = max(cur_x + 40.0, clear_x + 28.0)
        wire_end = ax - 4.0 if pending_neg else ax
        elems.append(line(cur_x, ry, wire_end, ry, stroke=STRUCTURE, sw=1.5,
                          extra=sim_attrs(wire_id=wires.next_wire_id(prev_nid, nid))))
        if pending_neg:
            elems.append(_bubble(ax - 3.5, ry))
            pending_neg = False
        elems.extend(_assign_box(ax, ry, rec, nid, tg))
        cur_x, prev_nid = ax + ASSIGN_W, nid
        clear_x = cur_x + 20.0

    width = max(MIN_FBD_W, clear_x + 32.0)
    idx = net.get("index", 1)
    svg = svg_document(title or f"FBD Network {idx}", int(width), int(height), elems, css_class="logic-svg fbd-svg")
    return {"index": idx, "title": str(net.get("title") or ""), "commented": commented, "svg": svg}


def render_fbd_networks(pou: PouInfo | dict[str, Any]) -> list[dict[str, Any]]:
    """Return one standalone IEC 61131-3 FBD SVG card dict per NWL network."""
    pou = _coerce_pou(pou)
    nets = list((pou.nwl or {}).get("network_details") or [])
    ids = iter((nid, tg) for nid, tg, _ in iter_pou_nodes(pou) if tg.startswith("nwl."))
    wires = IdSequencer(pou.name)
    out: list[dict[str, Any]] = []
    for i, net in enumerate(nets):
        idx = net.get("index", i + 1)
        t = str(net.get("title") or "")
        label = f"{pou.name} Network {idx}" + (f" - {t}" if t else "")
        out.append(render_fbd_network(net, ids, wires, label))
    return out


def render_fbd_svg(pou: PouInfo | dict[str, Any]) -> str:
    """Render all FBD networks into one full-POU SVG document."""
    pou = _coerce_pou(pou)
    cards = render_fbd_networks(pou)
    body = section_label(MARGIN, 28, f"{pou.name} (FBD)", f"Mode: FBD - {len(cards)} network(s)")
    cur_y = 52.0
    max_w = MIN_FBD_W
    for card in cards:
        heading = f"N{card['index']}" + (f" - {card['title']}" if card["title"] else "")
        body.append(text(MARGIN, cur_y + 16, heading, size=13))
        width, height, fragment = _svg_parts(card["svg"])
        body.append(f'<g transform="translate(0 {cur_y + 22:.0f})">{fragment}</g>')
        max_w = max(max_w, width)
        cur_y += height + 30
    return svg_document(f"{pou.name} FBD", int(max_w), int(cur_y + 16), body, css_class="logic-svg fbd-svg")


def nwl_to_st(pou: PouInfo | dict[str, Any]) -> str:
    """Lower NWL networks into readable IEC 61131-3 Structured Text."""
    pou = _coerce_pou(pou)
    nets = list((pou.nwl or {}).get("network_details") or [])
    lines: list[str] = []
    for i, net in enumerate(nets):
        if isinstance(net, dict) and net.get("fbd_tree"):
            chunk = fbd_tree_to_st({"network_details": [net]})
            if chunk:
                lines.extend(chunk.splitlines())
            lines.append("")
            continue
        idx = net.get("index", i + 1)
        title = str(net.get("title") or "")
        lines.append(f"(* Network {idx}" + (f": {title}" if title else "") + " *)")
        if net.get("out_commented"):
            lines.append("(* commented out *)")
            continue
        terms = [
            f"NOT {c.get('operand', '')}" if _is_negated(c) else str(c.get("operand") or "")
            for c in (net.get("contacts") or []) if c.get("operand")
        ]
        expr = " AND ".join(terms) if terms else "TRUE"
        for box in list(net.get("fb_calls") or []) + list(net.get("operations") or []):
            name = str(box.get("instance") or box.get("box_type") or "FB")
            args = [f"{k} := {v}" for k, v in (box.get("inputs") or {}).items() if v]
            lines.append(f"{name}({', '.join(args)});")
        for coil in net.get("coils") or []:
            op = str(coil.get("operand") or "")
            kind = str(coil.get("kind") or "OUT").upper()
            if not op:
                continue
            if kind in ("SET", "S"):
                lines.append(f"IF {expr} THEN {op} := TRUE; END_IF;")
            elif kind in ("RESET", "R"):
                lines.append(f"IF {expr} THEN {op} := FALSE; END_IF;")
            elif kind in ("NEG", "NOT"):
                lines.append(f"{op} := NOT ({expr});")
            else:
                lines.append(f"{op} := {expr};")
        lines.append("")
    return "\n".join(lines).rstrip()
