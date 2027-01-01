"""Recursive left-to-right CODESYS-native FBD tree SVG layout & renderer."""

from __future__ import annotations

import math
from typing import Any

from ..ir.graphs import IdSequencer
from .svg_common import (
    BOX_BG,
    BOX_HDR,
    COIL_MOD,
    STRUCTURE,
    TEXT_DARK,
    TEXT_MUTED,
    line,
    rect,
    sim_attrs,
    svg_document,
    text,
)

BOX_HDR_H = 24.0
PIN_H = 22.0
GATE_W = 48.0
ASSIGN_BOX_W = 40.0
ASSIGN_BOX_H = 24.0
STUB_W = 14.0
WIRE_GAP = 42.0
BRANCH_GAP_X = 24.0
CHILD_GAP_Y = 14.0
ROOT_GAP_Y = 22.0
CHAR_W = 6.5
_BOLD = ' font-weight="700"'
_MED = ' font-weight="500"'


def _bubble(cx: float, cy: float) -> str:
    return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.5" fill="{BOX_BG}" stroke="{STRUCTURE}" stroke-width="1.5"/>'


def _dot(cx: float, cy: float) -> str:
    return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="2.8" fill="{STRUCTURE}"/>'


def _op_label(name: str, edge: str = "") -> str:
    return f"{edge}({name})" if edge in ("P", "N") else name


def _text_w(s: str, pad: float = 8.0) -> float:
    return max(24.0, len(s) * CHAR_W + pad)


def _snippet_lines(node: dict[str, Any]) -> list[str]:
    if str(node.get("name") or "").upper() != "EXECUTE":
        return []
    raw = str(node.get("st_snippet") or "").replace("\t", "  ").strip()
    return raw.splitlines() if raw else []


def _box_out_pins(node: dict[str, Any]) -> list[dict[str, Any]]:
    outs = [dict(o) for o in (node.get("outputs") or [])]
    if node.get("eno") and not any(str(o.get("pin") or "").upper() == "ENO" for o in outs):
        outs.insert(0, {"pin": "ENO", "target": "", "negated": False})
    return outs


def _box_size(node: dict[str, Any]) -> tuple[float, float, list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    in_pins = list(node.get("inputs") or [])
    out_pins = _box_out_pins(node)
    snip = _snippet_lines(node)
    rows = max(len(in_pins), len(out_pins), 1)
    name = str(node.get("name") or "FB")
    max_in = max((len(str(p.get("pin") or "")) for p in in_pins), default=0)
    max_out = max((len(str(p.get("pin") or "")) for p in out_pins), default=0)
    snip_w = max((len(ln) * 6.2 + 20.0 for ln in snip), default=0.0)
    base_w = max(92.0, len(name) * 7.8 + 26.0, (max_in + max_out) * 6.8 + 34.0)
    box_w = max(base_w, min(720.0, snip_w))
    snip_h = (len(snip) * 14.0 + 8.0) if snip else 0.0
    return box_w, BOX_HDR_H + 8.0 + rows * PIN_H + snip_h, in_pins, out_pins, snip


def _is_compound(node: dict[str, Any] | None) -> bool:
    return isinstance(node, dict) and node.get("kind") in ("gate", "box")


def _ortho(x1: float, y1: float, x2: float, y2: float, mid_x: float, wid: str) -> list[str]:
    attrs = sim_attrs(wire_id=wid)
    if abs(y1 - y2) < 0.5:
        return [line(x1, y1, x2, y2, stroke=STRUCTURE, sw=1.5, extra=attrs)]
    return [
        line(x1, y1, mid_x, y1, stroke=STRUCTURE, sw=1.5, extra=attrs),
        line(mid_x, y1, mid_x, y2, stroke=STRUCTURE, sw=1.5),
        line(mid_x, y2, x2, y2, stroke=STRUCTURE, sw=1.5),
    ]


class _Ctx:
    def __init__(self, wires: IdSequencer) -> None:
        self.wires = wires
        self.elems: list[str] = []
        self.max_x = 0.0
        self.max_y = 0.0
        self.bus_x: dict[int, float] = {}
        self.bus_taps: dict[int, list[float]] = {}
        self._seq = 0

    def next_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}_{self._seq}"

    def expand(self, x: float, y: float) -> None:
        self.max_x = max(self.max_x, x)
        self.max_y = max(self.max_y, y)

    def wire(self, x1: float, y1: float, x2: float, y2: float, src: str, dst: str, mid_x: float | None = None) -> None:
        wid = self.wires.next_wire_id(src, dst)
        mx = mid_x if mid_x is not None else (x1 + x2) / 2.0
        self.elems.extend(_ortho(x1, y1, x2, y2, mx, wid))
        self.expand(max(x1, x2), max(y1, y2))

    def tap_bus(self, vid: int, x_end: float, y: float, dst: str) -> None:
        bx = self.bus_x.get(vid)
        if bx is None:
            return
        self.bus_taps.setdefault(vid, []).append(y)
        wid = self.wires.next_wire_id(f"b{vid}", dst)
        self.elems.append(line(bx, y, x_end, y, stroke=STRUCTURE, sw=1.5, extra=sim_attrs(wire_id=wid)))
        self.expand(x_end, y)


