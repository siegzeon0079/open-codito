"""Child POU extraction for PLCopen TC6 XML (methods/properties/actions/interfaces).

All namespace handling goes through :mod:`open_co3.xml.helpers` so both
``tc6_0200`` and ``tc6_0201`` documents are supported.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from ..iec_decl import parse_iec_var_decls
from ..ir.models import PouInfo, ProjectSummary, VarDecl
from .helpers import (
    find_children,
    find_first,
    local_name,
    parse_plcopen_type,
    parse_var_list,
    xhtml_text,
)
from .plcopen_ld_fbd import parse_plcopen_ld_fbd

NS_METHOD = "http://www.3s-software.com/plcopenxml/method"
NS_PROPERTY = "http://www.3s-software.com/plcopenxml/property"
NS_INTERFACE = "http://www.3s-software.com/plcopenxml/interface"
SCOPE_MAP = {
    "inputVars": "VAR_INPUT",
    "outputVars": "VAR_OUTPUT",
    "inOutVars": "VAR_IN_OUT",
    "localVars": "VAR",
    "tempVars": "VAR_TEMP",
    "externalVars": "VAR_EXTERNAL",
}


def _qualify(parent: str, name: str) -> str:
    return f"{parent}.{name}" if parent else name


def _interface_vars(iface: ET.Element | None) -> list[VarDecl]:
    if iface is None:
        return []
    out: list[VarDecl] = []
    for tag, scope in SCOPE_MAP.items():
        for blk in find_children(iface, tag):
            out.extend(parse_var_list(blk, scope))
    return out


def _structured_decl(el: ET.Element, iface: ET.Element, kind: str, name: str) -> str:
    rt_el = find_first(iface, "returnType")
    rtype = parse_plcopen_type(rt_el).strip() if rt_el is not None else ""
    if kind in ("method", "itf_method"):
        head = f"METHOD {name}" + (f" : {rtype}" if rtype and rtype != "UNKNOWN" else "")
    elif kind in ("property", "itf_property"):
        head = f"PROPERTY {name}" + (f" : {rtype}" if rtype and rtype != "UNKNOWN" else "")
    elif kind == "interface":
        head = f"INTERFACE {name}"
    else:
        head = ""
    sections: list[str] = []
    for tag, scope in SCOPE_MAP.items():
        for blk in find_children(iface, tag):
            vs = parse_var_list(blk, scope)
            if not vs:
                continue
            lines = [scope]
            for v in vs:
                init = f" := {v.initial}" if v.initial else ""
                lines.append(f" {v.name} : {v.data_type}{init};")
            lines.append("END_VAR")
            sections.append("\n".join(lines))
    return "\n".join([head, *sections]).strip()


def _decl_text(el: ET.Element, kind: str, name: str) -> str:
    direct = find_first(el, "InterfaceAsPlainText")
    if direct is not None:
        text = xhtml_text(direct).strip()
        if text:
            return text
    for sub in el.iter():
        if local_name(sub.tag) == "InterfaceAsPlainText":
            text = xhtml_text(sub).strip()
            if text:
                return text
    iface = find_first(el, "interface")
    if iface is not None:
        return _structured_decl(el, iface, kind, name)
    return ""


def _vars_for(el: ET.Element, decl: str) -> list[VarDecl]:
    structured = _interface_vars(find_first(el, "interface"))
    if structured:
        return structured
    return parse_iec_var_decls(decl) if decl else []


def _decode_body(
    body_el: ET.Element | None,
) -> tuple[str, str, dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
    lang = "UNKNOWN"
    st_code = ""
    sfc = None
    cfc = None
    nwl = None
    if body_el is None:
        return lang, st_code, sfc, cfc, nwl
    from .plcopen import decode_cfc, decode_sfc

    bad = {}
    for ad in find_children(body_el, "addData"):
        for d in find_children(ad, "data"):
            if d.attrib.get("name", "") == "http://www.3s-software.com/plcopenxml/cfc":
                bad.setdefault("cfc", []).append(d)
    if bad.get("cfc"):
        cfc_el = find_first(bad["cfc"][0], "CFC")
        if cfc_el is not None:
            lang = "CFC"
            cfc = decode_cfc(cfc_el)
    if lang == "UNKNOWN":
        for candidate in ("SFC", "LD", "FBD", "ST", "IL"):
            sub = find_first(body_el, candidate)
            if sub is not None:
                lang = candidate
                if candidate in ("ST", "IL"):
                    st_code = xhtml_text(sub)
                elif candidate == "SFC":
                    sfc = decode_sfc(sub)
                elif candidate in ("LD", "FBD"):
                    nwl = parse_plcopen_ld_fbd(sub, candidate)
                break
    return lang, st_code, sfc, cfc, nwl


def _make_pou(
    name: str,
    pou_type: str,
    parent: str,
    member_kind: str,
    *,
    language: str = "ST",
    raw_decl: str = "",
    variables: list[VarDecl] | None = None,
    body_el: ET.Element | None = None,
    decode_body: bool = True,
) -> PouInfo:
    st_code = ""
    sfc = None
    cfc = None
    nwl = None
    lang = language
    if decode_body and body_el is not None:
        lang, st_code, sfc, cfc, nwl = _decode_body(body_el)
        if lang == "UNKNOWN":
            lang = language
    return PouInfo(
        name=name,
        pou_type=pou_type,
        language=lang,
        variables=variables or [],
        st_code=st_code,
        sfc=sfc,
        cfc=cfc,
        nwl=nwl,
        raw_decl=raw_decl,
        parent_pou=parent,
        member_kind=member_kind,
    )


def _accessor_children(
    owner_el: ET.Element,
    parent_name: str,
    prop_name: str,
    oop_members: list[dict[str, str]],
    *,
    interface: bool,
) -> list[PouInfo]:
    out: list[PouInfo] = []
    for acc in owner_el:
        tag = local_name(acc.tag)
        if tag not in ("GetAccessor", "SetAccessor"):
            continue
        is_get = tag == "GetAccessor"
        label = "Get" if is_get else "Set"
        decl = _decl_text(acc, "accessor", label)
        body_el = find_first(acc, "body")
        pou = _make_pou(
            _qualify(parent_name, f"{prop_name}.{label}"),
            "property_get" if is_get else "property_set",
            parent_name,
            "PropertyGet" if is_get else "PropertySet",
            language="ST",
            raw_decl=decl,
            variables=_vars_for(acc, decl),
            body_el=body_el,
            decode_body=body_el is not None,
        )
        out.append(pou)
        oop_members.append(
            {
                "name": label,
                "kind": "itf_prop_accessor" if interface else "prop_accessor",
                "parent": prop_name,
            }
        )
    return out


def _pou_children(
    pou_el: ET.Element, parent_name: str, oop_members: list[dict[str, str]]
) -> list[PouInfo]:
    children: list[PouInfo] = []
    for grp, tag, ptype, mkind in (
        ("actions", "action", "action", "Action"),
        ("transitions", "transition", "transition", "Transition"),
    ):
        container = find_first(pou_el, grp)
        if container is None:
            continue
        for item in find_children(container, tag):
            i_name = item.attrib.get("name", "").strip()
            if not i_name:
                continue
            pou = _make_pou(
                _qualify(parent_name, i_name),
                ptype,
                parent_name,
                mkind,
                raw_decl="",
                body_el=find_first(item, "body"),
            )
            children.append(pou)
            oop_members.append({"name": i_name, "kind": ptype, "parent": parent_name})

    add_data = find_first(pou_el, "addData")
    if add_data is None:
        return children
    for d in find_children(add_data, "data"):
        nm = d.attrib.get("name", "")
        if nm == NS_METHOD:
            for meth in find_children(d, "Method"):
                m_name = meth.attrib.get("name", "").strip()
                if not m_name:
                    continue
                decl = _decl_text(meth, "method", m_name)
                pou = _make_pou(
                    _qualify(parent_name, m_name),
                    "method",
                    parent_name,
                    "Method",
                    raw_decl=decl,
                    variables=_vars_for(meth, decl),
                    body_el=find_first(meth, "body"),
                )
                children.append(pou)
                oop_members.append({"name": m_name, "kind": "method", "parent": parent_name})
        elif nm == NS_PROPERTY:
            for prop in find_children(d, "Property"):
                p_name = prop.attrib.get("name", "").strip()
                if not p_name:
                    continue
                decl = _decl_text(prop, "property", p_name)
                children.append(
                    _make_pou(
                        _qualify(parent_name, p_name),
                        "property",
                        parent_name,
                        "Property",
                        language="ST",
                        raw_decl=decl,
                        variables=_vars_for(prop, decl),
                        decode_body=False,
                    )
                )
                oop_members.append({"name": p_name, "kind": "property", "parent": parent_name})
                children.extend(
                    _accessor_children(prop, parent_name, p_name, oop_members, interface=False)
                )
    return children


def _decode_interface(
    iface_el: ET.Element, oop_members: list[dict[str, str]]
) -> tuple[PouInfo, list[PouInfo]]:
    name = iface_el.attrib.get("name", "").strip()
    decl = _decl_text(iface_el, "interface", name)
    parent_pou = ""
    iface = _make_pou(
        name,
        "interface",
        parent_pou,
        "Interface",
        language="ST",
        raw_decl=decl,
        variables=_vars_for(iface_el, decl),
        decode_body=False,
    )
    oop_members.append({"name": name, "kind": "interface", "parent": parent_pou})
    children: list[PouInfo] = []
    for child in iface_el:
        tag = local_name(child.tag)
        if tag == "Methods":
            for meth in find_children(child, "Method"):
                m_name = meth.attrib.get("name", "").strip()
                if not m_name:
                    continue
                m_decl = _decl_text(meth, "itf_method", m_name)
                children.append(
                    _make_pou(
                        _qualify(name, m_name),
                        "method",
                        name,
                        "InterfaceMethod",
                        language="ST",
                        raw_decl=m_decl,
                        variables=_vars_for(meth, m_decl),
                        decode_body=False,
                    )
                )
                oop_members.append(
                    {"name": m_name, "kind": "itf_method", "parent": name}
                )
        elif tag == "Properties":
            for prop in find_children(child, "Property"):
                p_name = prop.attrib.get("name", "").strip()
                if not p_name:
                    continue
                p_decl = _decl_text(prop, "itf_property", p_name)
                children.append(
                    _make_pou(
                        _qualify(name, p_name),
                        "property",
                        name,
                        "InterfaceProperty",
                        language="ST",
                        raw_decl=p_decl,
                        variables=_vars_for(prop, p_decl),
                        decode_body=False,
                    )
                )
                oop_members.append({"name": p_name, "kind": "property", "parent": name})
                children.extend(
                    _accessor_children(prop, name, p_name, oop_members, interface=True)
                )
    return iface, children


def enrich_summary(root: ET.Element, summary: ProjectSummary) -> None:
    """Append PLCopen child POUs after parents and populate ``oop_members``."""
    oop_members: list[dict[str, str]] = []
    children_by_parent: dict[str, list[PouInfo]] = {}
    for el in root.iter():
        if local_name(el.tag) != "pou":
            continue
        name = el.attrib.get("name", "").strip()
        if not name:
            continue
        children = _pou_children(el, name, oop_members)
        if children:
            children_by_parent.setdefault(name, []).extend(children)

    interfaces: list[tuple[PouInfo, list[PouInfo]]] = []
    for el in root.iter():
        if local_name(el.tag) != "data" or el.attrib.get("name", "") != NS_INTERFACE:
            continue
        for iface_el in find_children(el, "Interface"):
            iface, children = _decode_interface(iface_el, oop_members)
            if iface.name:
                interfaces.append((iface, children))

    result: list[PouInfo] = []
    for pou in summary.pous:
        result.append(pou)
        result.extend(children_by_parent.get(pou.name, []))
    for iface, children in interfaces:
        result.append(iface)
        result.extend(children)
    summary.pous = result
    if oop_members:
        summary.meta["oop_members"] = oop_members
