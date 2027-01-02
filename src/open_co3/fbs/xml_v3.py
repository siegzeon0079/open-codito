"""Decode FBS ``*.xml.v3`` fallback objects into :class:`PouInfo`."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..iec_decl import parse_iec_var_decls, pou_type_from_decl
from ..ir.models import PouInfo
from ..v3.guids import V3_TYPE_ACTION, V3_TYPE_METHOD, V3_TYPE_POU, V3_TYPE_TRANSITION
from ..xml.helpers import local_name, reject_unsafe_xml
from ..xml.native_export import _decode_impl, export_extract_textdoc, parse_codesys_v3_export

_CLASS_RE = re.compile(r"^(?P<name>.+)\.(?P<cls>prg|fb|fun|fn|meth|act|prop|itf|trans)$", re.IGNORECASE)
_CLASS_KIND = {
    "prg": "program", "fb": "function_block", "fun": "function", "fn": "function",
    "meth": "method", "act": "action", "prop": "property", "itf": "interface", "trans": "transition",
}


def _child_named(el: ET.Element, name: str) -> ET.Element | None:
    for child in el:
        if child.get("Name") == name or local_name(child.tag) == name:
            return child
    return None


def _find_named(root: ET.Element, name: str) -> ET.Element | None:
    if root.get("Name") == name or local_name(root.tag) == name:
        return root
    for el in root.iter():
        if el is not root and (el.get("Name") == name or local_name(el.tag) == name):
            return el
    return None


def _field_text(el: ET.Element | None, name: str) -> str:
    if el is None:
        return ""
    child = _child_named(el, name)
    if child is not None and child.text and child.text.strip():
        return child.text.strip()
    return ""


def _embedded_guids(meta: ET.Element | None) -> list[str]:
    if meta is None:
        return []
    out: list[str] = []
    for el in meta.iter():
        if el.get("Name") != "EmbeddedTypeGuids" and local_name(el.tag) != "EmbeddedTypeGuids":
            continue
        for sub in el.iter():
            if sub is not el and sub.text and sub.text.strip():
                out.append(sub.text.strip().lower())
    return out


def _stem_parts(stem: str) -> tuple[str, str]:
    match = _CLASS_RE.match(stem)
    if match:
        return match.group("name"), _CLASS_KIND.get(match.group("cls").lower(), "")
    return stem, ""


def _decode_direct(root: ET.Element, stem: str) -> PouInfo | None:
    meta = _find_named(root, "MetaObject")
    obj = _find_named(root, "Object")
    impl = _child_named(obj, "Implementation") if obj is not None else None
    if impl is None:
        impl = _find_named(root, "Implementation")
    if impl is None:
        return None
    tguid = _field_text(meta, "TypeGuid").strip("{}").lower()
    if tguid and tguid not in (V3_TYPE_POU, V3_TYPE_ACTION, V3_TYPE_METHOD, V3_TYPE_TRANSITION):
        return None
    impl_type = (impl.get("Type") or "").strip("{}").lower()
    if not tguid and not impl_type:
        return None

    stem_name, class_kind = _stem_parts(stem)
    name = _field_text(meta, "Name") or stem_name
    interface = _child_named(obj, "Interface") if obj is not None else None
    if interface is None:
        interface = _find_named(root, "Interface")
    raw_decl = export_extract_textdoc(interface)
    lang, st_code, sfc, cfc, nwl = _decode_impl(impl, _embedded_guids(meta))
    if tguid == V3_TYPE_ACTION or class_kind == "action":
        default_kind, member_kind = "action", "Action"
    elif tguid == V3_TYPE_TRANSITION or class_kind == "transition":
        default_kind, member_kind = "transition", "Transition"
    elif tguid == V3_TYPE_METHOD or class_kind == "method":
        default_kind, member_kind = "method", "Method"
    else:
        default_kind, member_kind = class_kind or "program", ""
    pou_type = default_kind if member_kind else pou_type_from_decl(raw_decl, default=default_kind)
    return PouInfo(
        name=name,
        pou_type=pou_type,
        language=lang,
        variables=parse_iec_var_decls(raw_decl),
        st_code=st_code,
        sfc=sfc,
        cfc=cfc,
        nwl=nwl,
        raw_decl=raw_decl,
        member_kind=member_kind,
    )


def decode_pou_xml_v3(data: bytes, stem: str, source: str = "") -> PouInfo | None:
    """Decode one FBS ``*.xml.v3`` file; return ``None`` for non-POU/malformed XML."""
    label = source or f"{stem}.xml.v3"
    if reject_unsafe_xml(data, label):
        return None
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return None
    if local_name(root.tag) == "ExportFile":
        try:
            summary = parse_codesys_v3_export(data, label)
        except (ET.ParseError, ValueError, TypeError, KeyError):
            return None
        return summary.pous[0] if summary.pous else None
    try:
        return _decode_direct(root, stem)
    except (ET.ParseError, ValueError, TypeError, KeyError, AttributeError):
        return None
