"""ISA-101 2D signal-flow canvas SVG renderer for FBD POUs."""

from __future__ import annotations

import importlib
import math
import re
from typing import Any

from ..ir.fbd_flow import build_fbd_flow_graph
from ..ir.graphs import IdSequencer
from ..ir.models import PouInfo
from .svg_common import (
    ACTIVE_BLUE,
    BOX_BG,
    BOX_HDR,
    CANVAS,
    COIL_MOD,
    STRUCTURE,
    STRUCTURE_LIGHT,
    TEXT_DARK,
    TEXT_MUTED,
    esc,
    line,
    rect,
    text,
)
from .svg_fbd import render_fbd_svg
from .svg_fbd_canvas_layout import layout_fbd_flow_canvas
from .svg_fbd_layout import render_fbd_tree_network

_VAR_RE = re.compile(r"var\(--[A-Za-z0-9_-]+,\s*(#[0-9A-Fa-f]{3,8})\)")


def _solid(token: str) -> str:
    match = re.search(r"#[0-9A-Fa-f]{3,8}", token)
    return match.group(0) if match else token


CANVAS_C = _solid(CANVAS)
BOX_BG_C = _solid(BOX_BG)
BOX_HDR_C = _solid(BOX_HDR)
STRUCT_C = _solid(STRUCTURE)
STRUCT_LIGHT_C = _solid(STRUCTURE_LIGHT)
TEXT_DARK_C = _solid(TEXT_DARK)
TEXT_MUTED_C = _solid(TEXT_MUTED)
BLUE_C = _solid(ACTIVE_BLUE)
COIL_C = _solid(COIL_MOD)
WARN_C, WARN_BG_C, WARN_TEXT_C = "#D97706", "#FEF3C7", "#B45309"
INPUT_BG_C, OUTPUT_BG_C = "#F0F9FF", "#F0FDF4"
CARD_HDR_H = 22.0


def _solidify(fragment: str) -> str:
    return _VAR_RE.sub(lambda m: m.group(1), fragment)


def _extract_fragment(svg: str) -> tuple[int, int, str]:
    root = re.search(r"<svg\b[^>]*>", svg)
    if not root:
        raise ValueError("sub-render produced no SVG root")
    attrs = root.group(0)
    wm = re.search(r'\bwidth="(\d+)"', attrs)
    hm = re.search(r'\bheight="(\d+)"', attrs)
    end = svg.rfind("</svg>")
    if not wm or not hm or end < root.end():
        raise ValueError("sub-render produced incomplete SVG")
    frag = svg[root.end():end]
    frag = re.sub(r'^<rect x="0" y="0" width="100%" height="100%" fill="[^"]*"/>', "", frag, count=1)
    return int(wm.group(1)), int(hm.group(1)), _solidify(frag)


def _plain_text(x: float, y: float, s: str, *, size: float = 12, fill: str = TEXT_DARK_C,
                anchor: str = "start", extra: str = "") -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-family="ui-monospace, \'Cascadia Mono\', Consolas, monospace" '
        f'font-size="{size}" fill="{fill}" text-anchor="{anchor}"{extra}>{esc(s)}</text>'
    )


def _render_pill(pill: dict[str, Any]) -> list[str]:
    kind = pill.get("kind", "input")
    if kind == "flag":
        fill, stroke = WARN_BG_C, WARN_C
    elif kind == "output":
        fill, stroke = OUTPUT_BG_C, STRUCT_C
    else:
        fill, stroke = INPUT_BG_C, STRUCT_C
    x, y, w, h = float(pill["x"]), float(pill["y"]), float(pill["w"]), float(pill["h"])
    sig, badge = str(pill.get("signal") or ""), str(pill.get("badge") or "")
    label = str(pill.get("label") or sig)
    out = [f'<g class="fbd-pill fbd-pill-{esc(kind)}" data-net="{esc(sig)}">']
    out.append(rect(x, y, w, h, fill=fill, stroke=stroke, sw=1.2, rx=12))
    out.append(_plain_text(x + 10.0, y + h / 2.0 + 3.8, label, size=10.5, fill=TEXT_DARK_C))
    if badge:
        out.append(_plain_text(x + w - 8.0, y + h / 2.0 + 3.4, badge, size=9.2, fill=BLUE_C, anchor="end"))
    out.append("</g>")
    return out