def _measure(node: dict[str, Any] | None) -> tuple[float, float, float]:
    if not isinstance(node, dict):
        return 24.0, PIN_H, PIN_H / 2.0
    kind = node.get("kind")
    if kind == "operand":
        return _text_w(_op_label(str(node.get("name") or ""), str(node.get("edge") or ""))), PIN_H, PIN_H / 2.0
    if kind == "branch_ref":
        return 14.0, PIN_H, PIN_H / 2.0
    if kind == "gate":
        inputs = [x for x in (node.get("inputs") or []) if isinstance(x, dict)]
        if not inputs:
            return GATE_W, 44.0, 22.0
        dims = [_measure(ch) for ch in inputs]
        total_h = sum(d[1] for d in dims) + CHILD_GAP_Y * max(0, len(dims) - 1)
        gate_h = max(total_h, len(inputs) * PIN_H + 14.0)
        return max(d[0] for d in dims) + WIRE_GAP + GATE_W, gate_h, gate_h / 2.0
    if kind == "box":
        box_w, box_h, in_pins, out_pins, _ = _box_size(node)
        in_dims = [_measure(p.get("node")) if p.get("node") is not None else (0.0, PIN_H, 11.0) for p in in_pins]
        max_in_w = max((d[0] for d in in_dims), default=0.0)
        left_band = (max_in_w + WIRE_GAP) if max_in_w > 0 else STUB_W
        extra_above = extra_below = 0.0
        for i, p in enumerate(in_pins):
            if _is_compound(p.get("node")):
                _, ch_h, ch_oy = in_dims[i]
                py = BOX_HDR_H + 14.0 + i * PIN_H
                extra_above = max(extra_above, ch_oy - py)
                extra_below = max(extra_below, (py + ch_h - ch_oy) - box_h)
        out_w = max((_text_w(str(o.get("target") or "")) + STUB_W for o in out_pins if o.get("target")), default=0.0)
        inst_h = 16.0 if node.get("instance") else 0.0
        out_y = inst_h + extra_above + BOX_HDR_H + 14.0
        return left_band + box_w + out_w, box_h + extra_above + extra_below + inst_h, out_y
    if kind == "assign":
        iw, ih, ioy = _measure(node.get("input"))
        op = str(node.get("op") or "").upper()
        tgt_w = _text_w(str(node.get("target") or ""), pad=12.0)
        if op in ("S", "R", "JMP"):
            return iw + WIRE_GAP + max(ASSIGN_BOX_W, tgt_w), max(ih, ASSIGN_BOX_H + 16.0), max(ioy, 20.0)
        return iw + WIRE_GAP + tgt_w, max(ih, PIN_H), max(ioy, PIN_H / 2.0)
    if kind == "branch":
        iw, ih, ioy = _measure(node.get("input"))
        tdims = [_measure(t) for t in (node.get("targets") or []) if isinstance(t, dict)]
        tw = max((d[0] for d in tdims), default=0.0)
        th = sum(d[1] for d in tdims) + CHILD_GAP_Y * max(0, len(tdims) - 1)
        return iw + BRANCH_GAP_X + tw, max(ih, th, PIN_H), ioy
    return 24.0, PIN_H, PIN_H / 2.0


