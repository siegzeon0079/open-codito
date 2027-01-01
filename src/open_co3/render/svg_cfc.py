"""CFC sheet SVG rendering from ``ir`` CFC graph dicts (positioned elements).

Blocks and in/out variables are placed on a normalized CODESYS grid (or
scaled pixel coordinates for PLCopen XML); wires are rendered behind
opaque IEC 61131-3 boxes with orthogonal pin-stub routing and staggered
vertical channels.  Wire and node ids are the deterministic seams emitted
by the CFC decoders.
"""

from __future__ import annotations

import re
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

ROW_H = 24.0
VAR_H = 20.0
VAR_GAP = 4.0
VAR_BLOCK_GAP = 36.0
HDR_H = ROW_H
PIN_H = ROW_H
PIN_TOP = HDR_H
STUB = 12.0
CHANNEL_STEP = 10.0
NEG_R = 3.5
GRID_SCALE_X = 24.0
GRID_SCALE_Y = ROW_H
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
    return HDR_H + PIN_H * pins + 2.0


def _element(kind: str, rec: dict[str, Any], w: float, h: float) -> dict[str, Any]:
    pos = rec.get("pos") or (0, 0)
    return {
        "kind": kind,
        "pos": (float(pos[0]), float(pos[1])),
        "w": w,
        "h": h,
        "label": str(rec.get("expression") or rec.get("typeName") or ""),
        "sub": str(rec.get("instanceName") or ""),
        "call_type": str(rec.get("callType") or ""),
        "inputs": list(rec.get("inputs") or []),
        "outputs": list(rec.get("outputs") or []),
        "negated_inputs": {int(i) for i in (rec.get("negated_inputs") or [])},
        "negated_outputs": {int(i) for i in (rec.get("negated_outputs") or [])},
        "inout_inputs": {int(i) for i in (rec.get("inout_inputs") or [])},
        "negated": bool(rec.get("negated")),
        "sx": 0.0,
        "sy": 0.0,
    }


def _resolve_block_var_overlaps(els: dict[str, dict[str, Any]]) -> None:
    """Push in/out variable boxes out from behind overlapping CFC blocks."""
    blocks = sorted((e for e in els.values() if e["kind"] == "block"), key=lambda b: b["sx"])
    for e in els.values():
        if e["kind"] not in ("in", "out"):
            continue
        is_in = e["kind"] == "in"
        for b in reversed(blocks) if is_in else blocks:
            if not (e["sy"] < b["sy"] + b["h"] - 2.0 and e["sy"] + e["h"] > b["sy"] + 2.0):
                continue
            if is_in and e["sx"] < b["sx"] + b["w"] - 2.0 and e["sx"] + e["w"] + STUB > b["sx"]:
                e["sx"] = min(e["sx"], b["sx"] - e["w"] - VAR_BLOCK_GAP)
            elif not is_in and e["sx"] < b["sx"] + b["w"] + STUB and e["sx"] + e["w"] > b["sx"] + 2.0:
                e["sx"] = max(e["sx"], b["sx"] + b["w"] + VAR_BLOCK_GAP)
    shift = LEFT_OFFSET - min((e["sx"] for e in els.values()), default=LEFT_OFFSET)
    if shift > 0.0:
        for e in els.values():
            e["sx"] += shift


def _resolve_var_overlaps(els: dict[str, dict[str, Any]]) -> None:
    """Prevent stacked in/out variable boxes from colliding vertically."""
    var_ids = [lid for lid, e in els.items() if e["kind"] in ("in", "out")]
    var_ids.sort(key=lambda lid: (els[lid]["sy"], els[lid]["sx"], lid))
    placed: list[dict[str, Any]] = []
    for lid in var_ids:
        cur = els[lid]
        for prev in placed:
            x_overlap = cur["sx"] < prev["sx"] + prev["w"] + 4.0 and prev["sx"] < cur["sx"] + cur["w"] + 4.0
            if x_overlap and cur["sy"] < prev["sy"] + prev["h"] + VAR_GAP:
                cur["sy"] = prev["sy"] + prev["h"] + VAR_GAP
        placed.append(cur)


_ANON_IN_RE = re.compile(r"^IN(\d+)$", re.IGNORECASE)
_ANON_OUT_RE = re.compile(r"^OUT(\d+)$", re.IGNORECASE)


def _is_operator_block(el: dict[str, Any]) -> bool:
    """True for anonymous operator blocks (AND/OR/ADD/...) with no instance-name row."""
    if el.get("call_type", "").lower() == "operator":
        return True
    ins = el.get("inputs") or []
    return not el.get("sub") and bool(ins) and all(not str(p).strip() for p in ins)


