"""SFC chart SVG rendering from ``ir`` SFC graph dicts (IEC 61131-3 Table 40/42).

Steps, transition crossbars, split ``[Qualifier | Action]`` blocks, alternative
and parallel divergence/convergence branches, and jump links are laid out
deterministically.  Node ids match ``ir.graphs.iter_pou_nodes`` exactly (all
steps first, then all transitions, then action nodes).
"""

from __future__ import annotations

from typing import Any

from ..ir.graphs import IdSequencer, iter_pou_nodes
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
ACT_GAP = 4.0
MAX_SHOWN_ACTIONS = 3
TRANS_W = 32.0
TRANS_H = 4.0
GAP = 24.0
ARM_GAP = 36.0
MIN_SFC_W = 680.0


def _arrow_defs() -> str:
    return (
        "<defs>"
        '<marker id="sfc-arrow" viewBox="0 0 10 10" refX="8" refY="5" '
        'markerWidth="6" markerHeight="6" orient="auto">'
        f'<path d="M 0 1 L 10 5 L 0 9 z" fill="{STRUCTURE}"/>'
        "</marker></defs>"
    )


def _step(cx: float, y: float, rec: dict[str, Any], index: int, nid: str, tg: str) -> tuple[list[str], str]:
    """IEC 61131-3 square step (rx=0), ACTIVE_BLUE double border when initial."""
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


def _actions(cx: float, y: float, rec: dict[str, Any], aseq: IdSequencer) -> tuple[list[str], float, float]:
    """IEC 61131-3 Table 42 split ``[Qualifier | Action]`` blocks."""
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
    out = [line(right_edge, link_y, act_x, link_y, stroke=STRUCTURE, sw=1.5)]
    if len(shown) > 1:
        spine_y0 = y + ACT_H / 2
        spine_y1 = y + (len(shown) - 1) * (ACT_H + ACT_GAP) + ACT_H / 2
        out.append(line(act_x - 10, min(link_y, spine_y0), act_x - 10, max(link_y, spine_y1), stroke=STRUCTURE, sw=1.2))
    for j, act in enumerate(shown):
        ay = y + j * (ACT_H + ACT_GAP)
        mid_y = ay + ACT_H / 2
        nid = aseq.next_node_id("sfc.action")
        qual = str(act.get("qualifier") or "").strip()
        target = str(act.get("target") or "")
        lbl = clip(_action_label(act), 32)
        out.append(f"<g{sim_attrs(node_id=nid, tag=make_tag('sfc', 'action', target))}>")
        if len(shown) > 1:
            out.append(line(act_x - 10, mid_y, act_x, mid_y, stroke=STRUCTURE, sw=1.2))
        out.append(rect(act_x, ay, total_w, ACT_H, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.2))
        out.append(line(act_x + QUAL_W, ay, act_x + QUAL_W, ay + ACT_H, stroke=STRUCTURE, sw=1.2))
        out.append(text(act_x + QUAL_W / 2, ay + 15, qual, size=10.5, anchor="middle", extra=' font-weight="600"'))
        out.append(
            text(act_x + QUAL_W + 8, ay + 15, lbl, size=10.5, extra=f' font-weight="500"{sim_attrs(tag=target)}')
        )
        out.append("</g>")
    for _ in acts[MAX_SHOWN_ACTIONS:]:
        aseq.next_node_id("sfc.action")
    used_h = len(shown) * (ACT_H + ACT_GAP) - ACT_GAP
    if len(acts) > MAX_SHOWN_ACTIONS:
        more_y = y + used_h + 14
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
    """IEC 61131-3 / CODESYS jump arrow (``▷ TARGET``)."""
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


