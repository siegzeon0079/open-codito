"""SFC chart SVG rendering from ``ir`` SFC graph dicts (IEC 61131-3 Table 40/42).

Steps, transition crossbars, split ``[Qualifier | Action]`` blocks, and
solid upward loop-back jump links are laid out deterministically.  Node
ids match ``ir.graphs.iter_pou_nodes`` exactly (all steps first, then
all transitions, then action nodes).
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
ACT_X = STEP_X + STEP_W + 44.0
QUAL_W = 26.0
ACT_H = 22.0
ACT_GAP = 4.0
MAX_SHOWN_ACTIONS = 3
TRANS_W = 32.0
TRANS_H = 4.0
GAP = 28.0
MIN_SFC_W = 680.0


def _arrow_defs() -> str:
    return (
        "<defs>"
        '<marker id="sfc-arrow" viewBox="0 0 10 10" refX="8" refY="5" '
        'markerWidth="6" markerHeight="6" orient="auto">'
        f'<path d="M 0 1 L 10 5 L 0 9 z" fill="{STRUCTURE}"/>'
        "</marker></defs>"
    )


def _step(y: float, rec: dict[str, Any], index: int, nid: str, tg: str) -> tuple[list[str], str]:
    """IEC 61131-3 square step (rx=0), ACTIVE_BLUE double border when initial."""
    is_init = bool(rec.get("initial"))
    stroke = ACTIVE_BLUE if is_init else STRUCTURE
    weight = "700" if is_init else "600"
    name = str(rec.get("name") or f"Step{index + 1}")
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    if is_init:
        out.append(rect(STEP_X - 4, y - 4, STEP_W + 8, STEP_H + 8, rx=0, stroke=ACTIVE_BLUE, sw=1.5))
    out.append(rect(STEP_X, y, STEP_W, STEP_H, fill=BOX_BG, stroke=stroke, rx=0, sw=1.5))
    out.append(
        text(
            STEP_X + STEP_W / 2,
            y + 24,
            name,
            size=11.5,
            anchor="middle",
            extra=f' font-weight="{weight}"{sim_attrs(tag=name)}',
        )
    )
    out.append("</g>")
    return out, name


def _action_label(act: dict[str, Any]) -> str:
    target = str(act.get("target") or "")
    dur = str(act.get("duration") or "")
    return f"{target} [{dur}]" if dur else target


def _actions(y: float, rec: dict[str, Any], aseq: IdSequencer) -> tuple[list[str], float, float]:
    """IEC 61131-3 Table 42 split ``[Qualifier | Action]`` blocks."""
    acts = list(rec.get("actions") or [])
    if not acts:
        return [], STEP_H, ACT_X
    shown = acts[:MAX_SHOWN_ACTIONS]
    max_lbl = max((len(_action_label(a)) for a in shown), default=8)
    name_w = min(220.0, max(96.0, max_lbl * 6.5 + 16.0))
    total_w = QUAL_W + name_w
    link_y = y + STEP_H / 2
    out = [line(STEP_X + STEP_W, link_y, ACT_X, link_y, stroke=STRUCTURE, sw=1.5)]
    if len(shown) > 1:
        spine_y0 = y + ACT_H / 2
        spine_y1 = y + (len(shown) - 1) * (ACT_H + ACT_GAP) + ACT_H / 2
        out.append(line(ACT_X - 10, min(link_y, spine_y0), ACT_X - 10, max(link_y, spine_y1), stroke=STRUCTURE, sw=1.2))
    for j, act in enumerate(shown):
        ay = y + j * (ACT_H + ACT_GAP)
        mid_y = ay + ACT_H / 2
        nid = aseq.next_node_id("sfc.action")
        qual = str(act.get("qualifier") or "").strip()
        target = str(act.get("target") or "")
        lbl = clip(_action_label(act), 32)
        out.append(f"<g{sim_attrs(node_id=nid, tag=make_tag('sfc', 'action', target))}>")
        if len(shown) > 1:
            out.append(line(ACT_X - 10, mid_y, ACT_X, mid_y, stroke=STRUCTURE, sw=1.2))
        out.append(rect(ACT_X, ay, total_w, ACT_H, fill=BOX_BG, stroke=STRUCTURE, rx=0, sw=1.2))
        out.append(line(ACT_X + QUAL_W, ay, ACT_X + QUAL_W, ay + ACT_H, stroke=STRUCTURE, sw=1.2))
        out.append(text(ACT_X + QUAL_W / 2, ay + 15, qual, size=10.5, anchor="middle", extra=' font-weight="600"'))
        out.append(
            text(ACT_X + QUAL_W + 8, ay + 15, lbl, size=10.5, extra=f' font-weight="500"{sim_attrs(tag=target)}')
        )
        out.append("</g>")
    # Preserve action node IDs for any hidden overflow actions.
    for _ in acts[MAX_SHOWN_ACTIONS:]:
        aseq.next_node_id("sfc.action")
    used_h = len(shown) * (ACT_H + ACT_GAP) - ACT_GAP
    if len(acts) > MAX_SHOWN_ACTIONS:
        more_y = y + used_h + 14
        out.append(text(ACT_X, more_y, f"+{len(acts) - MAX_SHOWN_ACTIONS} more", size=10, fill=TEXT_MUTED))
        used_h += 18
    return out, max(STEP_H, used_h), ACT_X + total_w + MARGIN


def render_sfc_svg(pou: PouInfo) -> str:
    """Render an SFC POU body as an IEC 61131-3 compliant SVG document."""
    sfc = pou.sfc or {}
    steps = list(sfc.get("steps") or [])
    transitions = list(sfc.get("transitions") or [])
    jumps = list(sfc.get("jumps") or [])
    sfc_nodes = [(nid, tg) for nid, tg, _ in iter_pou_nodes(pou) if tg.startswith("sfc.")]
    step_ids = iter(sfc_nodes[: len(steps)])
    trans_ids = iter(sfc_nodes[len(steps) :])
    aseq = IdSequencer(pou.name)

    body = [_arrow_defs()]
    body.extend(section_label(MARGIN, 28, f"{pou.name} ({pou.language})", "Sequential function chart"))
    div = int(sfc.get("divergences") or 0)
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
        frag, name = _step(cur_y, rec, i, nid, tg)
        step_top_y[name] = cur_y
        body.extend(frag)
        act_frag, act_h, act_right = _actions(cur_y, rec, aseq)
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
            # Entry stem into top of target step (matches first step entry).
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
