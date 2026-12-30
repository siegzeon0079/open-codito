"""CODESYS V3 Symbol Configuration XML (``Symbolconfiguration.xsd``)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from ..ir.models import ProjectSummary, VarDecl
from .helpers import find_children, find_first, reject_unsafe_xml


def parse_symbol_config_xml(data: bytes, source: str) -> ProjectSummary:
    """Parse a Symbol Configuration XML export into GVL variables."""
    warn = reject_unsafe_xml(data, source)
    if warn:
        summary = ProjectSummary(source=source, format_kind="symbol_config_xml")
        summary.warnings.append(warn)
        return summary
    root = ET.fromstring(data)
    hdr = find_first(root, "Header")
    sco = find_first(hdr, "SymbolConfigObject") if hdr is not None else None
    ide_ver = sco.attrib.get("profile", "") if sco is not None else ""
    compiler = sco.attrib.get("compiler", "") if sco is not None else ""
    summary = ProjectSummary(
        source=source,
        format_kind="symbol_config_xml",
        ide_version=f"{ide_ver} ({compiler})".strip(),
    )

    type_map: dict[str, str] = {}
    tlist = find_first(root, "TypeList")
    if tlist is not None:
        for t in tlist:
            tname = t.attrib.get("name", "")
            iec = t.attrib.get("iecname") or tname
            type_map[tname] = iec

    def walk_nodes(el: ET.Element, prefix: str = "") -> None:
        for n in find_children(el, "Node"):
            nname = n.attrib.get("name", "")
            if "type" in n.attrib:
                gvl_key = prefix or "GVL"
                summary.gvls.setdefault(gvl_key, []).append(
                    VarDecl(
                        name=nname,
                        data_type=type_map.get(n.attrib["type"], n.attrib["type"]),
                        scope="VAR_GLOBAL",
                    )
                )
            else:
                walk_nodes(n, f"{prefix}.{nname}" if prefix else nname)

    nlist = find_first(root, "NodeList")
    if nlist is not None:
        walk_nodes(nlist)
    return summary