def _render_tree_sfc(
    pou: PouInfo,
    tree: list[dict[str, Any]],
    step_nodes: list[tuple[str, str]],
    trans_nodes: list[tuple[str, str]],
    aseq: IdSequencer,
    div: int,
) -> str:
    """Render a structured SFC tree with graphical alternative/parallel branches."""
    body = [_arrow_defs()]
    body.extend(section_label(MARGIN, 28, f"{pou.name} ({pou.language})", "Sequential function chart"))
    left_ext, _ = _measure_seq(tree)
    root_cx = max(STEP_X + STEP_W / 2, MARGIN + left_ext + 12.0)
    bounds = [MIN_SFC_W, 120.0]

    def draw_seq(seq: list[dict[str, Any]], cx: float, start_y: float, connected_top: bool) -> tuple[float, bool]:
        cur_y = start_y
        prev_y = start_y
        has_prev = connected_top
        for node in seq:
            kind = node.get("kind")
            if kind == "step":
                sidx = int(node.get("step_index") or 0)
                nid, tg = step_nodes[sidx] if sidx < len(step_nodes) else ("sfc.step", "sfc.step")
                if has_prev and cur_y > prev_y:
                    body.append(line(cx, prev_y, cx, cur_y, stroke=STRUCTURE, sw=1.5))
                frag, _ = _step(cx, cur_y, node, sidx, nid, tg)
                body.extend(frag)
                act_frag, act_h, act_right = _actions(cx, cur_y, node, aseq)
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
                bounds[0] = max(bounds[0], cx + TRANS_W / 2 + 24.0 + len(cond) * 6.5)
                prev_y = cur_y + TRANS_H
                cur_y += TRANS_H + GAP
                bounds[1] = max(bounds[1], prev_y)
                has_prev = True
            elif kind == "jump":
                target = str(node.get("target") or "")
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
                bar_frag, bar_bottom = _branch_bar(arm_cxs[0], arm_cxs[-1], div_y, is_par)
                body.extend(bar_frag)
                arm_start = bar_bottom + 18.0
                continuing: list[tuple[float, float]] = []
                max_end = arm_start
                for ax, arm in zip(arm_cxs, arms, strict=False):
                    body.append(line(ax, bar_bottom, ax, arm_start, stroke=STRUCTURE, sw=1.5))
                    end_y, jumped = draw_seq(arm, ax, arm_start, True)
                    max_end = max(max_end, end_y)
                    if not jumped:
                        continuing.append((ax, end_y))
                if len(continuing) >= 2:
                    conv_y = max(ey for _, ey in continuing) + 12.0
                    for ax, ey in continuing:
                        body.append(line(ax, ey, ax, conv_y, stroke=STRUCTURE, sw=1.5))
                    bar_x0 = min(cx, continuing[0][0])
                    bar_x1 = max(cx, continuing[-1][0])
                    conv_frag, prev_y = _branch_bar(bar_x0, bar_x1, conv_y, is_par)
                    body.extend(conv_frag)
                    cur_y = prev_y + GAP
                    has_prev = True
                elif len(continuing) == 1:
                    cax, cey = continuing[0]
                    if abs(cax - cx) > 0.5:
                        turn_y = cey + 12.0
                        body.append(polyline([(cax, cey), (cax, turn_y), (cx, turn_y)], stroke=STRUCTURE, sw=1.5))
                        prev_y = turn_y
                    else:
                        prev_y = cey
                    cur_y = prev_y + GAP
                    has_prev = True
                else:
                    return max_end, True
                bounds[1] = max(bounds[1], max_end)
        return prev_y, False

    draw_seq(tree, root_cx, 66.0, False)
    if div:
        body.append(text(bounds[0] - MARGIN, 28, f"branch points: {div}", size=11, fill=TEXT_MUTED, anchor="end"))
    return svg_document(f"{pou.name} SFC", int(bounds[0]), int(bounds[1] + 24), body)


