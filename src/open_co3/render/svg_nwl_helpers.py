"""Shared display helpers for NWL/FBD box, contact, and coil rendering."""

from __future__ import annotations

import re
from typing import Any

from .svg_common import BOX_BG, BOX_HDR, COIL_MOD, STRUCTURE, TEXT_MUTED, clip, line, rect, sim_attrs, text

TAG_CLIP = 34
MIN_LAD_WIDTH = 920.0
RAIL_L = 32.0
FANOUT_ROW_H = 48.0
BOX_HDR_H = 24
PIN_H = 20
_Q_OUT_FBS = {"TON", "TOF", "TP", "CTU", "CTD", "R_TRIG", "F_TRIG"}
_Q1_OUT_FBS = {"SR", "RS"}
_COIL_MODS = {
    "SET": "S", "S": "S", "RESET": "R", "R": "R",
    "NEG": "/", "NOT": "/", "P": "P", "R_TRIG": "P", "N": "N", "F_TRIG": "N",
}
_CONTACT_MODS = {"P": "P", "R_TRIG": "P", "N": "N", "F_TRIG": "N"}


def _segment(x0: float, y0: float, x1: float, y1: float, wid: str) -> str:
    """A rung wire segment with its deterministic ``data-sim-wire-id``."""
    return line(x0, y0, x1, y1, extra=sim_attrs(wire_id=wid))


