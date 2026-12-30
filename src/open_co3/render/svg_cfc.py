"""CFC sheet SVG rendering from ``ir`` CFC graph dicts (positioned elements).

Blocks and in/out variables are placed on a normalized CODESYS grid (or
scaled pixel coordinates for PLCopen XML); wires are rendered behind
opaque IEC 61131-3 boxes with orthogonal pin-stub routing.  Wire and
node ids are the deterministic seams emitted by the CFC decoders.
"""

from __future__ import annotations

from typing import Any

from ..ir.graphs import IdSequencer, iter_pou_nodes
from ..ir.graphs import tag as make_tag
from ..ir.models import PouInfo
from .svg_common import (
    BOX_BG,
    BOX_HDR,
    MARGIN,
    STRUCTURE,
    TEXT_MUTED,
    clip,
    line,
    polyline,
    rect,
    section_label,
    sim_attrs,
    svg_document,
    text,
)

VAR_H = 22.0
HDR_H = 22.0
PIN_H = 16.0
PIN_TOP = HDR_H + 4.0
STUB = 12.0
GRID_SCALE_X = 22.0
GRID_SCALE_Y = 22.0
GRID_THRESHOLD = 250.0
LEFT_OFFSET = 32.0
TOP_OFFSET = 58.0
MAX_SHEET_W = 3600.0
MAX_SHEET_H = 2600.0


def _var_w(label: str) -> float:
    return max(84.0, min(156.0, len(label) * 7.2 + 18.0))


def _block_w(type_name: str, inputs: list[Any], outputs: list[Any]) -> float:
    max_in = max((len(str(p)) for p in inputs), default=0)
    max_out = max((len(str(p)) for p in outputs), default=0)
    needed = max(len(type_name) * 7.6 + 22.0, (max_in + max_out) * 6.4 + 28.0)
    return max(116.0, min(220.0, needed))


def _block_h(inputs: list[Any], outputs: list[Any]) -> float:
    pins = max(len(inputs), len(outputs), 1)
    return HDR_H + 8.0 + PIN_H * pins


