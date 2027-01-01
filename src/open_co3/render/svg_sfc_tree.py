"""Shared SFC SVG primitives and structured branch-tree renderer (IEC 61131-3 & CODESYS)."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

from ..ir.graphs import IdSequencer
from ..ir.graphs import tag as make_tag
from ..ir.models import PouInfo
from .svg_common import (
    ACTIVE_BLUE,
    BOX_BG,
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

STEP_W = 160.0
STEP_H = 40.0
STEP_X = 140.0
ACT_GAP_X = 44.0
QUAL_W = 26.0
ACT_H = 22.0
MAX_SHOWN_ACTIONS = 3
TRANS_W = 32.0
TRANS_H = 4.0
GAP = 24.0
ARM_GAP = 36.0
MIN_SFC_W = 680.0
LANE_STEP = 14.0
_IEC_QUAL_MAP = {"E": "P1", "X": "P0"}


def arrow_defs() -> str:
    return (
        "<defs>"
        '<marker id="sfc-arrow" viewBox="0 0 10 10" refX="8" refY="5" '
        'markerWidth="6" markerHeight="6" orient="auto">'
        f'<path d="M 0 1 L 10 5 L 0 9 z" fill="{STRUCTURE}"/>'
        "</marker></defs>"
    )


def map_qualifier(raw: str, style: str) -> str:
    q = raw.strip()
    return _IEC_QUAL_MAP.get(q.upper(), q) if style == "iec" else q


def draw_step(cx: float, y: float, rec: dict[str, Any], index: int, nid: str, tg: str) -> tuple[list[str], str]:
    """IEC 61131-3 Table 40 square step (rx=0), ACTIVE_BLUE double border when initial."""
    sx = cx - STEP_W / 2
    is_init = bool(rec.get("initial"))
    stroke = ACTIVE_BLUE if is_init else STRUCTURE
    weight = "700" if is_init else "600"
    name = str(rec.get("name") or f"Step{index + 1}")
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    if is_init:
        out.append(rect(sx - 4, y - 4, STEP_W + 8, STEP_H + 8, rx=0, stroke=ACTIVE_BLUE, sw=1.5))
    out.append(rect(sx, y, STEP_W, STEP_H, fill=BOX_BG, stroke=stroke, rx=0, sw=1.5))
    out.append(
        text(cx, y + 24, name, size=11.5, anchor="middle", extra=f' font-weight="{weight}"{sim_attrs(tag=name)}')
    )
    out.append("</g>")
    return out, name


def _action_label(act: dict[str, Any]) -> str:
    target = str(act.get("target") or "")
    dur = str(act.get("duration") or "")
    return f"{target} [{dur}]" if dur else target


def _actions_width(acts: list[dict[str, Any]]) -> float:
    if not acts:
        return 0.0
    shown = acts[:MAX_SHOWN_ACTIONS]
    max_lbl = max((len(_action_label(a)) for a in shown), default=8)
    return ACT_GAP_X + QUAL_W + min(220.0, max(96.0, max_lbl * 6.5 + 16.0))


def draw_actions(
    cx: float, y: float, rec: dict[str, Any], aseq: IdSequencer, *, style: str = "iec"
) -> tuple[list[str], float, float]:
    """IEC 61131-3 Table 42 concatenated ``[Qualifier | Action]`` blocks."""
    acts = list(rec.get("actions") or [])
    right_edge = cx + STEP_W / 2
    act_x = right_edge + ACT_GAP_X
    if not acts:
        return [], STEP_H, right_edge + MARGIN
    shown = acts[:MAX_SHOWN_ACTIONS]
    max_lbl = max((len(_action_label(a)) for a in shown), default=8)
    name_w = min(220.0, max(96.0, max_lbl * 6.5 + 16.0))
    total_w = QUAL_W + name_w
    link_y = y + STEP_H / 2
    top_y = link_y - ACT_H / 2
    out = [line(right_edge, link_y, act_x, link_y, stroke=STRUCTURE, sw=1.5)]
    for j, act in enumerate(shown):
        ay = top_y + j * ACT_H
        nid = aseq.next_node_id("sfc.action")
        qual = map_qualifier(str(act.get("qualifier") or ""), style)
        target = str(act.get("target") or "")
        lbl = clip(_action_label(act), 32)
        out.append(f"<g{sim_attrs(node_id=nid, tag=make_tag('sfc', 'action', target))}>")
        out.append(rect(act_x, ay, total_w, ACT_H, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.2))
        out.append(line(act_x + QUAL_W, ay, act_x + QUAL_W, ay + ACT_H, stroke=STRUCTURE, sw=1.2))
        out.append(text(act_x + QUAL_W / 2, ay + 15, qual, size=10.5, anchor="middle", extra=' font-weight="600"'))
        out.append(
            text(act_x + QUAL_W + 8, ay + 15, lbl, size=10.5, extra=f' font-weight="500"{sim_attrs(tag=target)}')
        )
        out.append("</g>")
    for _ in acts[MAX_SHOWN_ACTIONS:]:
        aseq.next_node_id("sfc.action")
    used_h = (top_y - y) + len(shown) * ACT_H
    if len(acts) > MAX_SHOWN_ACTIONS:
        more_y = top_y + len(shown) * ACT_H + 14
        out.append(text(act_x, more_y, f"+{len(acts) - MAX_SHOWN_ACTIONS} more", size=10, fill=TEXT_MUTED))
        used_h += 18
    return out, max(STEP_H, used_h), act_x + total_w + MARGIN


def _measure_seq(seq: list[dict[str, Any]]) -> tuple[float, float]:
    """Return ``(left_extent, right_extent)`` around a sequence's center ``cx``."""
    left, right = 24.0, 64.0
    for node in seq:
        kind = node.get("kind")
        if kind == "step":
            left = max(left, STEP_W / 2)
            right = max(right, STEP_W / 2 + _actions_width(list(node.get("actions") or [])))
        elif kind == "transition":
            cond = str(node.get("condition") or node.get("name") or "")
            left = max(left, TRANS_W / 2)
            right = max(right, TRANS_W / 2 + 16.0 + len(cond) * 6.5)
        elif kind == "jump":
            tgt = str(node.get("target") or "")
            right = max(right, 22.0 + len(tgt) * 6.5)
        elif kind == "branch":
            arms = [a for a in (node.get("arms") or []) if a]
            if arms:
                spans = [_measure_seq(a) for a in arms]
                left = max(left, spans[0][0])
                dx = 0.0
                for k in range(1, len(spans)):
                    dx += spans[k - 1][1] + ARM_GAP + spans[k][0]
                right = max(right, dx + spans[-1][1])
    return left, right


