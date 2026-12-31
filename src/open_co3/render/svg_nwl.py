"""Ladder / FBD network SVG rendering from ``ir`` NWL graph dicts.

The NWL decoders emit no coordinates, so this module synthesizes a
deterministic rung layout: a left power rail, series contacts, inline
FB/operator boxes with named pins, and coils at the rung end.  Every
element carries the simulator seams from :mod:`open_co3.ir.graphs`.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ..ir.graphs import IdSequencer, iter_pou_nodes
from ..ir.models import PouInfo
from .svg_common import (
    BOX_BG,
    BOX_HDR,
    COIL_MOD,
    MARGIN,
    STRUCTURE,
    TEXT_MUTED,
    clip,
    line,
    rect,
    section_label,
    sim_attrs,
    svg_document,
    text,
)

MIN_LAD_WIDTH = 920.0
RAIL_L = 32.0
BOX_HDR_H = 24
PIN_H = 20
CONTACT_STEP = 96.0
COIL_SPACING = 88.0
TAG_CLIP = 26

_COIL_MODS = {
    "SET": "S", "S": "S", "RESET": "R", "R": "R",
    "NEG": "/", "NOT": "/", "P": "P", "R_TRIG": "P", "N": "N", "F_TRIG": "N",
}


_CONTACT_MODS = {"P": "P", "R_TRIG": "P", "N": "N", "F_TRIG": "N"}
_Q_OUT_FBS = {"TON", "TOF", "TP", "CTU", "CTD", "R_TRIG", "F_TRIG"}
_Q1_OUT_FBS = {"SR", "RS"}


def _box_pins(rec: dict[str, Any]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Deduplicate EN/ENO so boxes never emit duplicate EN/ENO pin rows."""
    raw_in = list((rec.get("inputs") or {}).items())
    raw_out = list((rec.get("outputs") or {}).items())
    inputs = [(str(k), str(v or "")) for k, v in raw_in if str(k).upper() != "EN"]
    outputs = [(str(k), str(v or "")) for k, v in raw_out if str(k).upper() != "ENO"]
    en_op = next((str(v or "") for k, v in raw_in if str(k).upper() == "EN"), "")
    eno_op = next((str(v or "") for k, v in raw_out if str(k).upper() == "ENO"), "")
    if rec.get("en") or any(str(k).upper() == "EN" for k, _ in raw_in):
        inputs.insert(0, ("EN", en_op))
    if rec.get("eno") or any(str(k).upper() == "ENO" for k, _ in raw_out):
        outputs.insert(0, ("ENO", eno_op))
    if not outputs:
        bt = str(rec.get("box_type") or "").upper()
        if bt in _Q_OUT_FBS:
            outputs.append(("Q", ""))
        elif bt == "CTUD":
            outputs.append(("QU", ""))
        elif bt in _Q1_OUT_FBS:
            outputs.append(("Q1", ""))
    return inputs, outputs


def _skip_pin_operand(pin: str, operand: str) -> bool:
    """True when an EN/ENO operand should not be drawn as an external tag."""
    return pin.upper() in ("EN", "ENO") and (operand.upper() in ("", "RAIL") or "(" in operand)


def _operand_width(pins: list[tuple[str, str]]) -> float:
    """Horizontal clearance needed for external operand tags on one box side."""
    max_chars = max(
        (len(clip(op, TAG_CLIP)) for pin, op in pins if op and not _skip_pin_operand(pin, op)),
        default=0,
    )
    return max_chars * 6.4 + 26.0 if max_chars else 0.0


def _box_width(rec: dict[str, Any], inputs: list[tuple[str, str]], outputs: list[tuple[str, str]]) -> float:
    """Dynamic box width so long FB type names fit inside the shaded header."""
    box_type = str(rec.get("box_type") or "FB")
    max_in = max((len(p) for p, _ in inputs), default=0)
    max_out = max((len(p) for p, _ in outputs), default=0)
    return min(340.0, max(140.0, len(box_type) * 7.8 + 24.0, (max_in + max_out) * 6.5 + 32.0))