def render_sfc_svg(pou: PouInfo) -> str:
    """Render an SFC POU body as an IEC 61131-3 compliant SVG document."""
    sfc = pou.sfc or {}
    steps = list(sfc.get("steps") or [])
    transitions = list(sfc.get("transitions") or [])
    jumps = list(sfc.get("jumps") or [])
    tree = list(sfc.get("tree") or [])
    sfc_nodes = [(nid, tg) for nid, tg, _ in iter_pou_nodes(pou) if tg.startswith("sfc.")]
    step_nodes = sfc_nodes[: len(steps)]
    trans_nodes = sfc_nodes[len(steps) :]
    aseq = IdSequencer(pou.name)
    div = int(sfc.get("divergences") or 0)

    if tree:
        return _render_tree_sfc(pou, tree, step_nodes, trans_nodes, aseq, div)

    step_ids = iter(step_nodes)
    trans_ids = iter(trans_nodes)
    body = [_arrow_defs()]
    body.extend(section_label(MARGIN, 28, f"{pou.name} ({pou.language})", "Sequential function chart"))
    if not steps:
        body.append(text(MARGIN, 64, "No SFC steps decoded for this POU", size=12, fill=TEXT_MUTED))
        return svg_document(f"{pou.name} SFC", int(MIN_SFC_W), 120, body)

    center = STEP_X + STEP_W / 2
    cur_y = 66.0
    max_x = MIN_SFC_W
    step_top_y: dict[str, float] = {}
    last_bottom_y = cur_y

    for i, rec in enumerate(steps):
        nid, tg = next(step_ids)
        frag, name = _step(center, cur_y, rec, i, nid, tg)
        step_top_y[name] = cur_y
        body.extend(frag)
        act_frag, act_h, act_right = _actions(center, cur_y, rec, aseq)
        body.extend(act_frag)
        max_x = max(max_x, act_right)
        band_h = max(STEP_H, act_h)
        step_bottom = cur_y + STEP_H
        has_next = i + 1 < len(steps)
        if i < len(transitions):
            t = transitions[i]
            tnid, ttg = next(trans_ids)
            cond = str(t.get("condition") or t.get("name") or "")
            ty = cur_y + band_h + GAP
            body.append(line(center, step_bottom, center, ty + TRANS_H, stroke=STRUCTURE, sw=1.5))
            body.append(f"<g{sim_attrs(node_id=tnid, tag=ttg)}>")
            body.append(rect(center - TRANS_W / 2, ty, TRANS_W, TRANS_H, fill=STRUCTURE, rx=0))
            body.append(
                text(
                    center + TRANS_W / 2 + 10,
                    ty + 6,
                    cond,
                    size=10.5,
                    extra=f' font-weight="500"{sim_attrs(tag=cond)}',
                )
            )
            body.append("</g>")
            if has_next:
                next_y = ty + TRANS_H + GAP
                body.append(line(center, ty + TRANS_H, center, next_y, stroke=STRUCTURE, sw=1.5))
                cur_y = next_y
                last_bottom_y = next_y
            else:
                stub = 16.0 if jumps else 12.0
                body.append(line(center, ty + TRANS_H, center, ty + TRANS_H + stub, stroke=STRUCTURE, sw=1.5))
                last_bottom_y = ty + TRANS_H + stub
                cur_y = last_bottom_y + 12.0
        else:
            last_bottom_y = step_bottom
            cur_y = cur_y + band_h + GAP

    if div:
        body.append(text(max_x - MARGIN, 28, f"branch points: {div}", size=11, fill=TEXT_MUTED, anchor="end"))

    unmatched_jumps: list[dict[str, Any]] = []
    loop_idx = 0
    for jp in jumps:
        target = str(jp.get("target") or "")
        if target in step_top_y:
            ty = step_top_y[target] - 14.0
            lane_x = max(18.0, STEP_X - 44.0 - loop_idx * 16.0)
            turn_y = last_bottom_y + loop_idx * 12.0
            if loop_idx > 0:
                body.append(line(center, last_bottom_y, center, turn_y, stroke=STRUCTURE, sw=1.5))
            body.append(line(center, ty, center, step_top_y[target], stroke=STRUCTURE, sw=1.5))
            body.append(
                polyline(
                    [(center, turn_y), (lane_x, turn_y), (lane_x, ty), (center - 2, ty)],
                    stroke=STRUCTURE,
                    sw=1.5,
                    extra=f' marker-end="url(#sfc-arrow)"{sim_attrs(tag=target)}',
                )
            )
            cur_y = max(cur_y, turn_y + 12.0)
            loop_idx += 1
        else:
            unmatched_jumps.append(jp)

    for jp in unmatched_jumps:
        target = str(jp.get("target") or "")
        body.append(
            text(MARGIN, cur_y + 14, f"jump -> {target}", size=11, fill=TEXT_MUTED, extra=sim_attrs(tag=target))
        )
        cur_y += 16.0

    return svg_document(f"{pou.name} SFC", int(max_x), int(cur_y + 24), body)