def _jump_glyph(cx: float, y: float, target: str) -> list[str]:
    """CODESYS / PLCopen jump arrow (``▷ TARGET``)."""
    pts = f"{cx + 2:.1f},{y - 4.5:.1f} {cx + 11:.1f},{y:.1f} {cx + 2:.1f},{y + 4.5:.1f}"
    return [
        f'<polygon points="{pts}" fill="{BOX_BG}" stroke="{STRUCTURE}" stroke-width="1.4" class="sfc-jump"/>',
        text(cx + 16.0, y + 4.0, target, size=10.5, extra=f' font-weight="600"{sim_attrs(tag=target)}'),
    ]


def _branch_bar(x0: float, x1: float, y: float, is_par: bool) -> tuple[list[str], float]:
    """Draw a single (alternative) or double (parallel) horizontal SFC branch bar."""
    extra = f' class="{"sfc-parallel-bar" if is_par else "sfc-alt-bar"}"'
    out = [line(x0, y, x1, y, stroke=STRUCTURE, sw=1.8, extra=extra)]
    if is_par:
        out.append(line(x0, y + 4.0, x1, y + 4.0, stroke=STRUCTURE, sw=1.8, extra=extra))
        return out, y + 4.0
    return out, y


def _merge_x_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged = [ordered[0]]
    for x0, x1 in ordered[1:]:
        if x0 <= merged[-1][1] + 2.0:
            merged[-1] = (merged[-1][0], max(merged[-1][1], x1))
        else:
            merged.append((x0, x1))
    return merged


def _h_crosses_box(y: float, x0: float, x1: float, boxes: list[tuple[float, float, float, float]]) -> int:
    lo, hi = min(x0, x1), max(x0, x1)
    return sum(1 for bx0, by0, bx1, by1 in boxes if by0 - 2 <= y <= by1 + 2 and bx1 > lo + 2 and bx0 < hi - 2)