def _box_pins(rec: dict[str, Any]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    raw_in = list((rec.get("inputs") or {}).items())
    raw_out = list((rec.get("outputs") or {}).items())
    inputs = [(str(k), str(v or "")) for k, v in raw_in if str(k).upper() != "EN"]
    outputs = [(str(k), str(v or "")) for k, v in raw_out if str(k).upper() != "ENO"]
    en_op = next((str(v or "") for k, v in raw_in if str(k).upper() == "EN"), "")
    eno_op = next((str(v or "") for k, v in raw_out if str(k).upper() == "ENO"), "")
    is_exec = str(rec.get("box_type") or "").upper() == "EXECUTE"
    if rec.get("en") or is_exec or any(str(k).upper() == "EN" for k, _ in raw_in):
        inputs.insert(0, ("EN", en_op))
    if rec.get("eno") or is_exec or any(str(k).upper() == "ENO" for k, _ in raw_out):
        outputs.insert(0, ("ENO", eno_op))
    existing_out = {p.upper() for p, _ in outputs}
    for pname in rec.get("output_pins") or []:
        if str(pname).upper() not in existing_out:
            outputs.append((str(pname), ""))
            existing_out.add(str(pname).upper())
    if not outputs:
        box_type = str(rec.get("box_type") or "").upper()
        if box_type in _Q_OUT_FBS:
            outputs.append(("Q", ""))
        elif box_type == "CTUD":
            outputs.append(("QU", ""))
        elif box_type in _Q1_OUT_FBS:
            outputs.append(("Q1", ""))
    return inputs, outputs


def _skip_pin_operand(pin: str, operand: str) -> bool:
    return pin.upper() in ("EN", "ENO") and (operand.upper() in ("", "RAIL") or "(" in operand)


def _operand_width(pins: list[tuple[str, str]]) -> float:
    max_chars = max((len(clip(op, TAG_CLIP)) for pin, op in pins if op and not _skip_pin_operand(pin, op)), default=0)
    return max_chars * 6.4 + 26.0 if max_chars else 0.0


def _is_negated(rec: dict[str, Any]) -> bool:
    return str(rec.get("kind") or "NO").upper() in ("NC", "NOT")


def _condition_operand(value: object) -> tuple[str, bool]:
    condition = str(value or "").strip()
    if condition.upper().startswith("NOT "):
        return condition[4:].strip(), True
    return condition, False


def _st_snippet_lines(rec: dict[str, Any]) -> list[str]:
    if str(rec.get("box_type") or "").upper() != "EXECUTE":
        return []
    raw = rec.get("st_snippet")
    if not isinstance(raw, str) or not raw.strip():
        return []
    lines = [ln.expandtabs(4) for ln in raw.strip().splitlines()]
    return lines[:10] + (["..."] if len(lines) > 10 else [])


def _box_width(
    rec: dict[str, Any], inputs: list[tuple[str, str]], outputs: list[tuple[str, str]]
) -> float:
    box_type = str(rec.get("box_type") or "FB")
    max_in = max((len(pin) for pin, _ in inputs), default=0)
    max_out = max((len(pin) for pin, _ in outputs), default=0)
    snippet_width = max((len(clip(item, 48)) * 6.2 + 20 for item in _st_snippet_lines(rec)), default=0)
    base_width = min(340.0, max(140.0, len(box_type) * 7.8 + 24.0, (max_in + max_out) * 6.5 + 32.0))
    return max(base_width, min(420.0, snippet_width))


def _st_snippet_elements(rec: dict[str, Any], x: float, y: float) -> list[str]:
    return [
        text(x, y + 12 + index * 14, line_text, size=10)
        for index, line_text in enumerate(_st_snippet_lines(rec))
    ]


def _st_snippet_height(rec: dict[str, Any]) -> int:
    lines = _st_snippet_lines(rec)
    return len(lines) * 14 + 6 if lines else 0


def _box_extents(rec: dict[str, Any]) -> tuple[float, float]:
    """Return ``(above_ry, below_ry)`` vertical extents for an IEC box."""
    inputs, outputs = _box_pins(rec)
    rows = max(1, max(len(inputs), len(outputs)))
    bh = BOX_HDR_H + rows * PIN_H + 8 + _st_snippet_height(rec)
    above = float(BOX_HDR_H + 12 + (14 if rec.get("instance") else 0))
    below = float(bh - (BOX_HDR_H + 12))
    return above, max(below, 18.0)


def _box(
    bx: float, ry: float, box_w: float, rec: dict[str, Any], nid: str, tg: str,
    in0_wired: bool = True, out0_wired: bool = True, prev_nid: str = "rail",
) -> list[str]:
    """IEC 61131-3 FB/operator box with shaded header and external operand tags."""
    inputs, outputs = _box_pins(rec)
    rows = max(1, max(len(inputs), len(outputs)))
    bh = BOX_HDR_H + rows * PIN_H + 8 + _st_snippet_height(rec)
    by = ry - BOX_HDR_H - 12  # Align EN/ENO (row 0) dead flush with rung wire ry.
    box_type = str(rec.get("box_type") or "FB")
    hdr_limit = max(8, int((box_w - 16.0) / 7.2))
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    if rec.get("instance"):
        out.append(text(bx + box_w / 2, by - 6, str(rec["instance"]), size=10, fill=TEXT_MUTED, anchor="middle"))
    out.append(rect(bx, by, box_w, bh, fill=BOX_BG, rx=0, sw=1.5))
    out.append(rect(bx, by, box_w, BOX_HDR_H, fill=BOX_HDR, rx=0, sw=1.0))
    out.append(line(bx, by + BOX_HDR_H, bx + box_w, by + BOX_HDR_H, sw=1))
    hdr_lbl = clip(box_type, hdr_limit)
    out.append(text(bx + box_w / 2, by + 16, hdr_lbl, size=12, anchor="middle", extra=' font-weight="700"'))
    for i, (pin, operand) in enumerate(inputs):
        py = by + BOX_HDR_H + 12 + i * PIN_H
        out.append(line(bx, py, bx - 10, py, sw=1.5))
        out.append(text(bx + 7, py + 4, pin, size=10))
        if not operand or _skip_pin_operand(pin, operand):
            continue
        if i == 0 and in0_wired and (prev_nid != "rail" or operand.upper() == "RAIL" or pin.upper() == "EN"):
            continue
        iy = py - 6 if (i == 0 and in0_wired) else py + 4
        out.append(text(bx - 14, iy, clip(operand, TAG_CLIP), size=10, anchor="end", extra=sim_attrs(tag=operand)))
    for i, (pin, operand) in enumerate(outputs):
        py = by + BOX_HDR_H + 12 + i * PIN_H
        out.append(line(bx + box_w, py, bx + box_w + 10, py, sw=1.5))
        out.append(text(bx + box_w - 7, py + 4, pin, size=10, anchor="end"))
        if operand and not _skip_pin_operand(pin, operand):
            oy = py - 6 if (i == 0 and out0_wired) else py + 4
            out.append(
                text(
                    bx + box_w + 14, oy, clip(operand, TAG_CLIP),
                    size=10, anchor="start", extra=sim_attrs(tag=operand),
                )
            )
    out.extend(_st_snippet_elements(rec, bx + 8, by + BOX_HDR_H + rows * PIN_H + 2))
    out.append("</g>")
    return out


def _branch_inputs(net: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        (str(group.get("mode") or "").upper(), str(value or "").strip())
        for group in net.get("parallel_branches") or []
        for value in (group.get("branches") or [])
        if str(value or "").strip()
    ]


def _branch_contact(x: float, y: float, value: str, *, tag: str) -> list[str]:
    operand, negated = _condition_operand(value)
    out = [
        line(x - 12, y - 12, x - 12, y + 12, stroke=STRUCTURE, sw=2),
        line(x + 12, y - 12, x + 12, y + 12, stroke=STRUCTURE, sw=2),
    ]
    if negated:
        out.append(line(x - 11, y + 11, x + 11, y - 11, stroke=STRUCTURE, sw=1.5))
    out.append(text(x, y - 20, clip(operand, 26), size=11, anchor="middle", extra=sim_attrs(tag=tag)))
    return out


def _contact(cx: float, ry: float, rec: dict[str, Any], nid: str, tg: str) -> list[str]:
    """IEC 61131-3 contact: flush 24px vertical bars, slash for NC, P/N for edges."""
    kind = str(rec.get("kind") or "NO").upper()
    operand = str(rec.get("operand") or "")
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    out.append(line(cx - 12, ry - 12, cx - 12, ry + 12, sw=2))
    out.append(line(cx + 12, ry - 12, cx + 12, ry + 12, sw=2))
    if kind in ("NC", "NOT"):
        out.append(line(cx - 11, ry + 11, cx + 11, ry - 11, sw=1.5))
    elif kind in _CONTACT_MODS:
        out.append(text(cx, ry + 4, _CONTACT_MODS[kind], size=11, fill=COIL_MOD, anchor="middle"))
    out.append(text(cx, ry - 20, clip(operand, TAG_CLIP), size=11, anchor="middle", extra=sim_attrs(tag=operand)))
    out.append("</g>")
    return out


def _coil(cx: float, ry: float, rec: dict[str, Any], nid: str, tg: str) -> list[str]:
    """IEC 61131-3 coil: twin curved arcs with modifier letter centered inside."""
    kind = str(rec.get("kind") or "OUT").upper()
    operand = str(rec.get("operand") or "")
    mod = _COIL_MODS.get(kind, "")
    arc = f'fill="none" stroke="{STRUCTURE}" stroke-width="2"'
    out = [f"<g{sim_attrs(node_id=nid, tag=tg)}>"]
    out.append(f'<path d="M {cx - 9:.0f} {ry - 12:.0f} q -10 12 0 24" {arc}/>')
    out.append(f'<path d="M {cx + 9:.0f} {ry - 12:.0f} q 10 12 0 24" {arc}/>')
    if mod:
        out.append(text(cx, ry + 4, mod, size=11, fill=COIL_MOD, anchor="middle"))
    out.append(text(cx, ry - 20, clip(operand, TAG_CLIP), size=11, anchor="middle", extra=sim_attrs(tag=operand)))
    out.append("</g>")
    return out


def _jump_coil(cx: float, ry: float, rec: dict[str, Any], nid: str, tg: str) -> list[str]:
    """IEC 61131-3 Table 50 / CODESYS LD conditional jump (``▶ Label``)."""
    operand = str(rec.get("operand") or "")
    pts = f"{cx - 10:.0f},{ry - 6:.0f} {cx:.0f},{ry:.0f} {cx - 10:.0f},{ry + 6:.0f}"
    return [
        f"<g{sim_attrs(node_id=nid, tag=tg)}>",
        f'<polygon points="{pts}" fill="{STRUCTURE}" stroke="{STRUCTURE}" stroke-width="1" class="ld-jump"/>',
        text(cx + 6, ry + 4, clip(operand, TAG_CLIP), size=11, extra=f' font-weight="600"{sim_attrs(tag=operand)}'),
        "</g>",
    ]


def _svg_parts(svg: str) -> tuple[int, int, str]:
    root = re.search(r"<svg\b[^>]*>", svg)
    if not root:
        raise ValueError("renderer produced an SVG without a root element")
    attrs = root.group(0)
    dims = [re.search(rf'\b{name}="(\d+)"', attrs) for name in ("width", "height")]
    end = svg.rfind("</svg>")
    if not all(dims) or end < root.end():
        raise ValueError("renderer produced an incomplete SVG document")
    fragment = re.sub(
        r'^<rect x="0" y="0" width="100%" height="100%" fill="[^"]*"/>',
        "",
        svg[root.end():end],
        count=1,
    )
    return int(dims[0].group(1)), int(dims[1].group(1)), fragment


def _group_parallel_contacts(
    contacts: list[tuple[str, str, dict[str, Any]]],
    parallel_branches: list[dict[str, Any]],
) -> tuple[list[list[tuple[str, str, dict[str, Any]]]], list[dict[str, Any]]]:
    """Group contiguous contacts matched by simple ``parallel_branches`` into stacks."""
    if not contacts or not parallel_branches:
        return [[c] for c in contacts], list(parallel_branches)

    groups: list[list[tuple[str, str, dict[str, Any]]]] = []
    used: set[int] = set()
    i = 0
    while i < len(contacts):
        matched: int | None = None
        matched_len = 0
        for bi, br in enumerate(parallel_branches):
            if bi in used:
                continue
            b_ops = [
                _condition_operand(b)[0]
                for b in (br.get("branches") or [])
                if str(b or "").strip()
            ]
            if len(b_ops) < 2 or i + len(b_ops) > len(contacts):
                continue
            if [str(contacts[i + k][2].get("operand") or "") for k in range(len(b_ops))] == b_ops:
                matched = bi
                matched_len = len(b_ops)
                break
        if matched is not None:
            used.add(matched)
            groups.append(contacts[i : i + matched_len])
            i += matched_len
        else:
            groups.append([contacts[i]])
            i += 1
    remaining = [br for bi, br in enumerate(parallel_branches) if bi not in used]
    return groups, remaining
