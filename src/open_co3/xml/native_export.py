"""CODESYS V3 Native XML ``.export`` parser (``<ExportFile>``)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from ..detect import language_from_embedded, language_from_guid
from ..iec_decl import parse_iec_var_decls, pou_type_from_decl
from ..ir.models import PouInfo, ProjectSummary, TaskInfo
from ..ir.sfc_link import link_sfc_bodies
from ..safe_io import MAX_NATIVE_EXPORT_XML_BYTES
from ..v3.guids import (
    V3_GVL_TYPE_GUIDS,
    V3_IMPL_LANGUAGE_GUID_ALIASES,
    V3_IMPL_LANGUAGE_GUIDS,
    V3_OOP_KIND_MAP,
    V3_TYPE_ACTION,
    V3_TYPE_DEVICE,
    V3_TYPE_DEVICE_ALT,
    V3_TYPE_DUT,
    V3_TYPE_GLOBAL_TEXT_LIST,
    V3_TYPE_INTERFACE,
    V3_TYPE_ITF_METHOD,
    V3_TYPE_ITF_PROP_ACCESSOR,
    V3_TYPE_LIBMAN,
    V3_TYPE_METHOD,
    V3_TYPE_POU,
    V3_TYPE_PROP_ACCESSOR,
    V3_TYPE_PROPERTY,
    V3_TYPE_TASK,
    V3_TYPE_TRANSITION,
    V3_TYPE_VISU,
)
from .export_bodies import decode_graph_body
from .helpers import reject_unsafe_xml


def export_extract_textdoc(el: ET.Element | None) -> str:
    """Extract SP22 text blobs or join older ``Single[@Name='Text']`` lines."""
    if el is None:
        return ""
    blob = el.find(".//Single[@Name='TextBlobForSerialisation']")
    if blob is not None and blob.text:
        text = blob.text.replace("\r\n", "\n").strip()
        if text:
            return text
    lines = [(x.text or "") for x in el.findall(".//Single[@Name='Text']")]
    return "\n".join(lines).strip()


def _decode_impl(
    impl: ET.Element | None, emb: list[str]
) -> tuple[str, str, dict | None, dict | None, dict | None]:
    """Decode one export ``Implementation`` element."""
    if impl is None:
        return "ST", "", None, None, None
    impl_tguid = (impl.get("Type") or "").strip("{}").lower()
    impl_lang = language_from_guid(
        impl_tguid, V3_IMPL_LANGUAGE_GUIDS, V3_IMPL_LANGUAGE_GUID_ALIASES
    )
    if impl_lang == "UNKNOWN":
        impl_lang = language_from_embedded(
            emb, V3_IMPL_LANGUAGE_GUIDS, V3_IMPL_LANGUAGE_GUID_ALIASES
        )
    lang = "ST"
    st_code = ""
    nwl = None
    sfc = None
    cfc = None
    if impl_lang == "ST":
        lang = "ST"
        st_code = export_extract_textdoc(impl)
    elif impl_lang in ("NWL", "CFC", "SFC", "LD"):
        lang = impl_lang
        body = decode_graph_body(impl, impl_lang)
        if impl_lang in ("NWL", "LD") and body is not None:
            nwl = body
            lang = str(body.get("mode") or impl_lang).upper()
        elif impl_lang == "CFC":
            cfc = body
        else:
            sfc = body
    return lang, st_code, sfc, cfc, nwl


def _export_is_get(obj: ET.Element | None, name: str) -> bool:
    if obj is not None:
        raw = obj.findtext("Single[@Name='IsGet']")
        if raw is not None and raw.strip():
            return raw.strip().lower() in ("true", "1", "yes")
    return name.strip().lower() != "set"


def _qualify(parent: str, name: str) -> str:
    return f"{parent}.{name}" if parent else name


def _build_export_member(
    gid: str,
    name: str,
    tguid: str,
    obj: ET.Element,
    by_guid: dict[str, tuple[str, str, str]],
    emb: list[str],
) -> PouInfo | None:
    parent_gid = by_guid.get(gid, ("", "", ""))[1]
    parent_name, _, parent_type = by_guid.get(parent_gid, ("", "", ""))
    raw_decl = export_extract_textdoc(obj.find("Single[@Name='Interface']"))
    variables = parse_iec_var_decls(raw_decl)
    impl = obj.find("Single[@Name='Implementation']")

    if tguid == V3_TYPE_INTERFACE:
        return PouInfo(
            name=name,
            pou_type="interface",
            language="ST",
            variables=variables,
            raw_decl=raw_decl,
            parent_pou="",
            member_kind="Interface",
        )
    if tguid == V3_TYPE_METHOD:
        lang, st_code, sfc, cfc, nwl = _decode_impl(impl, emb)
        return PouInfo(
            name=_qualify(parent_name, name),
            pou_type="method",
            language=lang,
            variables=variables,
            st_code=st_code,
            sfc=sfc,
            cfc=cfc,
            nwl=nwl,
            raw_decl=raw_decl,
            parent_pou=parent_name,
            member_kind="Method",
        )
    if tguid in (V3_TYPE_ACTION, V3_TYPE_TRANSITION):
        is_transition = tguid == V3_TYPE_TRANSITION
        lang, st_code, sfc, cfc, nwl = _decode_impl(impl, emb)
        return PouInfo(
            name=_qualify(parent_name, name),
            pou_type="transition" if is_transition else "action",
            language=lang,
            variables=variables,
            st_code=st_code,
            sfc=sfc,
            cfc=cfc,
            nwl=nwl,
            raw_decl=raw_decl,
            parent_pou=parent_name,
            member_kind="Transition" if is_transition else "Action",
        )
    if tguid == V3_TYPE_PROPERTY:
        is_itf = parent_type == V3_TYPE_INTERFACE
        return PouInfo(
            name=_qualify(parent_name, name),
            pou_type="property",
            language="ST",
            variables=variables,
            raw_decl=raw_decl,
            parent_pou=parent_name,
            member_kind="InterfaceProperty" if is_itf else "Property",
        )
    if tguid in (V3_TYPE_PROP_ACCESSOR, V3_TYPE_ITF_PROP_ACCESSOR):
        prop_name = by_guid.get(parent_gid, (parent_gid, "", ""))[0]
        grand_gid = by_guid.get(parent_gid, ("", "", ""))[1]
        grand_name = by_guid.get(grand_gid, (grand_gid, "", ""))[0]
        is_get = _export_is_get(obj, name)
        label = "Get" if is_get else "Set"
        lang, st_code, sfc, cfc, nwl = _decode_impl(impl, emb)
        return PouInfo(
            name=_qualify(grand_name, f"{prop_name}.{label}"),
            pou_type="property_get" if is_get else "property_set",
            language=lang,
            variables=variables,
            st_code=st_code,
            sfc=sfc,
            cfc=cfc,
            nwl=nwl,
            raw_decl=raw_decl,
            parent_pou=grand_name,
            member_kind="PropertyGet" if is_get else "PropertySet",
        )
    if tguid == V3_TYPE_ITF_METHOD:
        return PouInfo(
            name=_qualify(parent_name, name),
            pou_type="method",
            language="ST",
            variables=variables,
            raw_decl=raw_decl,
            parent_pou=parent_name,
            member_kind="InterfaceMethod",
        )
    return None


def _assemble_pous(
    top_pous: list[tuple[str, PouInfo]],
    child_order: dict[str, list[str]],
    objects: dict[str, PouInfo],
    interfaces: list[str],
) -> list[PouInfo]:
    result: list[PouInfo] = []
    seen: set[str] = set()

    def add_tree(guid: str, pou: PouInfo) -> None:
        if guid in seen:
            return
        seen.add(guid)
        result.append(pou)
        for child_guid in child_order.get(guid, []):
            child = objects.get(child_guid)
            if child is not None:
                add_tree(child_guid, child)

    for guid, pou in top_pous:
        add_tree(guid, pou)
    for guid in interfaces:
        pou = objects.get(guid)
        if pou is not None:
            add_tree(guid, pou)
    for guid, pou in objects.items():
        if guid not in seen:
            add_tree(guid, pou)
    return result


def parse_codesys_v3_export(data: bytes, source: str) -> ProjectSummary:
    """Parse a CODESYS V3 Native XML ``.export`` file."""
    warn = reject_unsafe_xml(data, source, max_bytes=MAX_NATIVE_EXPORT_XML_BYTES)
    if warn:
        summary = ProjectSummary(source=source, format_kind="codesys_v3_export")
        summary.warnings.append(warn)
        return summary
    root = ET.fromstring(data)
    summary = ProjectSummary(
        source=source,
        format_kind="codesys_v3_export",
        ide_version="CODESYS V3.5",
    )
    entries = root.findall(".//*[@Name='EntryList']/Single")
    by_guid: dict[str, tuple[str, str, str]] = {}
    for e in entries:
        mo = e.find("Single[@Name='MetaObject']")
        if mo is None:
            continue
        gid = (mo.findtext("Single[@Name='Guid']") or "").strip().lower()
        pgid = (mo.findtext("Single[@Name='ParentGuid']") or "").strip().lower()
        name = (mo.findtext("Single[@Name='Name']") or "").strip()
        by_guid[gid] = (name, pgid, (mo.findtext("Single[@Name='TypeGuid']") or "").strip().lower())

    def _path_of(gid: str) -> str:
        parts: list[str] = []
        cur = gid
        seen: set[str] = set()
        while cur and cur in by_guid and cur not in seen:
            seen.add(cur)
            nm, pg, _ = by_guid[cur]
            if nm:
                parts.append(nm)
            cur = pg
        return "/".join(reversed(parts))

    visus: list[str] = []
    oop_members: list[dict[str, str]] = []
    top_pous: list[tuple[str, PouInfo]] = []
    child_order: dict[str, list[str]] = {}
    objects: dict[str, PouInfo] = {}
    interfaces: list[str] = []
    for idx, e in enumerate(entries):
        mo = e.find("Single[@Name='MetaObject']")
        obj = e.find("Single[@Name='Object']")
        if mo is None:
            continue
        gid = (mo.findtext("Single[@Name='Guid']") or "").strip().lower()
        entry_key = gid or f"__entry_{idx}"
        name = (mo.findtext("Single[@Name='Name']") or "").strip()
        tguid = (mo.findtext("Single[@Name='TypeGuid']") or "").strip().lower()
        emb = [x.text.strip().lower() for x in mo.findall("Array[@Name='EmbeddedTypeGuids']/Single") if x.text]

        if tguid in (V3_TYPE_DEVICE, V3_TYPE_DEVICE_ALT):
            summary.meta.setdefault("devices", []).append(_path_of(gid))
        elif tguid in V3_OOP_KIND_MAP:
            oop_members.append({"kind": V3_OOP_KIND_MAP[tguid], "name": name})
            parent_gid = by_guid.get(gid, ("", "", ""))[1]
            if tguid == V3_TYPE_INTERFACE:
                interfaces.append(entry_key)
            elif parent_gid:
                child_order.setdefault(parent_gid, []).append(entry_key)
            if obj is not None:
                member = _build_export_member(gid, name, tguid, obj, by_guid, emb)
                if member is not None:
                    objects[entry_key] = member
        elif tguid == V3_TYPE_VISU:
            visus.append(name)
        elif tguid == V3_TYPE_GLOBAL_TEXT_LIST and obj is not None:
            tl = obj.findall("List[@Name='TextList']/Single")
            summary.meta["global_text_list_count"] = len(tl)
        elif tguid == V3_TYPE_TASK and obj is not None:
            prio = obj.findtext("Single[@Name='Priority']") or ""
            iv = obj.findtext(".//Single[@Name='Interval']") or ""
            calls = [c.text.strip() for c in obj.findall(".//Single[@Name='PouName']") if c.text]
            summary.tasks.append(TaskInfo(name=name, interval=iv, priority=prio, kind="Cyclic", calls=calls))
        elif tguid == V3_TYPE_LIBMAN and obj is not None:
            for item in obj.findall(".//Single[@Name='DefaultResolution']"):
                if item.text and item.text.strip() not in summary.libraries:
                    summary.libraries.append(item.text.strip())
        elif tguid == V3_TYPE_DUT and obj is not None:
            decl = export_extract_textdoc(obj.find("Single[@Name='Interface']"))
            summary.duts.append((name, decl))
        elif tguid in V3_GVL_TYPE_GUIDS and obj is not None:
            decl = export_extract_textdoc(obj.find("Single[@Name='Interface']"))
            summary.gvls[name or "GVL"] = parse_iec_var_decls(decl, "VAR_GLOBAL")
        elif tguid == V3_TYPE_POU and obj is not None:
            decl = export_extract_textdoc(obj.find("Single[@Name='Interface']"))
            impl = obj.find("Single[@Name='Implementation']")
            lang, st_code, sfc, cfc, nwl = _decode_impl(impl, emb)
            pou_type = pou_type_from_decl(decl)
            top_pous.append(
                (
                    entry_key,
                    PouInfo(
                        name=name,
                        pou_type=pou_type,
                        language=lang,
                        variables=parse_iec_var_decls(decl),
                        st_code=st_code,
                        sfc=sfc,
                        cfc=cfc,
                        nwl=nwl,
                        raw_decl=decl,
                    ),
                )
            )
    summary.pous = _assemble_pous(top_pous, child_order, objects, interfaces)
    link_sfc_bodies(summary.pous)
    if visus:
        summary.meta["visualizations"] = visus
    if oop_members:
        summary.meta["oop_members"] = oop_members
    return summary