def _pin_point(el: dict[str, Any], pin: Any, *, out: bool) -> tuple[float, float]:
    """Screen coordinate of an element pin (supports anonymous IN1/IN2/OUT1 pins)."""
    if el["kind"] == "block":
        names = el["outputs"] if out else el["inputs"]
        pin_s = str(pin or "")
        i = 0
        if pin_s and pin_s in names:
            i = names.index(pin_s)
        else:
            m = (_ANON_OUT_RE if out else _ANON_IN_RE).match(pin_s)
            if m:
                idx = int(m.group(1)) - 1
                i = max(0, min(idx, max(0, len(names) - 1)))
        py = el["sy"] + PIN_TOP + PIN_H / 2 + i * PIN_H
        return (el["sx"] + el["w"], py) if out else (el["sx"], py)
    if el["kind"] == "in" and out:
        return el["sx"] + el["w"], el["sy"] + el["h"] / 2
    if el["kind"] == "out" and not out:
        return el["sx"], el["sy"] + el["h"] / 2
    return el["sx"] + el["w"] / 2, el["sy"] + el["h"] / 2


def _assign_wire_channels(
    wire_items: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], float, float, float, float]],
) -> dict[int, float]:
    """Assign distinct vertical ``mx`` channels so parallel wires never fuse."""
    candidates: list[tuple[int, float, float, float, float, float]] = []
    for idx, (_w, _src, _dst, x1, y1, x2, y2) in enumerate(wire_items):
        if x2 > x1 + 2 * STUB and abs(y2 - y1) > 1.0:
            candidates.append((idx, (x1 + x2) / 2.0, x1, y1, x2, y2))

    channels: dict[int, float] = {}
    used: set[int] = set()
    for i, item in enumerate(candidates):
        if i in used:
            continue
        group = [item]
        used.add(i)
        mx0 = item[1]
        for j in range(i + 1, len(candidates)):
            if j in used:
                continue
            other = candidates[j]
            if abs(other[1] - mx0) <= CHANNEL_STEP:
                oy_lo, oy_hi = min(other[3], other[5]), max(other[3], other[5])
                overlaps = any(
                    not (oy_hi + 4.0 < min(g[3], g[5]) or oy_lo - 4.0 > max(g[3], g[5]))
                    for g in group
                )
                if overlaps:
                    group.append(other)
                    used.add(j)

        if len(group) == 1:
            channels[group[0][0]] = group[0][1]
            continue

        def _order_key(g: tuple[int, float, float, float, float, float]) -> tuple[int, float, int]:
            idx_g, _mx, _x1, y1_g, _x2, y2_g = g
            rising = 0 if y2_g < y1_g else 1
            return (rising, y1_g if rising == 0 else -y1_g, idx_g)

        group.sort(key=_order_key)
        center = sum(g[1] for g in group) / len(group)
        half = (len(group) - 1) / 2.0
        for rank, (idx_g, _mx, x1_g, _y1, x2_g, _y2) in enumerate(group):
            lo = x1_g + STUB
            hi = x2_g - STUB
            target = center + (rank - half) * CHANNEL_STEP
            channels[idx_g] = max(lo, min(hi, target))
    return channels


def _wire_points(
    src: dict[str, Any],
    dst: dict[str, Any],
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    mx_override: float | None = None,
) -> list[tuple[float, float]]:
    if x2 > x1 + 2 * STUB:
        if abs(y2 - y1) <= 1.0:
            return [(x1, y1), (x2, y2)]
        mx = mx_override if mx_override is not None else (x1 + x2) / 2
        return [(x1, y1), (x1 + STUB, y1), (mx, y1), (mx, y2), (x2 - STUB, y2), (x2, y2)]
    y_mid = max(src["sy"] + src["h"], dst["sy"] + dst["h"]) + 16.0
    return [(x1, y1), (x1 + STUB, y1), (x1 + STUB, y_mid), (x2 - STUB, y_mid), (x2 - STUB, y2), (x2, y2)]


