"""SFC chart SVG rendering from ``ir`` SFC graph dicts.

Steps, transitions, attached action blocks and jumps are laid out as a
deterministic vertical chart; the initial step carries the ISA-101
double border.  Node ids match ``ir.graphs.iter_pou_nodes`` exactly
(all steps first, then all transitions), preserving id parity with the
JSON graph seams.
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
    STRUCTURE,
    STRUCTURE_LIGHT,
    TEXT_MUTED,
    line,
    rect,
    section_label,
    sim_attrs,
    svg_document,
    text,
)

STEP_W = 200.0
STEP_H = 52.0
STEP_X = 160.0
ACT_X = 430.0
ACT_W = 170.0
TRANS_W = 84.0
GAP = 34.0
SFC_W = 640


def _step(
    y: float, rec: dict[str, Any], index: int, nid: str, tg: str
) -> tuple[list[str], float]:
    """One step box (double border when initial) plus attached action rows."""
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    out.append(rect(STEP_X, y, STEP_W, STEP_H, rx=8))
    if rec.get("initial"):
        out.append(rect(STEP_X - 5, y - 5, STEP_W + 10, STEP_H + 10, rx=10, stroke=ACTIVE_TEAL))
    name = str(rec.get("name") or f"Step{index + 1}")
    out.append(text(STEP_X + STEP_W / 2, y + 32, name, size=14, anchor="middle", extra=sim_attrs(tag=name)))
    out.append("</g>")
    return out, name


def _actions(y: float, rec: dict[str, Any], aseq: IdSequencer) -> list[str]:
    """Action blocks attached to the right of a step (qualifier + target)."""
    out: list[str] = []
    for j, act in enumerate(rec.get("actions") or []):
        ay = y + j * 24
        nid = aseq.next_node_id("sfc.action")
        target = str(act.get("target") or "")
        out.append(f"<g{sim_attrs(node_id=nid, tag=make_tag('sfc', 'action', target))}>")
        out.append(line(STEP_X + STEP_W, ay + 14, ACT_X, ay + 14, stroke=STRUCTURE_LIGHT))
        out.append(rect(ACT_X, ay + 2, ACT_W, 20, stroke=STRUCTURE_LIGHT, rx=3))
        label = f"{act.get('qualifier', '')} {target}".strip()
        if act.get("duration"):
            label += f" [{act['duration']}]"
        out.append(text(ACT_X + 8, ay + 16, label, size=10, extra=sim_attrs(tag=target)))
        out.append("</g>")
    return out


def render_sfc_svg(pou: PouInfo) -> str:
    """Render an SFC POU body as an ISA-101.01 SVG document."""
    sfc = pou.sfc or {}
    steps = list(sfc.get("steps") or [])
    transitions = list(sfc.get("transitions") or [])
    jumps = list(sfc.get("jumps") or [])
    sfc_nodes = [(nid, tg) for nid, tg, _ in iter_pou_nodes(pou) if tg.startswith("sfc.")]
    step_ids = iter(sfc_nodes[: len(steps)])
    trans_ids = iter(sfc_nodes[len(steps) :])
    aseq = IdSequencer(pou.name)

    body = section_label(MARGIN, 28, f"{pou.name} ({pou.language})", "Sequential function chart")
    div = int(sfc.get("divergences") or 0)
    if div:
        body.append(text(SFC_W - MARGIN, 28, f"branch points: {div}", size=11, fill=TEXT_MUTED, anchor="end"))

    if not steps:
        body.append(text(MARGIN, 64, "No SFC steps decoded for this POU", size=12, fill=TEXT_MUTED))
        return svg_document(f"{pou.name} SFC", SFC_W, 120, body)

    center = STEP_X + STEP_W / 2
    cur_y = 56.0
    for i, rec in enumerate(steps):
        nid, tg = next(step_ids)
        frag, _name = _step(cur_y, rec, i, nid, tg)
        body.extend(frag)
        body.extend(_actions(cur_y, rec, aseq))
        band_h = max(STEP_H, 24.0 * len(rec.get("actions") or []))
        if i < len(transitions):
            t = transitions[i]
            tnid, ttg = next(trans_ids)
            cond = str(t.get("condition") or t.get("name") or "")
            ty = cur_y + band_h + GAP
            body.append(line(center, cur_y + band_h, center, ty))
            body.append(f"<g{sim_attrs(node_id=tnid, tag=ttg)}>")
            body.append(rect(center - TRANS_W / 2, ty, TRANS_W, 14, fill=STRUCTURE))
            body.append(text(center + TRANS_W / 2 + 8, ty + 11, cond, size=11, extra=sim_attrs(tag=cond)))
            body.append("</g>")
            body.append(line(center, ty + 14, center, ty + 14 + GAP))
            cur_y = ty + 14 + GAP
        else:
            cur_y += band_h + GAP

    for jp in jumps:
        body.append(
            text(
                MARGIN,
                cur_y + 16,
                f"jump -> {jp.get('target') or ''}",
                size=11,
                fill=ACTIVE_BLUE,
                extra=sim_attrs(tag=jp.get("target")),
            )
        )
        cur_y += 16
    return svg_document(f"{pou.name} SFC", SFC_W, int(cur_y + 40), body)