def _draw_gate(node: dict[str, Any], x: float, y: float, ctx: _Ctx) -> tuple[float, float, str]:
    nid = ctx.next_id("gate")
    inputs = [c for c in (node.get("inputs") or []) if isinstance(c, dict)]
    op = str(node.get("op") or "&")
    dims = [_measure(ch) for ch in inputs]
    max_cw = max((d[0] for d in dims), default=0.0)
    total_ch = sum(d[1] for d in dims) + CHILD_GAP_Y * max(0, len(dims) - 1)
    gate_h = max(total_ch, max(1, len(inputs)) * PIN_H + 14.0)
    gx, gy = x + max_cw + WIRE_GAP, y
    ctx.elems.append(f"<g{sim_attrs(node_id=nid, tag=f'gate.{op}')}>")
    ctx.elems.append(rect(gx, gy, GATE_W, gate_h, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.5))
    ctx.elems.append(text(gx + GATE_W / 2.0, gy + 17.0, op, size=13, anchor="middle", extra=_BOLD))
    ctx.elems.append("</g>")
    ctx.expand(gx + GATE_W, gy + gate_h)
    cy = gy + (gate_h - total_ch) / 2.0
    step = (gate_h - 14.0) / max(1, len(inputs))
    for i, ch in enumerate(inputs):
        cw, ch_h, _ = dims[i]
        py = gy + 7.0 + (i + 0.5) * step if len(inputs) > 1 else gy + gate_h / 2.0
        neg = bool(ch.get("negated"))
        end_x = gx - 7.0 if neg else gx
        if ch.get("kind") == "branch_ref":
            ctx.tap_bus(int(ch.get("var_id") or 0), end_x, py, nid)
        else:
            ox, oy, cid = _draw(ch, x + max_cw - cw, cy, ctx)
            ctx.wire(ox, oy, end_x, py, cid, nid, mid_x=gx - 14.0)
        if neg:
            ctx.elems.append(_bubble(gx - 3.5, py))
        cy += ch_h + CHILD_GAP_Y
    out_x, out_y = gx + GATE_W, gy + gate_h / 2.0
    if node.get("negated"):
        ctx.elems.append(_bubble(out_x + 3.5, out_y))
        out_x += 7.0
    return out_x, out_y, nid


