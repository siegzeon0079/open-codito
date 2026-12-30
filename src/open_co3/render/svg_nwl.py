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
    MARGIN,
    STRUCTURE,
    TEXT_MUTED,
    line,
    rect,
    section_label,
    sim_attrs,
    svg_document,
    text,
)

RAIL_X = 40.0
CELL_W = 96.0
BOX_W = 150.0
PIN_H = 16
BOX_TOP = 30


def _net_height(net: dict[str, Any]) -> int:
    """Vertical space for one network band (title, rung, boxes, annotations)."""
    boxes = list(net.get("fb_calls") or []) + list(net.get("operations") or [])
    pins = max((max(len(b.get("inputs") or {}), len(b.get("outputs") or {})) for b in boxes), default=0)
    height = 92 + PIN_H * pins
    if net.get("rungs"):
        height += 20
    height += 18 * len(net.get("parallel_branches") or [])
    return height


def _segment(x0: float, y0: float, x1: float, y1: float, wid: str) -> str:
    """A rung wire segment with its deterministic ``data-sim-wire-id``."""
    return line(x0, y0, x1, y1, extra=sim_attrs(wire_id=wid))


def _contact(cx: float, ry: float, rec: dict[str, Any], nid: str, tg: str) -> list[str]:
    """One contact symbol (NO plain bars, NC with a diagonal slash)."""
    kind = str(rec.get("kind") or "NO").upper()
    operand = str(rec.get("operand") or "")
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    out.append(line(cx - 12, ry - 14, cx - 12, ry + 14))
    out.append(line(cx + 12, ry - 14, cx + 12, ry + 14))
    if kind in ("NC", "NOT"):
        out.append(line(cx - 12, ry + 12, cx + 12, ry - 12))
    out.append(text(cx, ry - 22, operand, size=11, anchor="middle", extra=sim_attrs(tag=operand)))
    out.append("</g>")
    return out


def _coil(cx: float, ry: float, rec: dict[str, Any], nid: str, tg: str) -> list[str]:
    """One coil symbol (twin arcs, kind letter for SET/RESET/edge coils)."""
    kind = str(rec.get("kind") or "OUT").upper()
    operand = str(rec.get("operand") or "")
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    arc = f'fill="none" stroke="{STRUCTURE}" stroke-width="1.5"'
    out.append(f'<path d="M {cx - 10:.0f} {ry - 14:.0f} q 14 14 0 28" {arc}/>')
    out.append(f'<path d="M {cx + 10:.0f} {ry - 14:.0f} q -14 14 0 28" {arc}/>')
    if kind != "OUT":
        out.append(text(cx, ry + 30, kind, size=10, fill=TEXT_MUTED, anchor="middle"))
    out.append(text(cx, ry - 22, operand, size=11, anchor="middle", extra=sim_attrs(tag=operand)))
    out.append("</g>")
    return out


def _box(bx: float, ry: float, rec: dict[str, Any], nid: str, tg: str) -> list[str]:
    """An inline FB/operator box with named input/output pin rows."""
    inputs = list((rec.get("inputs") or {}).items())
    outputs = list((rec.get("outputs") or {}).items())
    if rec.get("en"):
        inputs.insert(0, ("EN", ""))
    if rec.get("eno"):
        outputs.insert(0, ("ENO", ""))
    bh = BOX_TOP + PIN_H * max(len(inputs), len(outputs))
    by = ry - bh / 2
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    out.append(rect(bx, by, BOX_W, bh, rx=3))
    out.append(text(bx + BOX_W / 2, by + 17, rec.get("box_type") or "FB", size=12, anchor="middle"))
    if rec.get("instance"):
        out.append(text(bx + BOX_W / 2, by + 30, rec.get("instance"), size=10, fill=TEXT_MUTED, anchor="middle"))
    for i, (pin, operand) in enumerate(inputs):
        py = by + BOX_TOP + 10 + i * PIN_H
        out.append(line(bx, py, bx - 6, py))
        label = f"{pin}={operand}" if operand else str(pin)
        out.append(text(bx + 8, py + 4, label, size=10, extra=sim_attrs(tag=operand) if operand else ""))
    for i, (pin, _operand) in enumerate(outputs):
        py = by + BOX_TOP + 10 + i * PIN_H
        out.append(line(bx + BOX_W, py, bx + BOX_W + 6, py))
        out.append(text(bx + BOX_W - 8, py + 4, pin, size=10, anchor="end"))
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


def render_nwl_svg(pou: PouInfo) -> str:
    """Render an NWL (LD/FBD) POU body as an ISA-101.01 SVG document."""
    nets = list((pou.nwl or {}).get("network_details") or [])
    ids: Iterator[tuple[str, str]] = iter(
        (nid, tg) for nid, tg, _ in iter_pou_nodes(pou) if tg.startswith("nwl.")
    )
    wires = IdSequencer(pou.name)
    mode = str((pou.nwl or {}).get("mode") or "?")
    body = section_label(MARGIN, 28, f"{pou.name} ({pou.language})", f"Mode: {mode} - {len(nets)} network(s)")
    cur_y = 48
    max_x = 640.0
    for net in nets:
        height = _net_height(net)
        title = str(net.get("title") or "")
        head = f"N{net.get('index', '?')}" + (f" - {title}" if title else "")
        body.append(text(MARGIN, cur_y + 16, head, size=13))
        if net.get("out_commented"):
            body.append(text(MARGIN, cur_y + 34, "network commented out", size=11, fill=TEXT_MUTED))
            cur_y += height
            continue
        net_ids = _net_ids(net, ids)
        ry = float(cur_y + 52)
        body.append(line(RAIL_X, ry - 12, RAIL_X, cur_y + height - 18, sw=3))
        prev_x, prev_nid = RAIL_X, "rail"
        for nid, tg, rec in net_ids["contacts"]:
            cx = prev_x + 60
            body.append(_segment(prev_x, ry, cx - 16, ry, wires.next_wire_id(prev_nid, nid)))
            body.extend(_contact(cx, ry, rec, nid, tg))
            prev_x, prev_nid = cx + 16, nid
        for nid, tg, rec in net_ids["boxes"]:
            bx = prev_x + 56
            body.append(_segment(prev_x, ry, bx, ry, wires.next_wire_id(prev_nid, nid)))
            body.extend(_box(bx, ry, rec, nid, tg))
            prev_x, prev_nid = bx + BOX_W, nid
        for nid, tg, rec in net_ids["coils"]:
            cx = prev_x + 60
            body.append(_segment(prev_x, ry, cx - 18, ry, wires.next_wire_id(prev_nid, nid)))
            body.extend(_coil(cx, ry, rec, nid, tg))
            prev_x, prev_nid = cx + 18, nid
        body.append(_segment(prev_x, ry, prev_x + 40, ry, wires.next_wire_id(prev_nid, "end")))
        max_x = max(max_x, prev_x + 60)
        for br in net.get("parallel_branches") or []:
            joined = ", ".join(str(b) for b in (br.get("branches") or []))
            label = f"parallel: {br.get('input', '')} -> {joined}"
            body.append(text(MARGIN, cur_y + height - 30, label, size=10, fill=TEXT_MUTED))
        if net.get("rungs"):
            body.append(text(MARGIN, cur_y + height - 8, net["rungs"][0], size=11, fill=TEXT_MUTED))
        cur_y += height
    return svg_document(f"{pou.name} NWL", int(max_x), int(cur_y + 20), body)
