"""Device / fieldbus / SoftMotion axis hierarchy SVG rendering.

Builds a deterministic tree from the device paths a parser collected in
``ProjectSummary.meta["devices"]`` plus the task configuration, with type
badges (PLC / DEV / BUS / AXIS / TASK) and simulator seams per node.
"""

from __future__ import annotations

import pathlib
from typing import Any

from ..ir.graphs import IdSequencer
from ..ir.graphs import tag as make_tag
from ..ir.models import ProjectSummary
from .svg_common import (
    MARGIN,
    STRUCTURE_LIGHT,
    TEXT_MUTED,
    line,
    rect,
    section_label,
    sim_attrs,
    svg_document,
    text,
)

ROW_H = 30.0
INDENT = 24.0
TREE_W = 640

_BUS_HINTS = ("fieldbus", "ethercat", "canopen", "profibus", "modbus", "bus")
_AXIS_HINTS = ("axis", "softmotion", "motion")


def _badge(name: str, fallback: str = "DEV") -> str:
    low = name.lower()
    if any(h in low for h in _AXIS_HINTS):
        return "AXIS"
    if any(h in low for h in _BUS_HINTS):
        return "BUS"
    return fallback


def _device_paths(raw_devices: Any) -> list[str]:
    """Normalize string paths or V3 ``{name, parent, ...}`` device records."""
    if not isinstance(raw_devices, list):
        return []
    if not any(isinstance(d, dict) for d in raw_devices):
        return [str(d) for d in raw_devices]
    by_name = {
        str(d.get("name") or ""): d for d in raw_devices if isinstance(d, dict)
    }
    paths: list[str] = []
    for d in raw_devices:
        if not isinstance(d, dict):
            paths.append(str(d))
            continue
        name = str(d.get("name") or "")
        if not name:
            continue
        parts = [name]
        parent = str(d.get("parent") or "")
        seen = {name}
        while parent and parent in by_name and parent not in seen:
            seen.add(parent)
            parts.append(parent)
            parent = str(by_name[parent].get("parent") or "")
        paths.append("/".join(reversed(parts)))
    return paths


def _device_tree(summary: ProjectSummary) -> list[tuple[int, str, str, str]]:
    """Flatten device paths into ``(depth, name, full path, badge)`` rows."""
    tree: dict[str, Any] = {}
    for path in _device_paths(summary.meta.get("devices")):
        node = tree
        for part in [p for p in str(path).split("/") if p]:
            node = node.setdefault(part, {})
    rows: list[tuple[int, str, str, str]] = []

    def walk(sub: dict[str, Any], depth: int, prefix: str) -> None:
        for name in sub:
            full = f"{prefix}/{name}" if prefix else name
            rows.append((depth, name, full, _badge(name)))
            walk(sub[name], depth + 1, full)

    walk(tree, 1, "")
    return rows


def render_device_tree_svg(summary: ProjectSummary) -> str:
    """Render a project's hardware/fieldbus hierarchy as an SVG document."""
    stem = pathlib.Path(summary.source).stem or "project"
    rows = _device_tree(summary)
    drawn: list[tuple[int, str, str, str]] = [(0, stem, stem, "PLC")]
    drawn.extend(rows)
    if summary.tasks:
        drawn.append((0, "Tasks", "Tasks", "TASK"))
        drawn.extend((1, t.name or "TASK", f"Tasks/{t.name}", "TASK") for t in summary.tasks)

    body = section_label(MARGIN, 28, f"{stem} - device tree", summary.format_kind)
    if len(drawn) == 1:
        body.append(text(MARGIN, 64, "No device information parsed for this project", size=12, fill=TEXT_MUTED))
        return svg_document(f"{stem} devices", TREE_W, 120, body)

    seq = IdSequencer(summary.source)
    y = 64.0
    for depth, name, full, badge in drawn:
        nid = seq.next_node_id("dev.node")
        x = MARGIN + depth * INDENT
        body.append(f"<g{sim_attrs(node_id=nid, tag=make_tag('dev', full))}>")
        if depth:
            body.append(line(x - 12, y - 26, x - 12, y - 8, stroke=STRUCTURE_LIGHT))
            body.append(line(x - 12, y - 8, x - 2, y - 8, stroke=STRUCTURE_LIGHT))
        body.append(rect(x, y - 12, 48, 16, stroke=STRUCTURE_LIGHT, rx=3))
        body.append(text(x + 24, y, badge, size=9, fill=TEXT_MUTED, anchor="middle"))
        body.append(text(x + 58, y, name, size=13, extra=sim_attrs(tag=full)))
        body.append("</g>")
        y += ROW_H
    return svg_document(f"{stem} devices", TREE_W, int(y + 20), body)