def _render_rows(node: dict[str, Any]) -> list[str]:
    out: list[str] = []
    base_y = CARD_HDR_H + float(node.get("inner_h") or 0.0)
    rw = float(node.get("w") or 0.0) - 16.0
    for i, row in enumerate(node.get("rows") or []):
        rx, ry, rh = 8.0, base_y + i * 18.0, 18.0
        kind = row.get("kind")
        sig = str(row.get("signal") or "")
        if kind == "flag":
            out.extend(_render_pill({
                "kind": "flag", "signal": sig, "label": str(row.get("text") or sig), "badge": "",
                "x": rx, "y": ry, "w": rw, "h": rh - 2.0,
            }))
        else:
            fill = WARN_TEXT_C if kind == "latch" else BLUE_C
            attrs = f' data-net="{esc(sig)}"' if sig else ""
            out.append(_plain_text(rx + 2.0, ry + rh - 5.0, str(row.get("text") or ""),
                                   size=10.0, fill=fill, extra=attrs))
    return out


def _render_node(node: dict[str, Any], seq: IdSequencer, pou_name: str) -> list[str]:
    x, y, w, h = float(node["x"]), float(node["y"]), float(node["w"]), float(node["h"])
    idx = int(node.get("net_idx") or 0)
    kind = str(node.get("kind") or "wired")
    if kind == "execute":
        out = [f'<g class="fbd-flow-node fbd-exec-node" data-net-id="N{idx}" transform="translate({x:.0f}, {y:.0f})">']
        out.append(rect(0, 0, w, h, fill=BOX_BG_C, stroke=STRUCT_LIGHT_C, sw=1.0, rx=4))
        out.append(rect(0, 0, w, CARD_HDR_H, fill=BOX_HDR_C, stroke=STRUCT_LIGHT_C, sw=1.0, rx=4))
        out.append(_plain_text(8.0, 15.0, f"N{idx}", size=10.0, fill=BLUE_C, extra=' font-weight="700"'))
        out.append(_plain_text(38.0, 15.0, str(node.get("title") or "EXECUTE"), size=10.5, fill=TEXT_MUTED_C))
        line_y = CARD_HDR_H + 11.0
        for raw in node.get("st_lines") or []:
            out.append(_plain_text(10.0, line_y, str(raw), size=10.0, fill=TEXT_DARK_C))
            line_y += 15.0
        foot_lines = node.get("footer_lines")
        if not foot_lines:
            foot_lines = [str(node.get("footer"))] if node.get("footer") else []
        line_y += 2.0
        for foot in foot_lines:
            out.append(_plain_text(10.0, line_y, str(foot), size=9.0, fill=TEXT_MUTED_C))
            line_y += 13.0
        out.append("</g>")
        return out
    tree = node.get("fbd_tree") or []
    net = {"index": idx, "title": str(node.get("title") or ""), "fbd_tree": tree, "out_commented": False}
    label = f"{pou_name} Network {idx}"
    sub = render_fbd_tree_network(net, seq, label)
    fw, _, frag = _extract_fragment(str(sub.get("svg") or ""))
    out = [f'<g class="fbd-flow-node" data-net-id="N{idx}" transform="translate({x:.0f}, {y:.0f})">']
    out.append(rect(0, 0, w, h, fill=BOX_BG_C, stroke=STRUCT_LIGHT_C, sw=1.0, rx=4))
    out.append(rect(0, 0, w, CARD_HDR_H, fill=BOX_HDR_C, stroke=STRUCT_LIGHT_C, sw=1.0, rx=4))
    out.append(rect(5.0, 4.0, 28.0, 14.0, fill=BOX_BG_C, stroke=STRUCT_LIGHT_C, sw=1.0, rx=3))
    out.append(_plain_text(19.0, 14.5, f"N{idx}", size=9.0, fill=BLUE_C, anchor="middle"))
    out.append(_plain_text(39.0, 15.0, str(node.get("title") or ""), size=10.0, fill=TEXT_MUTED_C))
    inner_x = max(0.0, (w - fw) / 2.0)
    out.append(f'<g transform="translate({inner_x:.0f}, {CARD_HDR_H:.0f})">{frag}</g>')
    out.extend(_render_rows(node))
    out.append("</g>")
    return out


