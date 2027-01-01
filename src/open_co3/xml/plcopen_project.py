"""Project-level PLCopen ``addData`` GVLs and DUT declarations."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from ..ir.models import ProjectSummary
from .helpers import (
    add_data_map,
    find_children,
    find_first,
    local_name,
    parse_plcopen_type,
    parse_var_list,
    xhtml_text,
)

NS_GLOBALVARS = "http://www.3s-software.com/plcopenxml/globalvars"


def add_gvl_element(gvl: ET.Element, summary: ProjectSummary) -> None:
    """Add one ``<globalVars>`` element unless a GVL of that name exists."""
    name = gvl.attrib.get("name", "GVL")
    if name not in summary.gvls:
        summary.gvls[name] = parse_var_list(gvl, "VAR_GLOBAL")


def add_global_vars(container: ET.Element, summary: ProjectSummary) -> None:
    """Collect direct child ``<globalVars>`` elements, deduplicating by name."""
    for gvl in find_children(container, "globalVars"):
        add_gvl_element(gvl, summary)


def add_project_add_data(root: ET.Element, summary: ProjectSummary) -> None:
    """Parse project-level ``addData`` ``globalvars`` entries."""
    for data in add_data_map(root).get(NS_GLOBALVARS, []):
        add_global_vars(data, summary)


def _dut_declaration(dt: ET.Element) -> str:
    for sub in dt.iter():
        if local_name(sub.tag) == "InterfaceAsPlainText":
            text = xhtml_text(sub).strip()
            if text:
                return text
    bt = find_first(dt, "baseType")
    return parse_plcopen_type(bt) if bt is not None else "DUT"


def add_data_type(dt: ET.Element, summary: ProjectSummary) -> None:
    """Add one ``<dataType>`` declaration unless its name already exists."""
    name = dt.attrib.get("name", "DUT")
    if any(existing == name for existing, _ in summary.duts):
        return
    summary.duts.append((name, _dut_declaration(dt)))


def add_data_types(container: ET.Element, summary: ProjectSummary) -> None:
    """Collect direct child ``<dataType>`` elements."""
    for dt in find_children(container, "dataType"):
        add_data_type(dt, summary)


def add_project_types(types_el: ET.Element, summary: ProjectSummary) -> None:
    """Parse project-level ``types/dataTypes/dataType`` declarations."""
    dts = find_first(types_el, "dataTypes")
    if dts is not None:
        add_data_types(dts, summary)


def add_adddata_data_types(add_data: ET.Element, summary: ProjectSummary) -> None:
    """Parse ``addData`` datatype wrappers attached to a resource/project."""
    ns = "http://www.3s-software.com/plcopenxml/datatype"
    for dt_d in add_data_map(add_data).get(ns, []):
        add_data_types(dt_d, summary)
