"""ISA-101 SVG renderer for ST control-flow graphs and CASE state machines."""
from __future__ import annotations

import importlib
import math
from typing import Any

from .svg_common import (
    ACTIVE_BLUE,
    ACTIVE_TEAL,
    BOX_BG,
    BOX_HDR,
    STRUCTURE,
    STRUCTURE_LIGHT,
    TEXT_DARK,
    TEXT_MUTED,
    clip,
    esc,
)
from .svg_common import CANVAS as SVG_CANVAS

CANVAS = SVG_CANVAS
STRUCT = STRUCTURE
STRUCT_L = STRUCTURE_LIGHT
BOX = BOX_BG
HDR = BOX_HDR
BLUE = ACTIVE_BLUE
BLUE_TEXT = "var(--accent-link, #1D4ED8)"
TEAL = ACTIVE_TEAL
DARK = TEXT_DARK
MUTED = TEXT_MUTED
INPUT_BG = "var(--svg-input-bg, #F0F9FF)"
LOOP_BG = "var(--svg-loop-bg, #F0FDFA)"
TERM_BG = "var(--svg-warn-bg, #FEF3C7)"
TERM_STROKE = "var(--svg-warn-text, #B45309)"
FONT = "ui-monospace, 'Cascadia Mono', Consolas, monospace"
MARGIN = 24.0
TOP = 26.0
def _text(x: float, y: float, s: object, *, size: float = 11, fill: str = DARK,
          anchor: str = "start", weight: str = "", limit: int = 48) -> str:
    extra = f' font-weight="{weight}"' if weight else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" '
            f'fill="{fill}" text-anchor="{anchor}"{extra}>{esc(clip(str(s), limit))}</text>')
def _rect(x: float, y: float, w: float, h: float, *, fill: str = BOX, stroke: str = STRUCT,
          sw: float = 1.4, rx: float = 0.0, dash: str = "") -> str:
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{dash_attr}/>')
def _line(x1: float, y1: float, x2: float, y2: float, *, stroke: str = STRUCT, sw: float = 1.4) -> str:
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{stroke}" stroke-width="{sw}"/>')
def _clean_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for pt in points:
        rp = (round(pt[0], 1), round(pt[1], 1))
        if not out or out[-1] != rp:
            out.append(rp)
    return out
def _arrow(points: list[tuple[float, float]], *, color: str = STRUCT, dashed: bool = False) -> str:
    pts = _clean_points(points)
    if len(pts) < 2:
        return ""
    pstr = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    dash = ' stroke-dasharray="5 4"' if dashed else ""
    out = [f'<polyline points="{pstr}" fill="none" stroke="{color}" stroke-width="1.5"{dash}/>']
    prev, tip = pts[-2], pts[-1]
    dx, dy = tip[0] - prev[0], tip[1] - prev[1]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    bx, by, px, py = tip[0] - 8.0 * ux, tip[1] - 8.0 * uy, -uy * 4.0, ux * 4.0
    tri = [(tip[0], tip[1]), (bx + px, by + py), (bx - px, by - py)]
    tstr = " ".join(f"{x:.1f},{y:.1f}" for x, y in tri)
    out.append(f'<polygon points="{tstr}" fill="{color}"/>')
    return "".join(out)
def _document(title: str, width: float, height: float, body: list[str]) -> str:
    w, h = max(math.ceil(width), 240), max(math.ceil(height), 120)
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" class="logic-svg st-cfg-svg" width="{w}" '
            f'height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(clip(title, 80))}">'
            f'<rect x="0" y="0" width="100%" height="100%" fill="{CANVAS}"/>')
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + head + "".join(body) + "</svg>\n"
def _id_key(value: str) -> tuple[int, str]:
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    return (int(digits) if digits else 0, str(value))
def _flow_size(node: dict[str, Any]) -> tuple[float, float]:
    kind = node.get("kind")
    if kind in ("start", "end"):
        return 96.0, 30.0
    if kind in ("return", "exit"):
        return 108.0, 30.0
    if kind == "action":
        lines = [str(x) for x in (node.get("lines") or [])] or [""]
        max_len = max((len(str(clip(x, 46))) for x in lines), default=8)
        return max(160.0, min(380.0, max_len * 6.2 + 26.0)), max(34.0, 14.0 + len(lines) * 15.0)
    label = str(clip(node.get("label") or node.get("cond") or kind or "IF", 42))
    return max(180.0, min(360.0, len(label) * 6.4 + 32.0)), 46.0 if kind == "decision" else 42.0