def _net_height(net: dict[str, Any]) -> int:
    """Vertical space for one network band (rails, boxes, annotations)."""
    boxes = list(net.get("fb_calls") or []) + list(net.get("operations") or [])
    has_graphics = bool(boxes or net.get("contacts") or net.get("coils"))
    max_pins = max((max(len(_box_pins(b)[0]), len(_box_pins(b)[1])) for b in boxes), default=0)
    below_ry = max(48, (max_pins - 1) * PIN_H + 34) if max_pins else 48
    height = 72 + below_ry
    if net.get("rungs") and not has_graphics:
        height += 20
    height += 16 * max(0, len(net.get("parallel_branches") or []) - 1)
    return height


def _segment(x0: float, y0: float, x1: float, y1: float, wid: str) -> str:
    """A rung wire segment with its deterministic ``data-sim-wire-id``."""
    return line(x0, y0, x1, y1, extra=sim_attrs(wire_id=wid))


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


def _box(
    bx: float, ry: float, box_w: float, rec: dict[str, Any], nid: str, tg: str,
    in0_wired: bool = True, out0_wired: bool = True, prev_nid: str = "rail",
) -> list[str]:
    """IEC 61131-3 FB/operator box with shaded header and external operand tags."""
    inputs, outputs = _box_pins(rec)
    rows = max(1, max(len(inputs), len(outputs)))
    bh = BOX_HDR_H + rows * PIN_H + 8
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