def _element(kind: str, rec: dict[str, Any], w: float, h: float) -> dict[str, Any]:
    pos = rec.get("pos") or (0, 0)
    return {
        "kind": kind,
        "pos": (float(pos[0]), float(pos[1])),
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
        py = el["sy"] + PIN_TOP + PIN_H / 2 + i * PIN_H
        return (el["sx"] + el["w"], py) if out else (el["sx"], py)
    if el["kind"] == "in" and out:
        return el["sx"] + el["w"], el["sy"] + el["h"] / 2
    if el["kind"] == "out" and not out:
        return el["sx"], el["sy"] + el["h"] / 2
    return el["sx"] + el["w"] / 2, el["sy"] + el["h"] / 2


def _wire_points(
    src: dict[str, Any], dst: dict[str, Any], x1: float, y1: float, x2: float, y2: float
) -> list[tuple[float, float]]:
    if x2 > x1 + 2 * STUB:
        mx = (x1 + x2) / 2
        return [(x1, y1), (x1 + STUB, y1), (mx, y1), (mx, y2), (x2 - STUB, y2), (x2, y2)]
    y_mid = max(src["sy"] + src["h"], dst["sy"] + dst["h"]) + 16.0
    return [(x1, y1), (x1 + STUB, y1), (x1 + STUB, y_mid), (x2 - STUB, y_mid), (x2 - STUB, y2), (x2, y2)]


def render_cfc_svg(pou: PouInfo) -> str:
    """Render a CFC POU body as an ISA-101.01 SVG document."""
    cfc = pou.cfc or {}
    blocks = list(cfc.get("blocks") or [])
    in_vars = list(cfc.get("inVariables") or [])
    out_vars = list(cfc.get("outVariables") or [])
    wires = list(cfc.get("wires") or [])
    comments = list(cfc.get("comments") or [])

    els: dict[str, dict[str, Any]] = {}
    for rec in in_vars:
        lbl = str(rec.get("expression") or "")
        els[str(rec.get("localId"))] = _element("in", rec, _var_w(lbl), VAR_H)
    for rec in out_vars:
        lbl = str(rec.get("expression") or "")
        els[str(rec.get("localId"))] = _element("out", rec, _var_w(lbl), VAR_H)
    for rec in blocks:
        inputs = list(rec.get("inputs") or [])
        outputs = list(rec.get("outputs") or [])
        lbl = str(rec.get("typeName") or "")
        els[str(rec.get("localId"))] = _element("block", rec, _block_w(lbl, inputs, outputs), _block_h(inputs, outputs))

    if els:
        min_x = min(e["pos"][0] for e in els.values())
        min_y = min(e["pos"][1] for e in els.values())
        max_x = max(e["pos"][0] for e in els.values())
        max_y = max(e["pos"][1] for e in els.values())
        if max(max_x, max_y) <= GRID_THRESHOLD:
            scale_x, scale_y = GRID_SCALE_X, GRID_SCALE_Y
        else:
            span_x = max(max_x - min_x, 1.0)
            span_y = max(max_y - min_y, 1.0)
            scale = min(1.0, MAX_SHEET_W / span_x, MAX_SHEET_H / span_y)
            scale_x = scale_y = scale
        for e in els.values():
            e["sx"] = LEFT_OFFSET + (e["pos"][0] - min_x) * scale_x
            e["sy"] = TOP_OFFSET + (e["pos"][1] - min_y) * scale_y

    max_right = max((e["sx"] + e["w"] for e in els.values()), default=640.0)
    max_bottom = max((e["sy"] + e["h"] for e in els.values()), default=180.0)
    sheet_w = int(max(640.0, max_right + LEFT_OFFSET))
    comments_h = len(comments) * 16.0 + (24.0 if comments else 0.0)
    sheet_h = int(max(180.0, max_bottom + comments_h + MARGIN))

    body = section_label(MARGIN, 22, f"{pou.name} ({pou.language})", "CFC sheet")

    # Render wires first so orthogonal routes stay cleanly behind opaque boxes.
    fanout_counts: dict[tuple[float, float], int] = {}
    wire_items: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], float, float, float, float]] = []
    for w in wires:
        src = els.get(str(w.get("from_id")))
        dst = els.get(str(w.get("to_id")))
        if src is None or dst is None:
            continue
        x1, y1 = _pin_point(src, w.get("from_pin"), out=True)
        x2, y2 = _pin_point(dst, w.get("to_pin"), out=False)
        key = (round(x1, 1), round(y1, 1))
        fanout_counts[key] = fanout_counts.get(key, 0) + 1
        wire_items.append((w, src, dst, x1, y1, x2, y2))

    for w, src, dst, x1, y1, x2, y2 in wire_items:
        pts = _wire_points(src, dst, x1, y1, x2, y2)
        wid = str(w.get("wire_id") or "")
        body.append(polyline(pts, stroke=STRUCTURE, sw=1.4, extra=sim_attrs(wire_id=wid)))

    for (x1, y1), count in fanout_counts.items():
        if count >= 2:
            jx = x1 + STUB
            body.append(
                f'<circle cx="{jx:.1f}" cy="{y1:.1f}" r="2.5" '
                f'fill="var(--svg-wire, #475569)" class="wire-junction"/>'
            )

    vseq = IdSequencer(pou.name)
    for lid in sorted(els):
        e = els[lid]
        if e["kind"] == "in":
            nid = vseq.next_node_id("cfc.invar")
            tg = make_tag("cfc", "invar", e["label"])
        elif e["kind"] == "out":
            nid = vseq.next_node_id("cfc.outvar")
            tg = make_tag("cfc", "outvar", e["label"])
        else:
            continue
        lbl = clip(e["label"], 22)
        body.append(f"<g{sim_attrs(node_id=nid, tag=tg)}>")
        body.append(rect(e["sx"], e["sy"], e["w"], e["h"], fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.5))
        body.append(text(e["sx"] + 8, e["sy"] + 15, lbl, size=11, extra=sim_attrs(tag=e["label"])))
        body.append("</g>")

    block_ids = iter((nid, tg) for nid, tg, _ in iter_pou_nodes(pou) if tg.startswith("cfc."))
    for rec in blocks:
        e = els[str(rec.get("localId"))]
        nid, tg = next(block_ids)
        sx, sy, w, h = e["sx"], e["sy"], e["w"], e["h"]
        hdr_lbl = clip(e["label"] or "BLOCK", max(8, int((w - 14) / 7.2)))
        body.append(f"<g{sim_attrs(node_id=nid, tag=tg)}>")
        if e["sub"]:
            body.append(
                text(sx + w / 2, sy - 5, e["sub"], size=10, fill=TEXT_MUTED, anchor="middle")
            )
        body.append(rect(sx, sy, w, h, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.5))
        body.append(rect(sx, sy, w, HDR_H, fill=BOX_HDR, stroke=STRUCTURE, rx=0, sw=1.0))
        body.append(line(sx, sy + HDR_H, sx + w, sy + HDR_H, stroke=STRUCTURE, sw=1.0))
        body.append(
            text(sx + w / 2, sy + 15, hdr_lbl, size=11.5, anchor="middle", extra=' font-weight="700"')
        )
        for i, pin in enumerate(e["inputs"]):
            py = sy + PIN_TOP + PIN_H / 2 + i * PIN_H
            body.append(line(sx, py, sx - 6, py, stroke=STRUCTURE, sw=1.2))
            body.append(text(sx + 6, py + 4, pin, size=10))
        for i, pin in enumerate(e["outputs"]):
            py = sy + PIN_TOP + PIN_H / 2 + i * PIN_H
            body.append(line(sx + w, py, sx + w + 6, py, stroke=STRUCTURE, sw=1.2))
            body.append(text(sx + w - 6, py + 4, pin, size=10, anchor="end"))
        body.append("</g>")

    for i, comment in enumerate(comments):
        body.append(text(LEFT_OFFSET, max_bottom + 20.0 + i * 16.0, comment, size=10.5, fill=TEXT_MUTED))
    return svg_document(f"{pou.name} CFC", sheet_w, sheet_h, body)


