"""SFC chart SVG rendering from ``ir`` SFC graph dicts (IEC 61131-3 & CODESYS).

Steps, transition crossbars, split ``[Qualifier | Action]`` blocks, alternative
and parallel divergence/convergence branches, and jump links are laid out
deterministically.  Node ids match ``ir.graphs.iter_pou_nodes`` exactly (all
steps first, then all transitions, then action nodes).
"""

from __future__ import annotations

from typing import Any

from ..ir.graphs import IdSequencer, iter_pou_nodes
from ..ir.models import PouInfo
from .svg_common import (
    MARGIN,
    STRUCTURE,
    TEXT_MUTED,
    line,
    polyline,
    rect,
    section_label,
    sim_attrs,
    svg_document,
    text,
)
from .svg_sfc_tree import (
    GAP,
    MIN_SFC_W,
    STEP_H,
    STEP_W,
    STEP_X,
    TRANS_H,
    TRANS_LABEL_LIMIT,
    TRANS_W,
    arrow_defs,
    draw_actions,
    draw_step,
    render_tree_sfc,
)


def render_sfc_svg(pou: PouInfo, *, style: str = "iec") -> str:
    """Render an SFC POU body as an SVG document (``style='iec'`` or ``'codesys'``)."""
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
        return render_tree_sfc(pou, tree, step_nodes, trans_nodes, aseq, div, style=style)

    step_ids = iter(step_nodes)
    trans_ids = iter(trans_nodes)
    subtitle = "Sequential function chart (IEC 61131-3)" if style == "iec" else "Sequential function chart (CODESYS)"
    body = [arrow_defs()]
    body.extend(section_label(MARGIN, 28, f"{pou.name} ({pou.language})", subtitle))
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
        frag, name = draw_step(center, cur_y, rec, i, nid, tg)
        step_top_y[name] = cur_y
        body.extend(frag)
        act_frag, act_h, act_right = draw_actions(center, cur_y, rec, aseq, style=style)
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
                    limit=TRANS_LABEL_LIMIT,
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
