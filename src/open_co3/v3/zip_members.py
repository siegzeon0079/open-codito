"""OOP / Interface child-POU decoding for CODESYS V3 ZIP containers.

Children are linked through ``MetaObject.ParentGuid`` in their ``.meta``
files (the POU ``ChildObjectGuids`` list is empty in the corpus).  This
module decodes the child ``.object`` payloads into qualified
:class:`PouInfo` entries while preserving the legacy ``oop_members`` list.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..detect import language_from_impl
from ..iec_decl import parse_iec_var_decls
from ..ir.models import PouInfo
from . import cfc as cfc_dec
from . import ld2 as ld2_dec
from . import nwl as nwl_dec
from . import sfc as sfc_dec
from .guids import (
    V3_IMPL_LANGUAGE_GUID_ALIASES,
    V3_IMPL_LANGUAGE_GUIDS,
    V3_OOP_KIND_MAP,
    V3_TYPE_ACTION,
    V3_TYPE_INTERFACE,
    V3_TYPE_ITF_METHOD,
    V3_TYPE_ITF_PROP_ACCESSOR,
    V3_TYPE_METHOD,
    V3_TYPE_PROP_ACCESSOR,
    V3_TYPE_PROPERTY,
    V3_TYPE_TRANSITION,
)
from .wire import extract_text_document


def decode_implementation(
    impl: Any,
) -> tuple[str, str, dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
    """Decode one implementation payload into ``(lang, st_code, sfc, cfc, nwl)``."""
    lang = "UNKNOWN"
    st_code = ""
    sfc = None
    cfc = None
    nwl = None
    if not isinstance(impl, dict):
        return lang, st_code, sfc, cfc, nwl
    lang = language_from_impl(
        impl, V3_IMPL_LANGUAGE_GUIDS, V3_IMPL_LANGUAGE_GUID_ALIASES
    )
    if lang == "ST":
        st_code = extract_text_document(impl)
    elif lang == "NWL":
        nwl = nwl_dec.summarize(impl)
        lang = str(nwl["mode"]).upper()
    elif lang == "LD":
        nwl = ld2_dec.summarize(impl)
    elif lang == "CFC":
        cfc = cfc_dec.decode_cfc(impl)
    elif lang == "SFC":
        sfc = sfc_dec.decode_sfc(impl)
    return lang, st_code, sfc, cfc, nwl


def _decode_body(
    oval: dict[str, Any],
) -> tuple[str, str, dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
    impl = oval.get("Implementation")
    if not isinstance(impl, dict):
        return "ST", "", None, None, None
    return decode_implementation(impl)


def _is_get_accessor(oval: dict[str, Any], name: str) -> bool:
    value = oval.get("IsGet")
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip():
        return value.strip().lower() in ("true", "1", "yes")
    return name.strip().lower() != "set"


def _qualify(parent: str, name: str) -> str:
    return f"{parent}.{name}" if parent else name


def _build_member(
    guid: str,
    name: str,
    tguid: str,
    mobj: dict[str, Any],
    metas: dict[str, dict[str, Any]],
    oval: dict[str, Any],
) -> PouInfo:
    parent_guid = str(mobj.get("ParentGuid") or "")
    parent_meta = metas.get(parent_guid, {})
    parent_type = str(parent_meta.get("TypeGuid") or "")
    parent_name = str(parent_meta.get("Name") or parent_guid)
    raw_decl = extract_text_document(oval.get("Interface"))
    variables = parse_iec_var_decls(raw_decl)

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
        lang, st_code, sfc, cfc, nwl = _decode_body(oval)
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
        lang, st_code, sfc, cfc, nwl = _decode_body(oval)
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
        prop_name = str(parent_meta.get("Name") or parent_guid)
        grand_guid = str(parent_meta.get("ParentGuid") or "")
        grand_name = str(metas.get(grand_guid, {}).get("Name") or grand_guid)
        is_get = _is_get_accessor(oval, name)
        label = "Get" if is_get else "Set"
        lang, st_code, sfc, cfc, nwl = _decode_body(oval)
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

    return None  # pragma: no cover - all mapped OOP GUIDs handled above


def decode_oop_members(
    metas: dict[str, dict[str, Any]],
    names: set[str],
    read_blob: Callable[[str], bytes],
    deserialize_fn: Callable[..., Any],
    schemas: Any,
    st: Any,
) -> dict[str, Any]:
    """Decode every OOP/Interface object in a V3 ZIP container.

    Returns ``oop_members`` (legacy metadata), ``child_order`` (parent guid
    to child guid list), ``objects`` (guid to :class:`PouInfo`) and the
    top-level ``interfaces`` list.
    """
    oop_members: list[dict[str, str]] = []
    child_order: dict[str, list[str]] = {}
    objects: dict[str, PouInfo] = {}
    interfaces: list[str] = []

    for guid, mobj in metas.items():
        tguid = str(mobj.get("TypeGuid") or "")
        if tguid not in V3_OOP_KIND_MAP:
            continue
        name = str(mobj.get("Name") or guid)
        parent_guid = str(mobj.get("ParentGuid") or "")
        parent_name = str(metas.get(parent_guid, {}).get("Name") or "")
        oop_members.append(
            {"name": name, "kind": V3_OOP_KIND_MAP[tguid], "parent": parent_name}
        )
        if tguid == V3_TYPE_INTERFACE:
            interfaces.append(guid)
        elif parent_guid:
            child_order.setdefault(parent_guid, []).append(guid)

        obj_file = guid + ".object"
        if obj_file not in names:
            continue
        try:
            oval = deserialize_fn(read_blob(obj_file), schemas, st)
        except Exception:
            continue
        if not isinstance(oval, dict):
            continue
        pou = _build_member(guid, name, tguid, mobj, metas, oval)
        if pou is not None:
            objects[guid] = pou

    return {
        "oop_members": oop_members,
        "child_order": child_order,
        "objects": objects,
        "interfaces": interfaces,
    }


def assemble_pous(
    top_pous: list[tuple[str, PouInfo]], oop: dict[str, Any]
) -> list[PouInfo]:
    """Order top-level POUs/interfaces with children right after parents."""
    result: list[PouInfo] = []
    child_order: dict[str, list[str]] = oop["child_order"]
    objects: dict[str, PouInfo] = oop["objects"]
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
    for guid in oop["interfaces"]:
        pou = objects.get(guid)
        if pou is not None:
            add_tree(guid, pou)
    for guid, pou in objects.items():
        if guid not in seen:
            add_tree(guid, pou)
    return result