def _neg_bubble(cx: float, cy: float) -> str:
    return (
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{NEG_R:.1f}" '
        f'fill="{BOX_BG}" stroke="{STRUCTURE}" stroke-width="1.3" class="pin-negation"/>'
    )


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
        is_grid = max(max_x, max_y) <= GRID_THRESHOLD
        if is_grid:
            scale_x, scale_y = GRID_SCALE_X, GRID_SCALE_Y
        else:
            span_x = max(max_x - min_x, 1.0)
            span_y = max(max_y - min_y, 1.0)
            scale = min(1.0, MAX_SHEET_W / span_x, MAX_SHEET_H / span_y)
            scale_x = scale_y = scale
        # CODESYS V3 grid bounds place row 0 above the block header (instance-name row),
        # row 1 on the header, and row 2+ on pins; center vars inside their grid row.
        var_y_pad = (ROW_H - VAR_H) / 2.0 if is_grid else 0.0
        for e in els.values():
            e["sx"] = LEFT_OFFSET + (e["pos"][0] - min_x) * scale_x
            base_y = TOP_OFFSET + (e["pos"][1] - min_y) * scale_y
            if e["kind"] == "block":
                y_off = 0.0 if (not is_grid or _is_operator_block(e)) else ROW_H
                e["sy"] = base_y + y_off
            else:
                e["sy"] = base_y + var_y_pad
        _resolve_block_var_overlaps(els)
        _resolve_var_overlaps(els)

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

    channels = _assign_wire_channels(wire_items)
    fanout_splits: dict[tuple[float, float], list[float]] = {}
    fanout_has_flat: set[tuple[float, float]] = set()
    for idx, (w, src, dst, x1, y1, x2, y2) in enumerate(wire_items):
        pts = _wire_points(src, dst, x1, y1, x2, y2, mx_override=channels.get(idx))
        wid = str(w.get("wire_id") or "")
        body.append(polyline(pts, stroke=STRUCTURE, sw=1.4, extra=sim_attrs(wire_id=wid)))
        key = (round(x1, 1), round(y1, 1))
        if len(pts) == 2:
            fanout_has_flat.add(key)
        elif len(pts) >= 4 and abs(pts[2][1] - y1) <= 1.0:
            fanout_splits.setdefault(key, []).append(pts[2][0])

    for (x1, y1), count in fanout_counts.items():
        if count >= 2:
            splits = sorted({round(x, 1) for x in fanout_splits.get((x1, y1), [])})
            if not splits:
                jxs = [x1 + STUB]
            elif (x1, y1) in fanout_has_flat or len(splits) == 1:
                jxs = splits
            else:
                jxs = splits[:-1]
            for jx in jxs:
                body.append(
                    f'<circle cx="{jx:.1f}" cy="{y1:.1f}" r="2.5" '
                    f'fill="{STRUCTURE}" class="wire-junction"/>'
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
        body.append(text(e["sx"] + 8, e["sy"] + 14, lbl, size=11, extra=sim_attrs(tag=e["label"])))
        if e["kind"] == "out" and e["negated"]:
            body.append(_neg_bubble(e["sx"] - NEG_R - 0.5, e["sy"] + e["h"] / 2))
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
                text(sx + w / 2, sy - 6, e["sub"], size=10, fill=TEXT_MUTED, anchor="middle")
            )
        body.append(rect(sx, sy, w, h, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.5))
        body.append(rect(sx, sy, w, HDR_H, fill=BOX_HDR, stroke=STRUCTURE, rx=0, sw=1.0))
        body.append(line(sx, sy + HDR_H, sx + w, sy + HDR_H, stroke=STRUCTURE, sw=1.0))
        body.append(
            text(sx + w / 2, sy + 16, hdr_lbl, size=11.5, anchor="middle", extra=' font-weight="700"')
        )
        for i, pin in enumerate(e["inputs"]):
            py = sy + PIN_TOP + PIN_H / 2 + i * PIN_H
            if i in e["negated_inputs"]:
                body.append(_neg_bubble(sx - NEG_R - 0.5, py))
            else:
                body.append(line(sx, py, sx - 6, py, stroke=STRUCTURE, sw=1.2))
            if i in e["inout_inputs"]:
                body.append(text(sx - 4, py - 3, "↔", size=8.5, fill=TEXT_MUTED, anchor="end"))
            body.append(text(sx + 6, py + 4, pin, size=10))
        for i, pin in enumerate(e["outputs"]):
            py = sy + PIN_TOP + PIN_H / 2 + i * PIN_H
            if i in e["negated_outputs"]:
                body.append(_neg_bubble(sx + w + NEG_R + 0.5, py))
            else:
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
        in_names = list(rec.get("inputs") or [])
        neg_in = {int(i) for i in (rec.get("negated_inputs") or [])}
        args = []
        for pos_idx, (pin, expr) in enumerate(incoming.get(lid, [])):
            p_idx = in_names.index(pin) if pin in in_names else pos_idx
            val = f"NOT {expr}" if p_idx in neg_in else expr
            args.append(f"{pin} := {val}" if pin else val)
        lines.append(f"{call_name}({', '.join(args)});")

    ordered_outs = [o for _, o in sorted(enumerate(out_vars), key=lambda pair: _order_key(pair[1], pair[0]))]
    for rec in ordered_outs:
        lid = str(rec.get("localId"))
        target = str(rec.get("expression") or f"OUT_{lid}")
        expr = single_in.get(lid)
        if expr:
            val = f"NOT {expr}" if rec.get("negated") else expr
            lines.append(f"{target} := {val};")

    return "\n".join(lines) + "\n"