def _loop_body_ids(loop_id: str, edges: list[dict[str, Any]]) -> list[str]:
    adj: dict[str, list[str]] = {}
    entries: list[str] = []
    for edge in edges:
        if edge.get("back_edge"):
            continue
        src, dst = str(edge.get("src") or ""), str(edge.get("dst") or "")
        if src == loop_id and edge.get("label") == "body":
            entries.append(dst)
        else:
            adj.setdefault(src, []).append(dst)
    seen: set[str] = set()
    queue = list(entries)
    out: list[str] = []
    while queue:
        cur = queue.pop(0)
        if cur in seen or cur == loop_id:
            continue
        seen.add(cur)
        out.append(cur)
        queue.extend(adj.get(cur, []))
    return out
def _draw_flow_node(node: dict[str, Any], pos: tuple[float, float, float, float]) -> list[str]:
    x, y, w, h = pos
    kind = node.get("kind")
    if kind in ("start", "end"):
        label = str(node.get("label") or kind.upper())
        fill, stroke = (INPUT_BG, BLUE) if kind == "start" else (HDR, STRUCT)
        return [_rect(x, y, w, h, fill=fill, stroke=stroke, sw=1.5, rx=15),
                _text(x + w / 2, y + 19, label, size=11, anchor="middle", weight="700", limit=12)]
    if kind == "action":
        lines = [str(v) for v in (node.get("lines") or [])] or [""]
        out = [_rect(x, y, w, h, fill=BOX, stroke=STRUCT, sw=1.3, rx=4),
               _rect(x, y, 4, h, fill=BLUE, stroke=BLUE, sw=0.5, rx=1)]
        for idx, line in enumerate(lines):
            out.append(_text(x + 12, y + 18 + idx * 15, line, size=10, limit=46))
        return out
    if kind == "decision":
        label = str(node.get("label") or f"IF {node.get('cond') or ''}")
        return [_rect(x, y, w, h, fill=BOX, stroke=BLUE, sw=1.6, rx=4),
                _text(x + w / 2, y + 28, label, size=10.5, anchor="middle", weight="600", limit=44)]
    if kind == "loop":
        label = str(node.get("label") or "LOOP DO")
        return [_rect(x, y, w, h, fill=LOOP_BG, stroke=TEAL, sw=1.6, rx=4),
                _text(x + w / 2, y + 26, label, size=10.5, anchor="middle", weight="600", limit=44)]
    label = str(node.get("label") or str(kind or "").upper())
    return [_rect(x, y, w, h, fill=TERM_BG, stroke=TERM_STROKE, sw=1.5, rx=15),
            _text(x + w / 2, y + 20, label, size=10.5, anchor="middle", weight="700", limit=14)]