def _render_network_body(
    net: dict[str, Any],
    net_ids: dict[str, list[tuple[str, str, dict[str, Any]]]],
    wires: IdSequencer,
    top_y: float,
) -> tuple[list[str], float, int]:
    """Render one network rung (rails, contacts, boxes, right-aligned coils)."""
    height = _net_height(net)
    if net.get("out_commented"):
        return [text(MARGIN, top_y + 28, "network commented out", size=11, fill=TEXT_MUTED)], MIN_LAD_WIDTH, 52

    ry = top_y + 68.0
    body: list[str] = []
    prev_x, prev_nid = RAIL_L, "rail"
    prev_right_clear = RAIL_L + 12.0
    prev_label_right = RAIL_L + 8.0
    for nid, tg, rec in net_ids["contacts"]:
        half_w = max(34.0, len(clip(str(rec.get("operand") or ""), TAG_CLIP)) * 3.5 + 8.0)
        cx = max(prev_x + 56.0, prev_label_right + half_w)
        body.append(_segment(prev_x, ry, cx - 12, ry, wires.next_wire_id(prev_nid, nid)))
        body.extend(_contact(cx, ry, rec, nid, tg))
        prev_x, prev_nid = cx + 12, nid
        prev_label_right = cx + half_w
        prev_right_clear = max(prev_right_clear, prev_label_right + 6.0)
    for nid, tg, rec in net_ids["boxes"]:
        inputs, outputs = _box_pins(rec)
        box_w = _box_width(rec, inputs, outputs)
        in_for_width = inputs[1:] if (prev_nid != "rail" and inputs) else inputs
        left_w = _operand_width(in_for_width)
        right_w = _operand_width(outputs)
        bx = max(prev_x + 56.0, prev_right_clear + left_w)
        body.append(_segment(prev_x, ry, bx, ry, wires.next_wire_id(prev_nid, nid)))
        body.extend(_box(bx, ry, box_w, rec, nid, tg, in0_wired=True, out0_wired=True, prev_nid=prev_nid))
        prev_x, prev_nid = bx + box_w, nid
        prev_right_clear = bx + box_w + right_w
    n_coils = len(net_ids["coils"])
    if n_coils:
        min_first_coil = prev_right_clear + 44.0
        target_first_coil = MIN_LAD_WIDTH - 32.0 - 44.0 - (n_coils - 1) * COIL_SPACING
        first_coil_x = max(min_first_coil, target_first_coil)
        width = max(MIN_LAD_WIDTH, first_coil_x + (n_coils - 1) * COIL_SPACING + 76.0)
        rail_r = width - 32.0
        for idx, (nid, tg, rec) in enumerate(net_ids["coils"]):
            cx = first_coil_x + idx * COIL_SPACING
            body.append(_segment(prev_x, ry, cx - 14, ry, wires.next_wire_id(prev_nid, nid)))
            body.extend(_coil(cx, ry, rec, nid, tg))
            prev_x, prev_nid = cx + 14, nid
    else:
        width = max(MIN_LAD_WIDTH, prev_right_clear + 48.0, prev_x + 64.0)
        rail_r = width - 32.0
    body.append(_segment(prev_x, ry, rail_r, ry, wires.next_wire_id(prev_nid, "end")))
    rails = [
        line(RAIL_L, top_y + 8, RAIL_L, top_y + height - 8, sw=2.5),
        line(rail_r, top_y + 8, rail_r, top_y + height - 8, sw=2.5),
    ]
    body = rails + body
    has_graphics = bool(net_ids["contacts"] or net_ids["boxes"] or net_ids["coils"])
    branches = net.get("parallel_branches") or []
    for bi, br in enumerate(branches):
        joined = ", ".join(str(b) for b in (br.get("branches") or []))
        label = f"parallel: {br.get('input', '')} -> {joined}"
        body.append(
            text(MARGIN + 16, top_y + height - 14 - (len(branches) - 1 - bi) * 16, label, size=10, fill=TEXT_MUTED)
        )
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
    ids: Iterator[tuple[str, str]] = iter(
        (nid, tg) for nid, tg, _ in iter_pou_nodes(pou) if tg.startswith("nwl.")
    )
    wires = IdSequencer(pou.name)
    out: list[dict[str, Any]] = []
    for i, net in enumerate(nets):
        idx = net.get("index", i + 1)
        title = str(net.get("title") or "")
        commented = bool(net.get("out_commented"))
        net_ids = {"contacts": [], "coils": [], "boxes": []} if commented else _net_ids(net, ids)
        elems, width, height = _render_network_body(net, net_ids, wires, 0.0)
        label = f"{pou.name} Rung {idx}" + (f" - {title}" if title else "")
        svg = svg_document(label, int(width), int(height), elems, css_class="logic-svg lad-svg")
        out.append({"index": idx, "title": title, "commented": commented, "svg": svg})
    return out


def render_nwl_svg(pou: PouInfo) -> str:
    """Render an NWL (LD/FBD) POU body as a combined ISA-101.01 SVG document."""
    nets = list((pou.nwl or {}).get("network_details") or [])
    ids: Iterator[tuple[str, str]] = iter(
        (nid, tg) for nid, tg, _ in iter_pou_nodes(pou) if tg.startswith("nwl.")
    )
    wires = IdSequencer(pou.name)
    mode = str((pou.nwl or {}).get("mode") or "?")
    body = section_label(MARGIN, 28, f"{pou.name} ({pou.language})", f"Mode: {mode} - {len(nets)} network(s)")
    cur_y = 52.0
    max_w = MIN_LAD_WIDTH
    for i, net in enumerate(nets):
        title = str(net.get("title") or "")
        head = f"N{net.get('index', i + 1)}" + (f" - {title}" if title else "")
        body.append(text(MARGIN, cur_y + 16, head, size=13))
        commented = bool(net.get("out_commented"))
        net_ids = {"contacts": [], "coils": [], "boxes": []} if commented else _net_ids(net, ids)
        elems, width, height = _render_network_body(net, net_ids, wires, cur_y + 22)
        body.extend(elems)
        max_w = max(max_w, width)
        cur_y += height + 30
    return svg_document(f"{pou.name} NWL", int(max_w), int(cur_y + 16), body)