def _as_pou_info(pou: dict[str, Any] | PouInfo) -> PouInfo:
    if isinstance(pou, PouInfo):
        return pou
    name = str(pou.get("name") or pou.get("pou_name") or "FBD")
    nwl = pou.get("nwl") if isinstance(pou.get("nwl"), dict) else {}
    if "network_details" not in nwl:
        nwl = {"network_details": pou.get("network_details") or []}
    return PouInfo(name=name, pou_type=str(pou.get("pou_type") or "PROGRAM"),
                   language=str(pou.get("language") or "FBD"), nwl=nwl)


def render_fbd_flow_svg(pou: dict[str, Any], *, max_wire_fanout: int = 4) -> str:
    """Render an FBD POU dict as a strict-XML 2D signal-flow canvas SVG."""
    if isinstance(pou, dict):
        lang, st_code, nwl_val = str(pou.get("language") or ""), str(pou.get("st_code") or ""), pou.get("nwl")
        st_input: dict[str, Any] = pou
    else:
        lang = str(getattr(pou, "language", "") or "")
        st_code = str(getattr(pou, "st_code", "") or "")
        nwl_val = getattr(pou, "nwl", None)
        st_input = {
            "name": getattr(pou, "name", "ST"),
            "pou_type": getattr(pou, "pou_type", "PROGRAM"),
            "language": lang,
            "st_code": st_code,
        }
    if lang.upper() == "ST" and st_code.strip() and not nwl_val:
        pou = importlib.import_module("open_co3.st.to_fbd_tree").st_pou_to_flow_pou(st_input)
    graph = build_fbd_flow_graph(pou, max_wire_fanout=max_wire_fanout) if isinstance(pou, dict) else \
        build_fbd_flow_graph({"name": pou.name, "nwl": pou.nwl or {}}, max_wire_fanout=max_wire_fanout)
    if not graph["wired_components"] and not graph["standalone_networks"] and not graph["execute_blocks"]:
        return render_fbd_svg(_as_pou_info(pou))
    layout = layout_fbd_flow_canvas(graph)
    width = max(1, math.ceil(float(layout["width"])))
    height = max(1, math.ceil(float(layout["height"])))
    pou_name = str(graph.get("pou_name") or "FBD")
    seq = IdSequencer(pou_name)
    body: list[str] = []
    for band in layout.get("bands") or []:
        bx, by, bw = float(band["x"]), float(band["y"]), float(band["w"])
        body.append(text(bx, by + 21.0, str(band["title"]), size=15, fill=TEXT_DARK_C, extra=' font-weight="700"'))
        body.append(line(bx, by + 29.0, bx + bw, by + 29.0, stroke=STRUCT_LIGHT_C, sw=1.0))
    for wire in layout.get("wires") or []:
        pts = wire.get("points") or []
        if not pts:
            continue
        d = f"M {pts[0][0]:.1f} {pts[0][1]:.1f}" + "".join(f" L {p[0]:.1f} {p[1]:.1f}" for p in pts[1:])
        body.append(
            f'<path d="{d}" fill="none" stroke="{STRUCT_C}" stroke-width="1.4" stroke-linejoin="round" '
            f'data-net="{esc(wire.get("signal") or "")}" data-wire-kind="{esc(wire.get("kind") or "")}"/>'
        )
    for node in layout.get("nodes") or []:
        body.extend(_render_node(node, seq, pou_name))
    for pill in layout.get("terminals") or []:
        body.extend(_render_pill(pill))
    for pill in layout.get("signal_flags") or []:
        body.extend(_render_pill(pill))
    for port in layout.get("ports") or []:
        body.append(
            f'<circle class="fbd-port" cx="{float(port["x"]):.1f}" cy="{float(port["y"]):.1f}" r="2.5" '
            f'fill="{STRUCT_C}" data-port-net="{esc(port.get("signal") or "")}"/>'
        )
    for dot in layout.get("junctions") or []:
        body.append(
            f'<circle cx="{float(dot["x"]):.1f}" cy="{float(dot["y"]):.1f}" r="2.8" '
            f'fill="{STRUCT_C}" data-net="{esc(dot.get("signal") or "")}"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" class="logic-svg fbd-flow-svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(pou_name)} FBD Signal Flow">'
        f'<rect x="0" y="0" width="100%" height="100%" fill="{CANVAS_C}"/>'
        + "".join(body)
        + "</svg>\n"
    )