def _h_crosses_spine(y: float, x0: float, x1: float, spines: list[tuple[float, float, float]]) -> int:
    lo, hi = min(x0, x1), max(x0, x1)
    return sum(1 for sx, sy0, sy1 in spines if sy0 + 2 < y < sy1 - 2 and lo + 2 < sx < hi - 2)


def _route_iec_jumps(
    deferred: list[tuple[float, float, str]],
    step_pos: dict[str, tuple[float, float]],
    obstacles: list[tuple[float, float, float, float]],
    spines: list[tuple[float, float, float]],
    bounds: list[float],
) -> list[str]:
    """Route IEC 61131-3 loop-back arrows in nearest obstacle-free corridors."""
    out: list[str] = []
    placed_v: list[tuple[float, float, float]] = []
    placed_h: list[tuple[float, float, float]] = []
    used_xs: list[float] = []
    seen_drop_ys: dict[int, int] = {}

    def _span_key(item: tuple[float, float, str]) -> float:
        _, jy, tgt = item
        return abs(step_pos[tgt][1] - jy) if tgt in step_pos else 1e9

    for jx, jy, target in sorted(deferred, key=_span_key):
        if target not in step_pos:
            out.append(line(jx, jy, jx + 2.0, jy, stroke=STRUCTURE, sw=1.5))
            out.extend(_jump_glyph(jx, jy, target))
            bounds[0] = max(bounds[0], jx + 28.0 + len(target) * 6.5)
            continue

        tx, ty = step_pos[target]
        entry_y = ty - 14.0
        yk = round(jy)
        dup = seen_drop_ys.get(yk, 0)
        seen_drop_ys[yk] = dup + 1
        drop_y = jy + 4.0 + dup * 8.0
        y_lo, y_hi = min(entry_y, drop_y), max(entry_y, drop_y)

        span_obs = [(x0, x1) for x0, y0, x1, y1 in obstacles if y1 >= y_lo - 4 and y0 <= y_hi + 4]
        merged = _merge_x_intervals(span_obs)
        cands: list[float] = []
        if merged:
            lx = merged[0][0] - 18.0
            while any(abs(lx - ux) < 10.0 for ux in used_xs):
                lx -= LANE_STEP
            if lx >= 10.0:
                cands.append(lx)
            rx = merged[-1][1] + 18.0
            while any(abs(rx - ux) < 10.0 for ux in used_xs):
                rx += LANE_STEP
            cands.append(rx)
            for (_, gx0), (gx1, _) in pairwise(merged):
                if gx1 - gx0 >= 22.0:
                    mid = gx1 - 14.0
                    while any(abs(mid - ux) < 10.0 for ux in used_xs) and mid > gx0 + 10.0:
                        mid -= LANE_STEP
                    if gx0 + 8.0 <= mid <= gx1 - 8.0:
                        cands.append(mid)
        if not cands:
            cands = [max(10.0, min(jx, tx) - STEP_W / 2 - 18.0)]

        scored = []
        for lx in cands:
            sp = _h_crosses_spine(drop_y, jx, lx, spines) + _h_crosses_spine(entry_y, lx, tx, spines)
            bx = _h_crosses_box(drop_y, jx, lx, obstacles) + _h_crosses_box(entry_y, lx, tx, obstacles)
            vc = sum(1 for hx0, hx1, hy in placed_h if y_lo < hy < y_hi and min(hx0, hx1) < lx < max(hx0, hx1))
            hc = sum(
                1
                for vx, vy0, vy1 in placed_v
                if (vy0 < drop_y < vy1 and min(jx, lx) < vx < max(jx, lx))
                or (vy0 < entry_y < vy1 and min(lx, tx) < vx < max(lx, tx))
            )
            scored.append(((sp, bx, vc + hc, abs(jx - lx) + abs(tx - lx)), lx))
        lane_x = min(scored)[1]
        used_xs.append(lane_x)
        placed_v.append((lane_x, y_lo, y_hi))
        placed_h.extend([(jx, lane_x, drop_y), (lane_x, tx, entry_y)])
        end_x = tx - 2.0 if lane_x < tx else tx + 2.0
        out.append(line(tx, entry_y, tx, ty, stroke=STRUCTURE, sw=1.5))
        out.append(
            polyline(
                [(jx, jy), (jx, drop_y), (lane_x, drop_y), (lane_x, entry_y), (end_x, entry_y)],
                stroke=STRUCTURE,
                sw=1.5,
                extra=f' marker-end="url(#sfc-arrow)" class="sfc-iec-jump"{sim_attrs(tag=target)}',
            )
        )
        bounds[0] = max(bounds[0], lane_x + MARGIN)
        bounds[1] = max(bounds[1], drop_y + 12.0)
    return out