def _flow_parts(cfg: dict[str, Any]) -> tuple[list[str], float, float]:
    nodes = [n for n in (cfg.get("nodes") or []) if isinstance(n, dict) and n.get("id")]
    if not nodes:
        return [_text(MARGIN, 58, "No ST statements", size=13, fill=MUTED)], 360.0, 120.0
    ids = [str(n["id"]) for n in nodes]
    by_id = {str(n["id"]): n for n in nodes}
    edges = [e for e in (cfg.get("edges") or []) if isinstance(e, dict)
             and str(e.get("src") or "") in by_id and str(e.get("dst") or "") in by_id]
    sizes = {nid: _flow_size(by_id[nid]) for nid in ids}
    out_adj: dict[str, list[str]] = {nid: [] for nid in ids}
    indeg = {nid: 0 for nid in ids}
    for edge in edges:
        if edge.get("back_edge"):
            continue
        src, dst = str(edge["src"]), str(edge["dst"])
        out_adj[src].append(dst)
        indeg[dst] += 1
    rank = {nid: 0 for nid in ids}
    queue = sorted([nid for nid in ids if indeg[nid] == 0], key=_id_key)
    head = 0
    while head < len(queue):
        cur = queue[head]
        head += 1
        for nxt in out_adj[cur]:
            rank[nxt] = max(rank[nxt], rank[cur] + 1)
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    for _ in range(len(ids)):
        changed = False
        for edge in edges:
            if edge.get("back_edge"):
                continue
            src, dst = str(edge["src"]), str(edge["dst"])
            if rank[dst] < rank[src] + 1:
                rank[dst] = rank[src] + 1
                changed = True
        if not changed:
            break
    for eid in [nid for nid in ids if by_id[nid].get("kind") == "end"]:
        rank[eid] = max((r for k, r in rank.items() if k != eid), default=0) + 1
    max_rank = max(rank.values(), default=0)
    groups: dict[int, list[str]] = {r: [] for r in range(max_rank + 1)}
    for nid in ids:
        groups[rank[nid]].append(nid)
    for members in groups.values():
        members.sort(key=_id_key)
    gap_x, gap_y = 34.0, 38.0
    row_widths = {r: sum(sizes[i][0] for i in mem) + gap_x * max(0, len(mem) - 1)
                  for r, mem in groups.items() if mem}
    max_row_w = max(row_widths.values(), default=200.0)
    pos: dict[str, tuple[float, float, float, float]] = {}
    y = TOP
    for r in range(max_rank + 1):
        mem = groups.get(r, [])
        if not mem:
            continue
        row_h = max(sizes[nid][1] for nid in mem)
        x = MARGIN + (max_row_w - row_widths[r]) / 2.0
        for nid in mem:
            w, h = sizes[nid]
            pos[nid] = (x, y, w, h)
            x += w + gap_x
        y += row_h + gap_y
    body: list[str] = []
    labels: list[str] = []
    max_right = max(x + w for x, _, w, _ in pos.values())
    rail_x = max_right + 28.0
    back_lanes = 0
    for node in nodes:
        nid = str(node["id"])
        if node.get("kind") != "loop":
            continue
        members = [nid, *_loop_body_ids(nid, edges)]
        boxes = [pos[m] for m in members if m in pos]
        if len(boxes) < 2:
            continue
        x0, y0 = min(b[0] for b in boxes) - 10.0, min(b[1] for b in boxes) - 8.0
        x1, y1 = max(b[0] + b[2] for b in boxes) + 10.0, max(b[1] + b[3] for b in boxes) + 10.0
        body.append(_rect(x0, y0, x1 - x0, y1 - y0, fill="none", stroke=TEAL, sw=1.2, rx=10, dash="5 4"))
    for edge in edges:
        src, dst = str(edge["src"]), str(edge["dst"])
        sx, sy, sw, sh = pos[src]
        dx, dy, dw, dh = pos[dst]
        if edge.get("back_edge"):
            rx = rail_x + back_lanes * 12.0
            back_lanes += 1
            if src == dst:
                pts = [(sx + sw, sy + sh / 2 - 6), (rx, sy + sh / 2 - 6),
                       (rx, sy + sh / 2 + 6), (sx + sw + 2, sy + sh / 2 + 6)]
            else:
                pts = [(sx + sw, sy + sh / 2), (rx, sy + sh / 2), (rx, dy + dh / 2), (dx + dw, dy + dh / 2)]
            body.append(_arrow(pts, color=TEAL, dashed=True))
            continue
        label = str(edge.get("label") or "")
        mid_y = (sy + sh + dy) / 2.0
        if label in ("T", "body"):
            mid_y -= 4.0
        elif label == "F":
            mid_y += 4.0
        if dy > sy + sh + 1.0:
            points = [(sx + sw / 2, sy + sh), (sx + sw / 2, mid_y), (dx + dw / 2, mid_y), (dx + dw / 2, dy)]
            body.append(_arrow(points))
        elif dx >= sx + sw - 1.0:
            body.append(_arrow([(sx + sw, sy + sh / 2), (dx, dy + dh / 2)]))
        elif dx + dw <= sx + 1.0:
            body.append(_arrow([(sx, sy + sh / 2), (dx + dw, dy + dh / 2)]))
        else:
            rx = rail_x + back_lanes * 12.0
            back_lanes += 1
            body.append(_arrow([(sx + sw, sy + sh / 2), (rx, sy + sh / 2),
                                (rx, dy + dh / 2), (dx + dw, dy + dh / 2)]))
        if label in ("T", "F"):
            if dx + dw / 2 >= sx + sw / 2:
                lx, anchor = sx + sw / 2 + 8.0, "start"
            else:
                lx, anchor = sx + sw / 2 - 8.0, "end"
            labels.append(_text(lx, sy + sh + 14, label, size=10, fill=BLUE_TEXT, anchor=anchor, weight="700", limit=4))
    for node in nodes:
        body.extend(_draw_flow_node(node, pos[str(node["id"])]))
    body.extend(labels)
    width = max(340.0, rail_x + back_lanes * 12.0 + 42.0)
    height = y - gap_y + MARGIN
    return body, width, height
