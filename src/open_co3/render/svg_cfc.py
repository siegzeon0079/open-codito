"""CFC sheet SVG rendering from ``ir`` CFC graph dicts (positioned elements).

Blocks and in/out variables are placed at their decoded sheet positions
(scaled to fit); wires route orthogonally from source pin to destination
pin.  Wire ids are the deterministic ``wire_id`` seams emitted by the
CFC decoders, so the Day-1 simulator can address them directly.
"""

from __future__ import annotations

from typing import Any

from ..ir.graphs import IdSequencer, iter_pou_nodes
from ..ir.graphs import tag as make_tag
from ..ir.models import PouInfo
from .svg_common import (
    ACTIVE_BLUE,
    ACTIVE_TEAL,
    MARGIN,
    PAD,
    STRUCTURE,
    STRUCTURE_LIGHT,
    TEXT_MUTED,
    line,
    polyline,
    rect,
    section_label,
    sim_attrs,
    svg_document,
    text,
)

VAR_W = 130.0
VAR_H = 26.0
BLOCK_W = 160.0
PIN_TOP = 34
PIN_H = 16
SCALE = 6.0
MAX_SHEET_W = 1800.0
MAX_SHEET_H = 1200.0


def _block_h(rec: dict[str, Any]) -> float:
    pins = max(len(rec.get("inputs") or []), len(rec.get("outputs") or []), 1)
    return PIN_TOP + PIN_H * pins


def _element(kind: str, rec: dict[str, Any], w: float, h: float) -> dict[str, Any]:
    return {
        "kind": kind,
        "pos": rec.get("pos") or (0, 0),
        "w": w,
        "h": h,
        "label": str(rec.get("expression") or rec.get("typeName") or ""),
        "sub": str(rec.get("instanceName") or ""),
        "inputs": list(rec.get("inputs") or []),
        "outputs": list(rec.get("outputs") or []),
        "sx": 0.0,
        "sy": 0.0,
    }


def _pin_point(el: dict[str, Any], pin: Any, *, out: bool) -> tuple[float, float]:
    """Screen coordinate of an element pin (falls back to the first pin row)."""
    if el["kind"] == "block":
        names = el["outputs"] if out else el["inputs"]
        try:
            i = names.index(pin)
        except (ValueError, TypeError):
            i = 0
        py = el["sy"] + PIN_TOP + 10 + i * PIN_H
        return (el["sx"] + el["w"], py) if out else (el["sx"], py)
    if el["kind"] == "in" and out:
        return el["sx"] + el["w"], el["sy"] + el["h"] / 2
    if el["kind"] == "out" and not out:
        return el["sx"], el["sy"] + el["h"] / 2
    return el["sx"] + el["w"] / 2, el["sy"] + el["h"] / 2


def render_cfc_svg(pou: PouInfo) -> str:
    """Render a CFC POU body as an ISA-101.01 SVG document."""
    cfc = pou.cfc or {}
    blocks = list(cfc.get("blocks") or [])
    in_vars = list(cfc.get("inVariables") or [])
    out_vars = list(cfc.get("outVariables") or [])
    wires = list(cfc.get("wires") or [])

    els: dict[str, dict[str, Any]] = {}
    for rec in in_vars:
        els[str(rec.get("localId"))] = _element("in", rec, VAR_W, VAR_H)
    for rec in out_vars:
        els[str(rec.get("localId"))] = _element("out", rec, VAR_W, VAR_H)
    for rec in blocks:
        els[str(rec.get("localId"))] = _element("block", rec, BLOCK_W, _block_h(rec))

    raw_x = max((e["pos"][0] for e in els.values()), default=0)
    raw_y = max((e["pos"][1] for e in els.values()), default=0)
    scale = min(SCALE, MAX_SHEET_W / max(raw_x, 1), MAX_SHEET_H / max(raw_y, 1))
    for e in els.values():
        e["sx"] = PAD + e["pos"][0] * scale
        e["sy"] = PAD + e["pos"][1] * scale
    sheet_w = int(max((e["sx"] + e["w"] for e in els.values()), default=640.0) + PAD)
    sheet_h = int(max((e["sy"] + e["h"] for e in els.values()), default=240.0) + PAD)

    body = section_label(MARGIN, 22, f"{pou.name} ({pou.language})", "CFC sheet")
    vseq = IdSequencer(pou.name)

    for lid in sorted(els):
        e = els[lid]
        if e["kind"] == "in":
            nid = vseq.next_node_id("cfc.invar")
            tg = make_tag("cfc", "invar", e["label"])
            stroke = ACTIVE_TEAL
        elif e["kind"] == "out":
            nid = vseq.next_node_id("cfc.outvar")
            tg = make_tag("cfc", "outvar", e["label"])
            stroke = ACTIVE_BLUE
        else:
            continue
        body.append(f"<g{sim_attrs(node_id=nid, tag=tg)}>")
        body.append(rect(e["sx"], e["sy"], e["w"], e["h"], stroke=stroke, rx=6))
        body.append(text(e["sx"] + 8, e["sy"] + 17, e["label"], size=11, extra=sim_attrs(tag=e["label"])))
        body.append("</g>")

    block_ids = iter((nid, tg) for nid, tg, _ in iter_pou_nodes(pou) if tg.startswith("cfc."))
    for rec in blocks:
        e = els[str(rec.get("localId"))]
        nid, tg = next(block_ids)
        body.append(f"<g{sim_attrs(node_id=nid, tag=tg)}>")
        body.append(rect(e["sx"], e["sy"], e["w"], e["h"], rx=4))
        body.append(text(e["sx"] + 8, e["sy"] + 15, e["label"] or "BLOCK", size=12))
        if e["sub"]:
            body.append(text(e["sx"] + 8, e["sy"] + 27, e["sub"], size=10, fill=TEXT_MUTED))
        for i, pin in enumerate(e["inputs"]):
            py = e["sy"] + PIN_TOP + 10 + i * PIN_H
            body.append(line(e["sx"], py, e["sx"] - 6, py))
            body.append(text(e["sx"] + 8, py + 4, pin, size=10))
        for i, pin in enumerate(e["outputs"]):
            py = e["sy"] + PIN_TOP + 10 + i * PIN_H
            body.append(line(e["sx"] + e["w"], py, e["sx"] + e["w"] + 6, py))
            body.append(text(e["sx"] + e["w"] - 8, py + 4, pin, size=10, anchor="end"))
        body.append("</g>")

    for w in wires:
        src = els.get(str(w.get("from_id")))
        dst = els.get(str(w.get("to_id")))
        if src is None or dst is None:
            continue
        x1, y1 = _pin_point(src, w.get("from_pin"), out=True)
        x2, y2 = _pin_point(dst, w.get("to_pin"), out=False)
        mx = (x1 + x2) / 2
        wid = str(w.get("wire_id") or "")
        pts = [(x1, y1), (mx, y1), (mx, y2), (x2, y2)]
        body.append(polyline(pts, stroke=STRUCTURE, extra=sim_attrs(wire_id=wid)))

    for i, comment in enumerate(cfc.get("comments") or []):
        body.append(text(MARGIN, sheet_h - 12 - i * 14, comment, size=10, fill=STRUCTURE_LIGHT))
    return svg_document(f"{pou.name} CFC", sheet_w, sheet_h, body)