def render_tree_sfc(
    pou: PouInfo,
    tree: list[dict[str, Any]],
    step_nodes: list[tuple[str, str]],
    trans_nodes: list[tuple[str, str]],
    aseq: IdSequencer,
    div: int,
    *,
    style: str = "iec",
) -> str:
    """Render a structured SFC tree in strict IEC 61131-3 or CODESYS notation."""
    subtitle = "Sequential function chart (IEC 61131-3)" if style == "iec" else "Sequential function chart (CODESYS)"
    body = [arrow_defs()]
    body.extend(section_label(MARGIN, 28, f"{pou.name} ({pou.language})", subtitle))
    left_ext, _ = _measure_seq(tree)
    gutter = 42.0 if style == "iec" else 0.0
    root_cx = max(STEP_X + STEP_W / 2, MARGIN + gutter + left_ext + 12.0)
    bounds = [MIN_SFC_W, 120.0]
    step_pos: dict[str, tuple[float, float]] = {}
    deferred_jumps: list[tuple[float, float, str]] = []
    obstacles: list[tuple[float, float, float, float]] = []
    spines: list[tuple[float, float, float]] = []

    def draw_seq(seq: list[dict[str, Any]], cx: float, start_y: float, connected_top: bool) -> tuple[float, bool]:
        cur_y = start_y
        prev_y = start_y
        has_prev = connected_top
        for idx, node in enumerate(seq):
            kind = node.get("kind")
            if kind == "step":
                sidx = int(node.get("step_index") or 0)
                nid, tg = step_nodes[sidx] if sidx < len(step_nodes) else ("sfc.step", "sfc.step")
                if has_prev and cur_y > prev_y:
                    body.append(line(cx, prev_y, cx, cur_y, stroke=STRUCTURE, sw=1.5))
                    spines.append((cx, prev_y, cur_y))
                frag, name = draw_step(cx, cur_y, node, sidx, nid, tg)
                step_pos[name] = (cx, cur_y)
                obstacles.append((cx - STEP_W / 2, cur_y, cx + STEP_W / 2, cur_y + STEP_H))
                body.extend(frag)
                act_frag, act_h, act_right = draw_actions(cx, cur_y, node, aseq, style=style)
                if act_frag:
                    obstacles.append((cx + STEP_W / 2, cur_y, act_right - MARGIN, cur_y + act_h))
                body.extend(act_frag)
                bounds[0] = max(bounds[0], act_right)
                prev_y = cur_y + STEP_H
                cur_y += max(STEP_H, act_h) + GAP
                bounds[1] = max(bounds[1], prev_y)
                has_prev = True
            elif kind == "transition":
                tidx = int(node.get("trans_index") or 0)
                tnid, ttg = trans_nodes[tidx] if tidx < len(trans_nodes) else ("sfc.trans", "sfc.transition")
                cond = str(node.get("condition") or node.get("name") or "")
                if has_prev and cur_y > prev_y:
                    body.append(line(cx, prev_y, cx, cur_y, stroke=STRUCTURE, sw=1.5))
                    spines.append((cx, prev_y, cur_y))
                body.append(f"<g{sim_attrs(node_id=tnid, tag=ttg)}>")
                body.append(rect(cx - TRANS_W / 2, cur_y, TRANS_W, TRANS_H, fill=STRUCTURE, rx=0))
                body.append(
                    text(
                        cx + TRANS_W / 2 + 10,
                        cur_y + 6,
                        cond,
                        size=10.5,
                        extra=f' font-weight="500"{sim_attrs(tag=cond)}',
                    )
                )
                body.append("</g>")
                tw = cx + TRANS_W / 2 + 16.0 + len(cond) * 6.5
                obstacles.append((cx - TRANS_W / 2, cur_y - 4.0, tw, cur_y + 10.0))
                bounds[0] = max(bounds[0], tw + 8.0)
                prev_y = cur_y + TRANS_H
                cur_y += TRANS_H + GAP
                bounds[1] = max(bounds[1], prev_y)
                has_prev = True
            elif kind == "jump":
                target = str(node.get("target") or "")
                if style == "iec":
                    if has_prev and cur_y > prev_y:
                        body.append(line(cx, prev_y, cx, cur_y, stroke=STRUCTURE, sw=1.5))
                    spines.append((cx, prev_y, cur_y + 20.0))
                    deferred_jumps.append((cx, cur_y, target))
                    bounds[1] = max(bounds[1], cur_y + 16.0)
                    return cur_y + 16.0, True
                jy = cur_y + 4.0
                if has_prev and jy > prev_y:
                    body.append(line(cx, prev_y, cx, jy, stroke=STRUCTURE, sw=1.5))
                body.append(line(cx, jy, cx + 2.0, jy, stroke=STRUCTURE, sw=1.5))
                body.extend(_jump_glyph(cx, jy, target))
                bounds[0] = max(bounds[0], cx + 28.0 + len(target) * 6.5)
                bounds[1] = max(bounds[1], jy + 16.0)
                return jy + 16.0, True
            elif kind == "branch":
                arms = [a for a in (node.get("arms") or []) if a]
                if not arms:
                    continue
                is_par = bool(node.get("parallel"))
                spans = [_measure_seq(a) for a in arms]
                arm_cxs = [cx]
                for k in range(1, len(arms)):
                    arm_cxs.append(arm_cxs[-1] + spans[k - 1][1] + ARM_GAP + spans[k][0])
                div_y = cur_y
                if has_prev and div_y > prev_y:
                    body.append(line(cx, prev_y, cx, div_y, stroke=STRUCTURE, sw=1.5))
                    spines.append((cx, prev_y, div_y))
                bar_frag, bar_bottom = _branch_bar(arm_cxs[0], arm_cxs[-1], div_y, is_par)
                body.extend(bar_frag)
                obstacles.append((arm_cxs[0], div_y - 2.0, arm_cxs[-1], bar_bottom + 2.0))
                arm_start = bar_bottom + 18.0
                continuing: list[tuple[float, float]] = []
                max_end = arm_start
                for ax, arm in zip(arm_cxs, arms, strict=False):
                    body.append(line(ax, bar_bottom, ax, arm_start, stroke=STRUCTURE, sw=1.5))
                    spines.append((ax, bar_bottom, arm_start))
                    end_y, jumped = draw_seq(arm, ax, arm_start, True)
                    max_end = max(max_end, end_y)
                    if not jumped:
                        continuing.append((ax, end_y))
                next_kind = seq[idx + 1].get("kind") if idx + 1 < len(seq) else ""
                if len(continuing) >= 2:
                    conv_y = max_end + 12.0
                    for ax, ey in continuing:
                        body.append(line(ax, ey, ax, conv_y, stroke=STRUCTURE, sw=1.5))
                        spines.append((ax, ey, conv_y))
                    bar_x0 = min(cx, continuing[0][0])
                    bar_x1 = max(cx, continuing[-1][0])
                    conv_frag, prev_y = _branch_bar(bar_x0, bar_x1, conv_y, is_par)
                    body.extend(conv_frag)
                    obstacles.append((bar_x0, conv_y - 2.0, bar_x1, prev_y + 2.0))
                    cur_y = prev_y + GAP
                    has_prev = True
                elif len(continuing) == 1:
                    cax, cey = continuing[0]
                    if abs(cax - cx) > 0.5:
                        turn_y = max(cey, max_end) + 12.0
                        body.append(polyline([(cax, cey), (cax, turn_y), (cx, turn_y)], stroke=STRUCTURE, sw=1.5))
                        prev_y = turn_y
                    else:
                        prev_y = cey
                    cur_y = prev_y + GAP if next_kind == "jump" else max(prev_y + GAP, max_end + 8.0)
                    has_prev = True
                else:
                    return max_end, True
                bounds[1] = max(bounds[1], max_end)
        return prev_y, False

    draw_seq(tree, root_cx, 66.0, False)
    if deferred_jumps:
        body.extend(_route_iec_jumps(deferred_jumps, step_pos, obstacles, spines, bounds))
    if div:
        body.append(text(bounds[0] - MARGIN, 28, f"branch points: {div}", size=11, fill=TEXT_MUTED, anchor="end"))
    return svg_document(f"{pou.name} SFC", int(bounds[0]), int(bounds[1] + 24), body)
