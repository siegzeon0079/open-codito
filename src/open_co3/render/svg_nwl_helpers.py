"""Shared display helpers for NWL/FBD box and operand rendering."""

from __future__ import annotations

import re
from typing import Any

from .svg_common import STRUCTURE, clip, line, sim_attrs, text

_Q_OUT_FBS = {"TON", "TOF", "TP", "CTU", "CTD", "R_TRIG", "F_TRIG"}
_Q1_OUT_FBS = {"SR", "RS"}


def _box_pins(rec: dict[str, Any]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    raw_in = list((rec.get("inputs") or {}).items())
    raw_out = list((rec.get("outputs") or {}).items())
    inputs = [(str(k), str(v or "")) for k, v in raw_in if str(k).upper() != "EN"]
    outputs = [(str(k), str(v or "")) for k, v in raw_out if str(k).upper() != "ENO"]
    en_op = next((str(v or "") for k, v in raw_in if str(k).upper() == "EN"), "")
    eno_op = next((str(v or "") for k, v in raw_out if str(k).upper() == "ENO"), "")
    if rec.get("en") or any(str(k).upper() == "EN" for k, _ in raw_in):
        inputs.insert(0, ("EN", en_op))
    if rec.get("eno") or any(str(k).upper() == "ENO" for k, _ in raw_out):
        outputs.insert(0, ("ENO", eno_op))
    if not outputs:
        for pname in rec.get("output_pins") or []:
            if str(pname).upper() != "ENO":
                outputs.append((str(pname), ""))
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
    max_chars = max((len(clip(op, 34)) for pin, op in pins if op and not _skip_pin_operand(pin, op)), default=0)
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
    lines = raw.strip().splitlines()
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
    return len(_st_snippet_lines(rec)) * 14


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
    """Group contiguous contacts matched by simple ``parallel_branches`` into stacks.

    Each returned contact group has length 1 (series contact) or >= 2 (parallel
    OR stack). Unmatched / complex branch entries stay in ``remaining_branches``
    for fallback annotation rendering.
    """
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


def _jump_coil(cx: float, ry: float, rec: dict[str, Any], nid: str, tg: str) -> list[str]:
    """IEC 61131-3 Table 50 / CODESYS LD conditional jump (``▶ Label``)."""
    operand = str(rec.get("operand") or "")
    pts = f"{cx - 10:.0f},{ry - 6:.0f} {cx:.0f},{ry:.0f} {cx - 10:.0f},{ry + 6:.0f}"
    return [
        f"<g{sim_attrs(node_id=nid, tag=tg)}>",
        f'<polygon points="{pts}" fill="{STRUCTURE}" stroke="{STRUCTURE}" stroke-width="1" class="ld-jump"/>',
        text(cx + 6, ry + 4, clip(operand, 34), size=11, extra=f' font-weight="600"{sim_attrs(tag=operand)}'),
        "</g>",
    ]
