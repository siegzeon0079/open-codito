"""CFC sheet SVG rendering from ``ir`` CFC graph dicts (positioned elements).

Blocks and in/out variables are placed on a normalized CODESYS grid (or
scaled pixel coordinates for PLCopen XML); wires are rendered behind
opaque IEC 61131-3 boxes with obstacle-aware orthogonal routing, staggered
channels, and ISA-5.1 non-connecting crossing gaps.  Wire and node ids are
the deterministic seams emitted by the CFC decoders.
"""

from __future__ import annotations

from typing import Any

from ..ir.graphs import IdSequencer, iter_pou_nodes
from ..ir.graphs import tag as make_tag
from ..ir.models import PouInfo
from .svg_cfc_layout import (
    GRID_SCALE_X,
    GRID_SCALE_Y,
    GRID_THRESHOLD,
    HDR_H,
    LEFT_OFFSET,
    MAX_SHEET_H,
    MAX_SHEET_W,
    NEG_R,
    PIN_H,
    PIN_TOP,
    ROW_H,
    STUB,
    TOP_OFFSET,
    VAR_H,
    WireItem,
    assign_back_routes,
    assign_wire_channels,
    block_h,
    block_w,
    find_wire_crossings,
    is_operator_block,
    make_element,
    pin_point,
    resolve_block_var_overlaps,
    resolve_var_overlaps,
    var_w,
    wire_points,
)
from .svg_common import (
    BOX_BG,
    BOX_HDR,
    CANVAS,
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
        els[str(rec.get("localId"))] = make_element("in", rec, var_w(lbl), VAR_H)
    for rec in out_vars:
        lbl = str(rec.get("expression") or "")
        els[str(rec.get("localId"))] = make_element("out", rec, var_w(lbl), VAR_H)
    for rec in blocks:
        inputs = list(rec.get("inputs") or [])
        outputs = list(rec.get("outputs") or [])
        lbl = str(rec.get("typeName") or "")
        bw, bh = block_w(lbl, inputs, outputs), block_h(inputs, outputs)
        els[str(rec.get("localId"))] = make_element("block", rec, bw, bh)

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
                y_off = 0.0 if (not is_grid or is_operator_block(e)) else ROW_H
                e["sy"] = base_y + y_off
            else:
                e["sy"] = base_y + var_y_pad
        resolve_block_var_overlaps(els)
        resolve_var_overlaps(els)

    body = section_label(MARGIN, 22, f"{pou.name} ({pou.language})", "CFC sheet")

    # Render wires first so orthogonal routes stay cleanly behind opaque boxes.
    fanout_counts: dict[tuple[float, float], int] = {}
    wire_items: list[WireItem] = []
    for w in wires:
        src = els.get(str(w.get("from_id")))
        dst = els.get(str(w.get("to_id")))
        if src is None or dst is None:
            continue
        x1, y1 = pin_point(src, w.get("from_pin"), out=True)
        x2, y2 = pin_point(dst, w.get("to_pin"), out=False)
        key = (round(x1, 1), round(y1, 1))
        fanout_counts[key] = fanout_counts.get(key, 0) + 1
        wire_items.append((w, src, dst, x1, y1, x2, y2))

    channels = assign_wire_channels(wire_items, els)
    back_routes = assign_back_routes(wire_items)
    routed: list[tuple[tuple[float, float], list[tuple[float, float]]]] = []
    fanout_splits: dict[tuple[float, float], list[float]] = {}
    fanout_has_flat: set[tuple[float, float]] = set()
    max_wire_y = 0.0
    for idx, (w, src, dst, x1, y1, x2, y2) in enumerate(wire_items):
        pts = wire_points(src, dst, x1, y1, x2, y2, mx_override=channels.get(idx), back_override=back_routes.get(idx))
        wid = str(w.get("wire_id") or "")
        body.append(polyline(pts, stroke=STRUCTURE, sw=1.4, extra=sim_attrs(wire_id=wid)))
        key = (round(x1, 1), round(y1, 1))
        routed.append((key, pts))
        max_wire_y = max(max_wire_y, *(py for _, py in pts))
        if len(pts) == 2:
            fanout_has_flat.add(key)
        elif len(pts) >= 4 and abs(pts[2][1] - y1) <= 1.0:
            fanout_splits.setdefault(key, []).append(pts[2][0])

    # ISA-5.1 subtle vertical-line crossing gap at non-connecting 90-degree crossings.
    for cx, cy in find_wire_crossings(routed):
        body.append(line(cx, cy - 3.5, cx, cy + 3.5, stroke=CANVAS, sw=3.2, extra=' class="wire-crossing-gap"'))
        body.append(line(cx - 4.5, cy, cx + 4.5, cy, stroke=STRUCTURE, sw=1.4, extra=' class="wire-crossing-over"'))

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

    max_right = max((e["sx"] + e["w"] for e in els.values()), default=640.0)
    max_bottom = max(max((e["sy"] + e["h"] for e in els.values()), default=180.0), max_wire_y + 8.0)
    comment_lines: list[str] = []
    for comment in comments:
        lines_c = [ln.rstrip() for ln in str(comment).replace("\r\n", "\n").replace("\r", "\n").split("\n")]
        comment_lines.extend(lines_c)
        if len(lines_c) > 1:
            comment_lines.append("")
    while comment_lines and not comment_lines[-1]:
        comment_lines.pop()
    max_comment_w = max((len(ln[:120]) * 6.5 for ln in comment_lines), default=0.0)
    sheet_w = int(max(640.0, max_right + LEFT_OFFSET, LEFT_OFFSET + max_comment_w + MARGIN))
    comments_h = len(comment_lines) * 16.0 + (24.0 if comment_lines else 0.0)
    sheet_h = int(max(180.0, max_bottom + comments_h + MARGIN))
    for i, cln in enumerate(comment_lines):
        if cln:
            body.append(text(LEFT_OFFSET, max_bottom + 20.0 + i * 16.0, cln, size=10.5, fill=TEXT_MUTED, limit=120))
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