def cfc_to_st(pou: PouInfo) -> str:
    """Lower a CFC POU dict into readable IEC 61131-3 Structured Text."""
    cfc = pou.cfc or {}
    blocks = list(cfc.get("blocks") or [])
    in_vars = list(cfc.get("inVariables") or [])
    out_vars = list(cfc.get("outVariables") or [])
    wires = list(cfc.get("wires") or [])
    comments = list(cfc.get("comments") or [])

    lines: list[str] = [f"(* CFC lowered to Structured Text: {pou.name} *)"]
    for comment in comments:
        txt = str(comment).strip()
        if txt:
            lines.append(f"(* {txt} *)")

    src_map: dict[str, str] = {}
    for rec in in_vars:
        lid = str(rec.get("localId"))
        src_map[lid] = str(rec.get("expression") or lid)
    for rec in blocks:
        lid = str(rec.get("localId"))
        name = str(rec.get("instanceName") or rec.get("typeName") or lid)
        src_map[lid] = name

    incoming: dict[str, list[tuple[str, str]]] = {}
    single_in: dict[str, str] = {}
    for w in wires:
        fid = str(w.get("from_id"))
        tid = str(w.get("to_id"))
        fpin = str(w.get("from_pin") or "").strip()
        tpin = str(w.get("to_pin") or "").strip()
        base = src_map.get(fid, fid)
        expr = f"{base}.{fpin}" if fpin and fid in {str(b.get("localId")) for b in blocks} else base
        incoming.setdefault(tid, []).append((tpin, expr))
        single_in.setdefault(tid, expr)

    def _order_key(rec: dict[str, Any], idx: int) -> tuple[int, float, float, int]:
        eo = rec.get("executionOrderId")
        has_eo = 0 if isinstance(eo, int) else 1
        pos = rec.get("pos") or (0, 0)
        return (has_eo, float(eo) if isinstance(eo, int) else 0.0, float(pos[1]), idx)

    ordered_blocks = [b for _, b in sorted(enumerate(blocks), key=lambda pair: _order_key(pair[1], pair[0]))]
    for rec in ordered_blocks:
        lid = str(rec.get("localId"))
        call_name = str(rec.get("instanceName") or rec.get("typeName") or f"BLOCK_{lid}")
        args = [f"{pin} := {expr}" if pin else expr for pin, expr in incoming.get(lid, [])]
        lines.append(f"{call_name}({', '.join(args)});")

    ordered_outs = [o for _, o in sorted(enumerate(out_vars), key=lambda pair: _order_key(pair[1], pair[0]))]
    for rec in ordered_outs:
        lid = str(rec.get("localId"))
        target = str(rec.get("expression") or f"OUT_{lid}")
        expr = single_in.get(lid)
        if expr:
            lines.append(f"{target} := {expr};")

    return "\n".join(lines) + "\n"