def _draw_box(node: dict[str, Any], x: float, y: float, ctx: _Ctx) -> tuple[float, float, str]:
    nid = ctx.next_id("box")
    box_w, box_h, in_pins, out_pins, snip = _box_size(node)
    in_dims = [_measure(p.get("node")) if p.get("node") is not None else (0.0, PIN_H, 11.0) for p in in_pins]
    max_in_w = max((d[0] for d in in_dims), default=0.0)
    left_band = (max_in_w + WIRE_GAP) if max_in_w > 0 else STUB_W
    extra_above = max(
        (in_dims[i][2] - (BOX_HDR_H + 14.0 + i * PIN_H) for i, p in enumerate(in_pins) if _is_compound(p.get("node"))),
        default=0.0,
    )
    inst = str(node.get("instance") or "")
    bx = x + left_band
    by = y + (16.0 if inst else 0.0) + max(0.0, extra_above)
    bname = str(node.get("name") or "FB")
    ctx.elems.append(f"<g{sim_attrs(node_id=nid, tag=bname)}>")
    if inst:
        ctx.elems.append(text(bx + box_w / 2.0, by - 5.0, inst, size=10.5, fill=TEXT_MUTED, anchor="middle"))
    ctx.elems.append(rect(bx, by, box_w, box_h, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.5))
    ctx.elems.append(rect(bx, by, box_w, BOX_HDR_H, fill=BOX_HDR, stroke=STRUCTURE, rx=0, sw=1.0))
    ctx.elems.append(line(bx, by + BOX_HDR_H, bx + box_w, by + BOX_HDR_H, stroke=STRUCTURE, sw=1.0))
    ctx.elems.append(text(bx + box_w / 2.0, by + 16.0, bname, size=11.5, anchor="middle", extra=_BOLD))
    for i, p in enumerate(in_pins):
        py = by + BOX_HDR_H + 14.0 + i * PIN_H
        ctx.elems.append(text(bx + 6.0, py + 4.0, str(p.get("pin") or ""), size=10.0, extra=_MED))
    for i, o in enumerate(out_pins):
        py = by + BOX_HDR_H + 14.0 + i * PIN_H
        olbl = str(o.get("pin") or "")
        ctx.elems.append(text(bx + box_w - 6.0, py + 4.0, olbl, size=10.0, anchor="end", extra=_MED))
        neg_out = bool(o.get("negated"))
        stub_x0 = bx + box_w + 7.0 if neg_out else bx + box_w
        if neg_out:
            ctx.elems.append(_bubble(bx + box_w + 3.5, py))
        ctx.elems.append(line(stub_x0, py, bx + box_w + STUB_W, py, stroke=STRUCTURE, sw=1.5))
        tgt = str(o.get("target") or "")
        if tgt:
            ctx.elems.append(text(bx + box_w + STUB_W + 4.0, py + 4.0, tgt, size=10.5, extra=sim_attrs(tag=tgt)))
            ctx.expand(bx + box_w + STUB_W + _text_w(tgt), py + 8.0)
    if snip:
        sy = by + BOX_HDR_H + max(len(in_pins), len(out_pins), 1) * PIN_H + 16.0
        for si, sl in enumerate(snip):
            ctx.elems.append(text(bx + 8.0, sy + si * 14.0, sl, size=10.0))
    ctx.elems.append("</g>")
    ctx.expand(bx + box_w + STUB_W, by + box_h)
    prev_bottom = y - CHILD_GAP_Y
    for i, p in enumerate(in_pins):
        py = by + BOX_HDR_H + 14.0 + i * PIN_H
        ch = p.get("node")
        op_neg = isinstance(ch, dict) and ch.get("kind") == "operand" and bool(ch.get("negated"))
        neg = bool(p.get("negated")) or op_neg
        end_x = bx - 7.0 if neg else bx
        if ch is None:
            ctx.elems.append(line(bx - STUB_W, py, end_x, py, stroke=STRUCTURE, sw=1.5))
        elif ch.get("kind") == "branch_ref":
            ctx.tap_bus(int(ch.get("var_id") or 0), end_x, py, nid)
        elif ch.get("kind") == "operand":
            cw, _, _ = in_dims[i]
            ox, oy, cid = _draw(ch, bx - 16.0 - cw, py - PIN_H / 2.0, ctx)
            ctx.wire(ox, oy, end_x, py, cid, nid)
        else:
            cw, ch_h, ch_oy = in_dims[i]
            ch_y = max(py - ch_oy, prev_bottom + CHILD_GAP_Y)
            ox, oy, cid = _draw(ch, x + max_in_w - cw, ch_y, ctx)
            prev_bottom = ch_y + ch_h
            ctx.wire(ox, oy, end_x, py, cid, nid, mid_x=bx - 14.0)
        if neg:
            ctx.elems.append(_bubble(bx - 3.5, py))
    out_x = (bx + box_w + STUB_W) if out_pins else (bx + box_w)
    return out_x, by + BOX_HDR_H + 14.0, nid


def _draw_assign(node: dict[str, Any], x: float, y: float, ctx: _Ctx) -> tuple[float, float, str]:
    nid = ctx.next_id("asg")
    inp = node.get("input")
    op = str(node.get("op") or "").upper()
    tgt = str(node.get("target") or "")
    neg = bool(node.get("negated"))
    iw, _, ioy = _measure(inp)
    tgt_w = _text_w(tgt, pad=12.0)
    is_sr = op in ("S", "R", "JMP")
    ax = x + iw + WIRE_GAP
    box_y = y + max(0.0, ioy - (ASSIGN_BOX_H + 16.0) / 2.0) + 16.0 if is_sr else y
    py = (box_y + ASSIGN_BOX_H / 2.0) if is_sr else y + max(ioy, PIN_H / 2.0)
    end_x = ax - 7.0 if neg else ax
    if isinstance(inp, dict) and inp.get("kind") == "branch_ref":
        ctx.tap_bus(int(inp.get("var_id") or 0), end_x, py, nid)
    elif isinstance(inp, dict):
        ox, oy, cid = _draw(inp, x, y, ctx)
        ctx.wire(ox, oy, end_x, py, cid, nid, mid_x=ax - 12.0)
    if neg:
        ctx.elems.append(_bubble(ax - 3.5, py))
    if is_sr:
        ctx.elems.append(f"<g{sim_attrs(node_id=nid, tag=tgt)}>")
        ctx.elems.append(text(ax + ASSIGN_BOX_W / 2.0, box_y - 5.0, tgt, size=10.5, anchor="middle"))
        ctx.elems.append(rect(ax, box_y, ASSIGN_BOX_W, ASSIGN_BOX_H, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.5))
        ctx.elems.append(text(ax + ASSIGN_BOX_W / 2.0, py + 4.5, op, size=12.5, fill=COIL_MOD,
                              anchor="middle", extra=_BOLD))
        ctx.elems.append("</g>")
        ctx.expand(ax + max(ASSIGN_BOX_W, tgt_w), box_y + ASSIGN_BOX_H)
        return ax + ASSIGN_BOX_W, py, nid
    attrs = sim_attrs(node_id=nid, tag=tgt)
    ctx.elems.append(text(ax + 4.0, py + 4.0, tgt, size=11, fill=TEXT_DARK, extra=attrs))
    ctx.expand(ax + tgt_w, py + 10.0)
    return ax + tgt_w, py, nid


