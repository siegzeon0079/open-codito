"""CODESYS V3 PLCopen XML (TC6 v2.0/v2.01) parser.

ST, SFC, CFC (with connector collapsing & ``executionOrderId``), GVLs,
tasks, libraries and project structure.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from ..ir.models import PouInfo, ProjectSummary, TaskInfo, VarDecl
from . import plcopen_members, plcopen_project
from .helpers import (
    add_data_map,
    find_children,
    find_first,
    local_name,
    parse_var_list,
    reject_unsafe_xml,
    xhtml_text,
)
from .plcopen_ld_fbd import parse_plcopen_ld_fbd


def decode_sfc(sfc_el: ET.Element) -> dict[str, Any]:
    """Decode a PLCopen XML SFC body into steps/actions/transitions/jumps."""
    in_vars: dict[str, str] = {}
    steps: dict[str, dict[str, Any]] = {}
    transitions: list[dict[str, Any]] = []
    jumps: list[dict[str, Any]] = []
    divergences: list[str] = []
    convergences: list[str] = []
    actions_by_step: dict[str, list[dict[str, str]]] = {}

    for child in sfc_el:
        tag = local_name(child.tag)
        lid = child.attrib.get("localId", "")
        if tag == "inVariable":
            expr_el = find_first(child, "expression")
            in_vars[lid] = (expr_el.text or "").strip() if expr_el is not None else ""
        elif tag == "step":
            steps[lid] = {
                "localId": lid,
                "name": child.attrib.get("name", ""),
                "initial": child.attrib.get("initialStep", "false").lower() == "true",
                "actions": [],
            }
        elif tag == "actionBlock":
            cpi = find_first(child, "connectionPointIn")
            src = ""
            if cpi is not None:
                conn = find_first(cpi, "connection")
                if conn is not None:
                    src = conn.attrib.get("refLocalId", "")
            for act in find_children(child, "action"):
                ref = find_first(act, "reference")
                actions_by_step.setdefault(src, []).append(
                    {
                        "qualifier": act.attrib.get("qualifier", ""),
                        "duration": act.attrib.get("duration", ""),
                        "target": ref.attrib.get("name", "") if ref is not None else "",
                    }
                )
        elif tag == "selectionDivergence":
            divergences.append(lid)
        elif tag == "selectionConvergence":
            convergences.append(lid)
        elif tag == "jumpStep":
            cpi = find_first(child, "connectionPointIn")
            src = ""
            if cpi is not None:
                conn = find_first(cpi, "connection")
                if conn is not None:
                    src = conn.attrib.get("refLocalId", "")
            jumps.append({"localId": lid, "from": src, "target": child.attrib.get("targetName", "")})

    for step_id, acts in actions_by_step.items():
        if step_id in steps:
            steps[step_id]["actions"] = acts

    for child in sfc_el:
        if local_name(child.tag) != "transition":
            continue
        lid = child.attrib.get("localId", "")
        src = ""
        cpi = find_first(child, "connectionPointIn")
        if cpi is not None:
            conn = find_first(cpi, "connection")
            if conn is not None:
                src = conn.attrib.get("refLocalId", "")
        cond_expr = ""
        cond_el = find_first(child, "condition")
        if cond_el is not None:
            ccpi = find_first(cond_el, "connectionPointIn")
            if ccpi is not None:
                cconn = find_first(ccpi, "connection")
                if cconn is not None:
                    cond_expr = in_vars.get(cconn.attrib.get("refLocalId", ""), "")
        transitions.append({"localId": lid, "from": src, "condition": cond_expr})

    return {
        "steps": list(steps.values()),
        "transitions": transitions,
        "jumps": jumps,
        "divergences": len(divergences),
        "convergences": len(convergences),
    }


def decode_cfc(cfc_el: ET.Element) -> dict[str, Any]:
    """Decode a PLCopen XML CFC body; collapses connectors, sorts by executionOrderId."""
    connectors: dict[str, tuple[str, str]] = {}
    in_vars: dict[str, dict[str, Any]] = {}
    out_vars: list[dict[str, Any]] = []
    blocks: list[dict[str, Any]] = []
    comments: list[str] = []

    for child in cfc_el:
        tag = local_name(child.tag)
        lid = child.attrib.get("localId", "")
        if tag == "connector":
            cpi = find_first(child, "connectionPointIn")
            if cpi is not None:
                conn = find_first(cpi, "connection")
                if conn is not None:
                    connectors[lid] = (
                        conn.attrib.get("refLocalId", ""),
                        conn.attrib.get("formalParameter", ""),
                    )
        elif tag in ("inVariable", "inOutVariable"):
            pos = find_first(child, "position")
            expr = find_first(child, "expression")
            in_vars[lid] = {
                "localId": lid,
                "expression": (expr.text or "").strip() if expr is not None else "",
                "pos": (int(pos.attrib["x"]), int(pos.attrib["y"])) if pos is not None else (0, 0),
            }
        elif tag == "comment":
            comments.append(xhtml_text(find_first(child, "content")).strip())

    def resolve_src(ref_id: str, pin: str = "") -> tuple[str, str]:
        seen: set[str] = set()
        cur_id, cur_pin = ref_id, pin
        while cur_id in connectors and cur_id not in seen:
            seen.add(cur_id)
            cur_id, cur_pin = connectors[cur_id]
        return cur_id, cur_pin

    wires: list[dict[str, str]] = []
    for child in cfc_el:
        tag = local_name(child.tag)
        lid = child.attrib.get("localId", "")
        if tag == "block":
            pos = find_first(child, "position")
            ad = add_data_map(child)
            call_type = ""
            for d in ad.get("http://www.3s-software.com/plcopenxml/cfccalltype", []):
                ct = find_first(d, "CallType")
                if ct is not None and ct.text:
                    call_type = ct.text.strip()
            inputs: list[str] = []
            outputs: list[str] = []
            neg_in: list[int] = []
            neg_out: list[int] = []
            inout_in: list[int] = []
            for cont_name in ("inputVariables", "inOutVariables"):
                container = find_first(child, cont_name)
                if container is None:
                    continue
                for iv in find_children(container, "variable"):
                    pin = iv.attrib.get("formalParameter", "")
                    if pin in inputs:
                        continue
                    cpi = find_first(iv, "connectionPointIn")
                    conn = find_first(cpi, "connection") if cpi is not None else None
                    if conn is None:
                        continue
                    src_id, src_pin = resolve_src(
                        conn.attrib.get("refLocalId", ""),
                        conn.attrib.get("formalParameter", ""),
                    )
                    wires.append({"from_id": src_id, "from_pin": src_pin, "to_id": lid, "to_pin": pin})
                    if iv.attrib.get("negated", "").lower() == "true":
                        neg_in.append(len(inputs))
                    if cont_name == "inOutVariables":
                        inout_in.append(len(inputs))
                    inputs.append(pin)
            ov_container = find_first(child, "outputVariables")
            if ov_container is not None:
                for ov in find_children(ov_container, "variable"):
                    pin = ov.attrib.get("formalParameter", "")
                    if pin and pin not in outputs:
                        if ov.attrib.get("negated", "").lower() == "true":
                            neg_out.append(len(outputs))
                        outputs.append(pin)
            block = {
                "localId": lid,
                "executionOrderId": int(child.attrib.get("executionOrderId", "0")),
                "typeName": child.attrib.get("typeName", ""),
                "instanceName": child.attrib.get("instanceName", ""),
                "callType": call_type,
                "pos": (int(pos.attrib["x"]), int(pos.attrib["y"])) if pos is not None else (0, 0),
                "inputs": inputs,
            }
            if outputs:
                block["outputs"] = outputs
            if neg_in:
                block["negated_inputs"] = neg_in
            if neg_out:
                block["negated_outputs"] = neg_out
            if inout_in:
                block["inout_inputs"] = inout_in
            blocks.append(block)
        elif tag == "outVariable":
            pos = find_first(child, "position")
            expr = find_first(child, "expression")
            cpi = find_first(child, "connectionPointIn")
            src_id, src_pin = "", ""
            if cpi is not None:
                conn = find_first(cpi, "connection")
                if conn is not None:
                    src_id, src_pin = resolve_src(
                        conn.attrib.get("refLocalId", ""),
                        conn.attrib.get("formalParameter", ""),
                    )
                    wires.append(
                        {"from_id": src_id, "from_pin": src_pin, "to_id": lid, "to_pin": "IN"}
                    )
            out_rec = {
                "localId": lid,
                "executionOrderId": int(child.attrib.get("executionOrderId", "0")),
                "expression": (expr.text or "").strip() if expr is not None else "",
                "pos": (int(pos.attrib["x"]), int(pos.attrib["y"])) if pos is not None else (0, 0),
            }
            if child.attrib.get("negated", "").lower() == "true":
                out_rec["negated"] = True
            out_vars.append(out_rec)

    blocks.sort(key=lambda b: b["executionOrderId"])
    out_vars.sort(key=lambda o: o["executionOrderId"])
    return {
        "blocks": blocks,
        "inVariables": list(in_vars.values()),
        "outVariables": out_vars,
        "wires": wires,
        "connectors_collapsed": len(connectors),
        "comments": comments,
    }


def parse_plcopen_pou(pou_el: ET.Element) -> PouInfo:
    """Parse a PLCopen ``<pou>`` into a :class:`PouInfo`."""
    name = pou_el.attrib.get("name", "")
    pou_type = pou_el.attrib.get("pouType", "program")
    variables: list[VarDecl] = []
    iface = find_first(pou_el, "interface")
    if iface is not None:
        scope_map = {
            "inputVars": "VAR_INPUT",
            "outputVars": "VAR_OUTPUT",
            "inOutVars": "VAR_IN_OUT",
            "localVars": "VAR",
            "tempVars": "VAR_TEMP",
            "externalVars": "VAR_EXTERNAL",
        }
        for tag, scope in scope_map.items():
            for blk in find_children(iface, tag):
                variables.extend(parse_var_list(blk, scope))

    lang = "UNKNOWN"
    st_code = ""
    sfc = None
    cfc = None
    nwl = None
    body = find_first(pou_el, "body")
    if body is not None:
        # Check CODESYS CFC addData BEFORE <ST> (dummy empty <ST> trap)
        bad = add_data_map(body)
        cfc_entries = bad.get("http://www.3s-software.com/plcopenxml/cfc", [])
        if cfc_entries:
            cfc_el = find_first(cfc_entries[0], "CFC")
            if cfc_el is not None:
                lang = "CFC"
                cfc = decode_cfc(cfc_el)
        if lang == "UNKNOWN":
            for candidate in ("SFC", "LD", "FBD", "ST", "IL"):
                sub = find_first(body, candidate)
                if sub is not None:
                    lang = candidate
                    if candidate in ("ST", "IL"):
                        st_code = xhtml_text(sub)
                    elif candidate == "SFC":
                        sfc = decode_sfc(sub)
                    elif candidate in ("LD", "FBD"):
                        nwl = parse_plcopen_ld_fbd(sub, candidate)
                    break

    return PouInfo(
        name=name,
        pou_type=pou_type,
        language=lang,
        variables=variables,
        st_code=st_code,
        sfc=sfc,
        cfc=cfc,
        nwl=nwl,
    )


def parse_plcopen_xml(data: bytes, source: str) -> ProjectSummary:
    """Parse PLCopen TC6 XML into a :class:`ProjectSummary`."""
    warn = reject_unsafe_xml(data, source)
    if warn:
        summary = ProjectSummary(source=source, format_kind="plcopen_xml")
        summary.warnings.append(warn)
        return summary
    root = ET.fromstring(data)
    fh = find_first(root, "fileHeader")
    ide_ver = fh.attrib.get("productVersion", "") if fh is not None else ""
    summary = ProjectSummary(source=source, format_kind="plcopen_xml", ide_version=ide_ver)

    types_el = find_first(root, "types")
    if types_el is not None:
        plcopen_project.add_project_types(types_el, summary)
        pous_el = find_first(types_el, "pous")
        if pous_el is not None:
            for p in find_children(pous_el, "pou"):
                summary.pous.append(parse_plcopen_pou(p))
    plcopen_project.add_project_add_data(root, summary)
    plcopen_project.add_adddata_data_types(root, summary)

    def _parse_resource(res: ET.Element) -> None:
        for t in find_children(res, "task"):
            tinfo = TaskInfo(
                name=t.attrib.get("name", ""),
                interval=t.attrib.get("interval", ""),
                priority=t.attrib.get("priority", ""),
                calls=[pi.attrib.get("name", "") for pi in find_children(t, "pouInstance")],
            )
            tad = add_data_map(t)
            for ts_d in tad.get("http://www.3s-software.com/plcopenxml/tasksettings", []):
                ts = find_first(ts_d, "TaskSettings")
                if ts is not None:
                    tinfo.kind = ts.attrib.get("KindOfTask", "")
                    if ts.attrib.get("Interval"):
                        tinfo.interval = ts.attrib["Interval"]
            summary.tasks.append(tinfo)

        plcopen_project.add_global_vars(res, summary)
        plcopen_project.add_adddata_data_types(res, summary)
        res_ad = add_data_map(res)
        for pou_d in res_ad.get("http://www.3s-software.com/plcopenxml/pou", []):
            for p in find_children(pou_d, "pou"):
                summary.pous.append(parse_plcopen_pou(p))

        for lib_d in res_ad.get("http://www.3s-software.com/plcopenxml/libraries", []):
            _collect_libraries(lib_d, summary)

    def _collect_libraries(lib_d: ET.Element, target: ProjectSummary) -> None:
        libs_el = find_first(lib_d, "Libraries")
        if libs_el is not None:
            for lib in find_children(libs_el, "Library"):
                lname = lib.attrib.get("DefaultResolution") or lib.attrib.get("Name", "")
                if lname and lname not in target.libraries:
                    target.libraries.append(lname)

    def _walk_configs(cfgs_el: ET.Element, prefix: str = "") -> None:
        for cfg in find_children(cfgs_el, "configuration"):
            cname = cfg.attrib.get("name", "")
            path_name = f"{prefix}/{cname}" if prefix and cname else (cname or prefix)
            if path_name:
                summary.meta.setdefault("devices", []).append(path_name)
            for res in find_children(cfg, "resource"):
                _parse_resource(res)
            cad = add_data_map(cfg)
            for sub_cfgs_d in cad.get("configurations", []):
                sub_cfgs = find_first(sub_cfgs_d, "configurations")
                if sub_cfgs is not None:
                    _walk_configs(sub_cfgs, path_name)

    inst_el = find_first(root, "instances")
    if inst_el is not None:
        cfgs_el = find_first(inst_el, "configurations")
        if cfgs_el is not None:
            _walk_configs(cfgs_el)

    top_ad = add_data_map(root)
    for app_data in top_ad.get("http://www.3s-software.com/plcopenxml/application", []):
        for res in find_children(app_data, "resource"):
            _parse_resource(res)
    for lib_d in top_ad.get("http://www.3s-software.com/plcopenxml/libraries", []):
        _collect_libraries(lib_d, summary)

    plcopen_members.enrich_summary(root, summary)
    return summary