def _sm_block(sm: dict[str, Any], y0: float) -> tuple[list[str], float, float]:
    selector = str(sm.get("selector") or "")
    states = [s for s in (sm.get("states") or []) if isinstance(s, dict)]
    lead = [_text(MARGIN, y0 + 14, f"CASE {selector} OF", size=14, weight="700", limit=60)]
    if not states:
        return [*lead, _text(MARGIN, y0 + 38, "(no states)", size=11, fill=MUTED)], MARGIN + 220, y0 + 52
    count = len(states)
    cols = min(4, max(1, math.ceil(math.sqrt(count))))
    actions = {str(s.get("id") or ""): [str(x) for x in (s.get("actions") or [])] for s in states}
    max_act = max((min(len(x), 36) for vals in actions.values() for x in vals), default=8)
    max_lbl = max((len(str(s.get("label") or "")) for s in states), default=4)
    card_w = max(170.0, min(300.0, max(max_lbl * 7.0 + 28.0, max_act * 6.1 + 24.0)))
    max_actions = max((len(v) for v in actions.values()), default=1)
    card_h = max(44.0, 42.0 + max(1, max_actions) * 14.0)
    gap_x, gap_y = 148.0, 68.0
    pos: dict[str, tuple[float, float, int, int, int]] = {}
    y_top = y0 + 34.0
    for idx, state in enumerate(states):
        row, col = divmod(idx, cols)
        x = MARGIN + col * (card_w + gap_x)
        y = y_top + row * (card_h + gap_y)
        pos[str(state.get("id") or "")] = (x, y, idx, row, col)
    grid_right = MARGIN + cols * card_w + (cols - 1) * gap_x
    rail_x = grid_right + 34.0
    edge_frags, label_frags = [], []
    max_x = grid_right
    max_y = y_top
    back_lanes = 0
    for tr in sm.get("transitions") or []:
        src, dst = str(tr.get("src") or ""), str(tr.get("dst") or "")
        if src not in pos or dst not in pos:
            continue
        sx, sy, si, srow, scol = pos[src]
        dx, dy, di, drow, dcol = pos[dst]
        guard = str(tr.get("guard") or "")
        s_right, s_mid, d_mid = sx + card_w, sy + card_h / 2.0, dy + card_h / 2.0
        back = di <= si or drow < srow or (drow == srow and dcol <= scol)
        if not back and srow == drow and dcol == scol + 1:
            edge_frags.append(_arrow([(s_right, s_mid), (dx, d_mid)]))
            if guard:
                clipped = str(clip(guard, 22))
                gx = (s_right + dx) / 2.0
                bw = len(clipped) * 5.6 + 6
                label_frags.append(_rect(gx - bw / 2.0, s_mid - 17, bw, 13, fill=CANVAS, stroke=CANVAS, sw=0.5, rx=3))
                label_frags.append(_text(gx, s_mid - 7, clipped, size=9, fill=TEAL, anchor="middle", limit=22))
        elif not back and drow > srow:
            s_cx, d_cx = sx + card_w / 2.0, dx + card_w / 2.0
            mid_y = sy + card_h + gap_y / 2.0
            edge_frags.append(_arrow([(s_cx, sy + card_h), (s_cx, mid_y), (d_cx, mid_y), (d_cx, dy)]))
            if guard:
                clipped = str(clip(guard, 24))
                bw = len(clipped) * 5.6 + 6
                label_frags.append(_rect(s_cx + 5, mid_y - 15, bw, 13, fill=CANVAS, stroke=CANVAS, sw=0.5, rx=3))
                label_frags.append(_text(s_cx + 8, mid_y - 5, clipped, size=9, fill=TEAL, limit=24))
                max_x = max(max_x, s_cx + 8 + len(clipped) * 5.6)
        else:
            rx = rail_x + back_lanes * 14.0
            back_lanes += 1
            if src == dst:
                lx_end = s_right + 20.0
                pts = [(s_right, s_mid + 10), (lx_end, s_mid + 10), (lx_end, s_mid + 26), (s_right, s_mid + 26)]
            elif scol < cols - 1 and drow != srow:
                lane_y = sy + card_h + 14.0 + back_lanes * 6.0
                target_y = dy + card_h + 14.0 + back_lanes * 6.0
                max_y = max(max_y, lane_y, target_y)
                pts = [(sx + card_w * 0.72, sy + card_h), (sx + card_w * 0.72, lane_y),
                       (rx, lane_y), (rx, target_y), (dx + card_w * 0.72, target_y), (dx + card_w * 0.72, dy + card_h)]
            else:
                lane_y = dy + card_h + 14.0 + back_lanes * 6.0
                max_y = max(max_y, lane_y)
                if dcol < cols - 1:
                    pts = [(s_right, s_mid), (rx, s_mid), (rx, lane_y),
                           (dx + card_w * 0.72, lane_y), (dx + card_w * 0.72, dy + card_h)]
                else:
                    pts = [(s_right, s_mid), (rx, s_mid), (rx, d_mid), (dx + card_w, d_mid)]
            edge_frags.append(_arrow(pts))
            max_x = max(max_x, rx)
            if guard:
                lx, ly = rx + 6, (s_mid + d_mid) / 2.0 + 3
                label_frags.append(_text(lx, ly, guard, size=9, fill=TEAL, limit=26))
                max_x = max(max_x, lx + min(len(guard), 26) * 5.6)
    card_frags: list[str] = []
    bottom = max_y
    for state in states:
        key = str(state.get("id") or "")
        x, y, _, _, _ = pos[key]
        bottom = max(bottom, y + card_h)
        card_frags.append(_rect(x, y, card_w, card_h, fill=BOX, stroke=STRUCT, sw=1.4, rx=8))
        card_frags.append(_rect(x, y, card_w, 22, fill=HDR, stroke=STRUCT, sw=1.0, rx=6))
        card_frags.append(_line(x, y + 22, x + card_w, y + 22, stroke=STRUCT, sw=1.0))
        card_frags.append(_text(x + 10, y + 15, str(state.get("label") or key), size=10.5, weight="700", limit=30))
        for idx, line in enumerate(actions.get(key, [])):
            card_frags.append(_text(x + 10, y + 37 + idx * 14, line, size=9.5, limit=34))
    frags = [*edge_frags, *card_frags, *label_frags]
    return [*lead, *frags], max(max_x + MARGIN, 340.0), bottom
def render_st_cfg_svg(pou: dict[str, Any]) -> str:
    """Render an ST POU dict as a state-machine or structured flowchart SVG."""
    cfg = importlib.import_module("open_co3.st.cfg").build_st_cfg(pou)
    name = str(cfg.get("pou_name") or "ST")
    mode = str(cfg.get("mode") or "empty")
    if mode == "empty":
        body = [_text(MARGIN, 58, "No ST statements", size=13, fill=MUTED)]
        return _document(f"{name} ST CFG", 360.0, 120.0, body)
    if mode == "state_machine":
        body: list[str] = []
        cursor, width = TOP, 340.0
        for sm in cfg.get("state_machines") or []:
            if not isinstance(sm, dict):
                continue
            frags, block_w, bottom = _sm_block(sm, cursor)
            body.extend(frags)
            width = max(width, block_w)
            cursor = bottom + 34.0
        return _document(f"{name} ST CFG", width, cursor - 34.0 + MARGIN, body)
    body, width, height = _flow_parts(cfg)
    return _document(f"{name} ST CFG", width, height, body)
