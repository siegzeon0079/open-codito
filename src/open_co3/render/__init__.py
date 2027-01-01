"""Modular ISA-101.01 SVG renderers (pure stdlib, deterministic output).

``render`` sits at import-DAG layer 2 and depends ONLY on ``ir`` — it
never imports parsers.  Every rendered node, wire and tag element
carries the deterministic ``data-sim-node-id`` / ``data-sim-wire-id`` /
``data-sim-tag`` seams from :mod:`open_co3.ir.graphs`, so the planned
Day-1 simulator (CD4.*) can animate energization without re-rendering.
"""

from __future__ import annotations

import pathlib
from collections.abc import Iterable

from ..ir.graphs import sanitize
from ..ir.models import PouInfo, ProjectSummary
from .il_format import fbd_tree_to_st, nwl_to_il
from .sfc_st import sfc_to_st
from .svg_cfc import cfc_to_st, render_cfc_svg
from .svg_device_tree import render_device_tree_svg
from .svg_fbd import nwl_to_st, render_fbd_networks, render_fbd_svg
from .svg_fbd_canvas import render_fbd_flow_svg
from .svg_nwl import render_nwl_networks, render_nwl_svg
from .svg_sfc import render_sfc_svg
from .svg_st_cfg import render_st_cfg_svg

__all__ = [
    "cfc_to_st",
    "export_svgs",
    "fbd_tree_to_st",
    "nwl_to_il",
    "nwl_to_st",
    "render_cfc_svg",
    "render_device_tree_svg",
    "render_fbd_flow_svg",
    "render_fbd_networks",
    "render_fbd_svg",
    "render_nwl_networks",
    "render_nwl_svg",
    "render_pou_svg",
    "render_sfc_svg",
    "render_st_cfg_svg",
    "sfc_to_st",
]


def render_pou_svg(pou: PouInfo) -> str | None:
    """Render a graphical POU body (NWL/CFC/SFC) to SVG; ``None`` for text POUs."""
    if isinstance(pou.nwl, dict) and pou.nwl.get("network_details"):
        is_fbd = (pou.language or "").upper() == "FBD" or str(pou.nwl.get("mode") or "").upper() == "FBD"
        if is_fbd:
            return render_fbd_svg(pou)
        return render_nwl_svg(pou)
    if isinstance(pou.cfc, dict) and (pou.cfc.get("blocks") or pou.cfc.get("wires")):
        return render_cfc_svg(pou)
    if isinstance(pou.sfc, dict) and pou.sfc.get("steps"):
        return render_sfc_svg(pou)
    return None


def _safe_name(*parts: str) -> str:
    """Deterministic, traversal-free output file stem from untrusted labels."""
    name = "_".join(sanitize(p) for p in parts if str(p) != "") or "project"
    if "/" in name or "\\" in name:  # pragma: no cover - sanitize() already strips separators
        raise ValueError(f"unsafe output name: {name!r}")
    return name


def export_svgs(summaries: Iterable[ProjectSummary], out_dir: str) -> list[str]:
    """Write one SVG per graphical POU plus a device tree per project.

    Returns the deterministic file names written; output files always
    stay inside ``out_dir`` (names are sanitized against traversal).
    """
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for summary in summaries:
        stem = pathlib.Path(summary.source).stem or "project"
        for pou in summary.pous:
            svg = render_pou_svg(pou)
            if svg is None:
                continue
            fname = f"{_safe_name(stem, pou.name)}.svg"
            (out / fname).write_text(svg, encoding="utf-8")
            written.append(fname)
        tree_svg = render_device_tree_svg(summary)
        tree_name = f"{_safe_name(stem, 'devices')}.svg"
        (out / tree_name).write_text(tree_svg, encoding="utf-8")
        written.append(tree_name)
    return written
