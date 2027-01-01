"""Shared ISA-101.01 style tokens, layout primitives and simulator seams.

All renderers build on this module: the muted high-performance HMI
palette (``docs/design_guidelines.md``), XML escaping for untrusted
labels, and the ``data-sim-*`` attribute builders that let a Day-1
simulator (CD4.*) animate energization without re-rendering the SVG.
"""

from __future__ import annotations

from collections.abc import Iterable

# ISA-101.01 muted palette (color = state; structure stays grayscale)
CANVAS = "var(--svg-canvas, #FFFFFF)"
STRUCTURE = "var(--svg-wire, #525D6B)"
STRUCTURE_LIGHT = "var(--svg-border, #CFD5DE)"
BOX_BG = "var(--svg-box, #FFFFFF)"
BOX_HDR = "var(--svg-hdr, #E2E8F0)"
COIL_MOD = "var(--svg-coil-mod, #2563EB)"
ACTIVE_TEAL = "var(--accent-ok, #0F766E)"
ACTIVE_BLUE = "var(--accent-active, #2563EB)"
FAULT_RED = "var(--accent-error, #DC2626)"
TEXT_DARK = "var(--ink-primary, #1E242B)"
TEXT_MUTED = "var(--ink-secondary, #525D6B)"
FONT_STACK = "ui-monospace, 'Cascadia Mono', Consolas, monospace"

MARGIN = 20.0
PAD = 24.0
LABEL_LIMIT = 48


def esc(text: object) -> str:
    """XML-escape untrusted text (``& < > " '``) — XSS guard for every label."""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def clip(text: object, limit: int = LABEL_LIMIT) -> str:
    """Truncate over-long labels deterministically (ASCII ellipsis)."""
    s = str(text)
    return s if len(s) <= limit else s[: limit - 3] + "..."


def sim_attrs(*, node_id: str = "", wire_id: str = "", tag: str = "") -> str:
    """``data-sim-*`` attribute string for the CD4 simulator seams (non-empty only)."""
    parts: list[str] = []
    if node_id:
        parts.append(f'data-sim-node-id="{esc(node_id)}"')
    if wire_id:
        parts.append(f'data-sim-wire-id="{esc(wire_id)}"')
    if tag:
        parts.append(f'data-sim-tag="{esc(clip(tag))}"')
    return f' {" ".join(parts)}' if parts else ""


def text(
    x: float,
    y: float,
    s: str,
    *,
    size: int = 13,
    fill: str = TEXT_DARK,
    anchor: str = "start",
    extra: str = "",
    limit: int = LABEL_LIMIT,
) -> str:
    """A monospace text element (content always escaped and clipped)."""
    return (
        f'<text x="{x:.0f}" y="{y:.0f}" font-family="{FONT_STACK}" font-size="{size}" '
        f'fill="{fill}" text-anchor="{anchor}"{extra}>{esc(clip(s, limit))}</text>'
    )


def rect(
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: str = "none",
    stroke: str = STRUCTURE,
    sw: float = 1.5,
    rx: float = 0.0,
    extra: str = "",
) -> str:
    return (
        f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{rx:.0f}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{extra}/>'
    )


def line(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    stroke: str = STRUCTURE,
    sw: float = 1.5,
    dash: str = "",
    extra: str = "",
) -> str:
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" '
        f'stroke="{stroke}" stroke-width="{sw}"{dash_attr}{extra}/>'
    )


def polyline(
    points: Iterable[tuple[float, float]],
    *,
    stroke: str = STRUCTURE,
    sw: float = 1.5,
    extra: str = "",
) -> str:
    pts = " ".join(f"{x:.0f},{y:.0f}" for x, y in points)
    return f'<polyline points="{pts}" fill="none" stroke="{stroke}" stroke-width="{sw}"{extra}/>'


def section_label(x: float, y: float, title: str, sub: str = "") -> list[str]:
    """Document header: bold title plus an optional muted subtitle."""
    out = [text(x, y, title, size=15)]
    if sub:
        out.append(text(x, y + 17, sub, size=11, fill=TEXT_MUTED))
    return out


def svg_document(
    title: str,
    width: int,
    height: int,
    body: Iterable[str],
    *,
    css_class: str = "",
) -> str:
    """Wrap rendered fragments into a standalone, deterministic SVG document."""
    w, h = max(width, 200), max(height, 120)
    cls_attr = f' class="{esc(css_class)}"' if css_class else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg"{cls_attr} width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" aria-label="{esc(clip(title))}">'
        f'<rect x="0" y="0" width="100%" height="100%" fill="{CANVAS}"/>'
        + "".join(body)
        + "</svg>\n"
    )