def _draw(node: dict[str, Any], x: float, y: float, ctx: _Ctx) -> tuple[float, float, str]:
    kind = node.get("kind")
    if kind == "operand":
        nid = ctx.next_id("op")
        lbl = _op_label(str(node.get("name") or ""), str(node.get("edge") or ""))
        w, cy = _text_w(lbl), y + PIN_H / 2.0
        attrs = sim_attrs(node_id=nid, tag=lbl)
        ctx.elems.append(text(x + w - 4.0, cy + 4.0, lbl, size=10.5, anchor="end", extra=attrs))
        ctx.expand(x + w, y + PIN_H)
        return x + w, cy, nid
    if kind == "branch_ref":
        vid = int(node.get("var_id") or 0)
        return ctx.bus_x.get(vid, x), y + PIN_H / 2.0, f"b{vid}"
    if kind == "gate":
        return _draw_gate(node, x, y, ctx)
    if kind == "box":
        return _draw_box(node, x, y, ctx)
    if kind == "assign":
        return _draw_assign(node, x, y, ctx)
    if kind == "branch":
        vid = int(node.get("var_id") or 0)
        inp = node.get("input")
        targets = [t for t in (node.get("targets") or []) if isinstance(t, dict)]
        _, ih, _ = _measure(inp)
        tdims = [_measure(t) for t in targets]
        total_th = sum(d[1] for d in tdims) + CHILD_GAP_Y * max(0, len(tdims) - 1)
        if isinstance(inp, dict):
            ox, oy, _ = _draw(inp, x, y + max(0.0, (total_th - ih) / 2.0), ctx)
        else:
            ox, oy = x, y + PIN_H / 2.0
        bx = ox + 12.0
        ctx.bus_x[vid] = bx
        ctx.bus_taps[vid] = [oy]
        ctx.elems.append(line(ox, oy, bx, oy, stroke=STRUCTURE, sw=1.5))
        cy = y
        for i, tgt in enumerate(targets):
            _draw(tgt, bx + 10.0, cy, ctx)
            cy += tdims[i][1] + CHILD_GAP_Y
        taps = ctx.bus_taps.get(vid, [oy])
        if max(taps) > min(taps):
            ctx.elems.append(line(bx, min(taps), bx, max(taps), stroke=STRUCTURE, sw=1.5))
        for ty in taps:
            ctx.elems.append(_dot(bx, ty))
        ctx.expand(bx + 4.0, max(taps))
        return bx, oy, f"b{vid}"
    return x, y, ctx.next_id("unk")


def render_fbd_tree_network(net: dict[str, Any], wires: IdSequencer, title: str) -> dict[str, Any]:
    """Render one network dict containing ``fbd_tree`` into an FBD SVG card dict."""
    roots = [r for r in (net.get("fbd_tree") or []) if isinstance(r, dict)]
    ctx = _Ctx(wires)
    cur_y = 20.0
    for root in roots:
        _, rh, _ = _measure(root)
        _draw(root, 20.0, cur_y, ctx)
        cur_y += max(rh, 36.0) + ROOT_GAP_Y
    width = max(360, math.ceil(ctx.max_x + 28.0))
    height = max(92, math.ceil(max(ctx.max_y + 20.0, cur_y)))
    idx = net.get("index", 1)
    svg = svg_document(title or f"FBD Network {idx}", width, height, ctx.elems, css_class="logic-svg fbd-svg")
    return {"index": idx, "title": str(net.get("title") or ""), "commented": bool(net.get("out_commented")), "svg": svg}
