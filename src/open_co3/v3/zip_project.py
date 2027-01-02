"""Unencrypted CODESYS V3 ZIP containers (``.project`` / ``.compiled-library``).

Two passes over the ``.meta`` object tree: deserialize every object, then
decode devices, POUs (ST / NWL / CFC / SFC), compiled POU stubs, GVLs,
DUTs, tasks, libraries and project info into a :class:`ProjectSummary`.
"""

from __future__ import annotations

import io
from typing import Any

from ..detect import is_v3_zip_project, language_from_embedded
from ..iec_decl import parse_iec_var_decls, pou_type_from_decl
from ..ir.models import PouInfo, ProjectSummary, TaskInfo
from ..ir.sfc_link import link_sfc_bodies
from ..safe_io import SafeZipFile
from . import zip_members
from .compiled_lib import (
    is_compiled_library,
    language_model_meta,
    parse_lmd_html_docs,
    profile_ide_version,
)
from .guids import (
    V3_GVL_TYPE_GUIDS,
    V3_IMPL_LANGUAGE_GUID_ALIASES,
    V3_IMPL_LANGUAGE_GUIDS,
    V3_TYPE_COMPILED_POU,
    V3_TYPE_DEVICE,
    V3_TYPE_DEVICE_ALT,
    V3_TYPE_DUT,
    V3_TYPE_GLOBAL_TEXT_LIST,
    V3_TYPE_LIBMAN,
    V3_TYPE_POU,
    V3_TYPE_PROJECT_INFO,
    V3_TYPE_TASK,
    V3_TYPE_VISU,
)
from .recover import attach_recovery
from .wire import (
    StringTable,
    deserialize,
    extract_text_document,
    parse_schema_table,
    parse_string_table,
)

__all__ = ["is_v3_zip_project", "parse_v3_zip_project"]

_ZERO_GUID = "00000000-0000-0000-0000-000000000000"


def _device_entry(mobj: dict[str, Any], metas: dict[str, dict[str, Any]]) -> dict[str, Any]:
    props = mobj.get("Properties")
    ident: dict[str, Any] = {}
    module_type: Any = None
    if isinstance(props, dict):
        for val in props.values():
            if not isinstance(val, dict):
                continue
            cand = val.get("DeviceIdentification")
            if isinstance(cand, dict):
                ident = cand
            if module_type is None and val.get("ModuleType") is not None:
                module_type = val["ModuleType"]
    device_id = ident.get("Id")
    if device_id in (None, ""):
        device_id = str(mobj.get("Guid") or "")
    dtype = ident.get("Type")
    if dtype is None:
        dtype = module_type
    if dtype is None:
        dtype = str(mobj.get("TypeGuid") or "")
    parent_guid = str(mobj.get("ParentGuid") or "")
    parent = ""
    if parent_guid and parent_guid != _ZERO_GUID:
        parent = str(metas.get(parent_guid, {}).get("Name") or "")
    return {
        "name": str(mobj.get("Name") or ""),
        "parent": parent,
        "device_id": str(device_id),
        "type": dtype,
    }


def parse_v3_zip_project(
    data: bytes, source: str, recover_strings: bool = False, depth: int = 0
) -> ProjectSummary:
    """Parse an unencrypted V3 ZIP project or compiled library.

    With ``recover_strings`` the SP13-downgrade string-table recovery of
    :mod:`open_co3.v3.recover` runs as well (advisory notes only).
    """
    with SafeZipFile(io.BytesIO(data), source, depth=depth) as proj:
        names = set(proj.namelist())
        st: StringTable = parse_string_table(
            proj.read("__shared_data_storage_string_table__.auxiliary")
        )
        schemas = parse_schema_table(
            proj.read("__shared_data_storage_schema_table__.auxiliary"), st
        )

        compiled = is_compiled_library(names, source)
        ide_ver = ""
        if "profile.auxiliary" in names:
            ide_ver = profile_ide_version(proj.read("profile.auxiliary"))

        summary = ProjectSummary(
            source=source,
            format_kind="v3_zip_compiled_lib" if compiled else "v3_zip_project",
            ide_version=ide_ver or ("CODESYS V3 CompiledLib" if compiled else "CODESYS V3.5"),
            meta={
                "string_table_entries": len(st),
                "schema_count": len(schemas),
                "devices": [],
                "visualizations": [],
                "oop_members": [],
            },
        )
        if "__languagemodel.auxiliary" in names:
            summary.meta.update(language_model_meta(proj.read("__languagemodel.auxiliary")))

        lmd_docs: dict[str, dict[str, Any]] = {}
        if "__lmd__.auxiliary" in names:
            lmd_docs = parse_lmd_html_docs(proj.read("__lmd__.auxiliary"), depth=depth + 1)
            summary.meta["lmd_docs_symbols"] = len(lmd_docs)

        # Pass 1: deserialize all .meta files using the Layer 1 schema deserializer
        metas: dict[str, dict[str, Any]] = {}
        for mf in sorted(f for f in names if f.endswith(".meta")):
            guid = mf[:-5]
            mobj = deserialize(proj.read(mf), schemas, st)
            if isinstance(mobj, dict):
                metas[guid] = mobj

        # Pass 2: decode devices, POUs, compiled POU stubs, GVLs, DUTs, tasks, libraries
        seen_libs: set[str] = set()
        top_pous: list[tuple[str, PouInfo]] = []
        for guid, mobj in metas.items():
            name = str(mobj.get("Name") or guid)
            tguid = str(mobj.get("TypeGuid") or "")

            if tguid == V3_TYPE_VISU:
                summary.meta["visualizations"].append(name)
                continue
            if tguid in (V3_TYPE_DEVICE, V3_TYPE_DEVICE_ALT):
                summary.meta["devices"].append(_device_entry(mobj, metas))
                continue

            obj_file = guid + ".object"
            if tguid == V3_TYPE_COMPILED_POU:
                orig_type = V3_TYPE_POU
                embed_guids: list[str] = []
                if obj_file in names:
                    try:
                        cobj = deserialize(proj.read(obj_file), schemas, st)
                        if isinstance(cobj, dict):
                            orig_type = str(cobj.get("OriginalObjectTypeGuid") or V3_TYPE_POU)
                            embed_guids = [
                                str(g) for g in (cobj.get("OriginalEmbeddedObjectTypeGuid") or [])
                            ]
                    except Exception as exc:
                        summary.warnings.append(f"Could not deserialize compiled stub {name}: {exc}")

                doc = lmd_docs.get(name)
                if orig_type in V3_GVL_TYPE_GUIDS:
                    summary.gvls[name] = list(doc["variables"]) if doc else []
                    continue
                if orig_type == V3_TYPE_DUT:
                    if doc and doc["variables"]:
                        fields_txt = "\n".join(
                            f"    {v.name} : {v.data_type}"
                            + (f" := {v.initial}" if v.initial else "")
                            + ";"
                            for v in doc["variables"]
                        )
                        decl_txt = f"TYPE {name} :\nSTRUCT\n{fields_txt}\nEND_STRUCT\nEND_TYPE"
                    else:
                        decl_txt = f"TYPE {name} : (* compiled DUT *)"
                    summary.duts.append((name, decl_txt))
                    continue

                orig_lang = language_from_embedded(
                    embed_guids, V3_IMPL_LANGUAGE_GUIDS, V3_IMPL_LANGUAGE_GUID_ALIASES
                )
                pou_kind = doc["kind"] if doc else "compiled_pou"
                vlist = list(doc["variables"]) if doc else []
                top_pous.append(
                    (guid, PouInfo(name=name, pou_type=pou_kind, language=orig_lang, variables=vlist))
                )
                continue

            if obj_file not in names:
                continue

            if tguid not in (
                V3_TYPE_POU,
                *V3_GVL_TYPE_GUIDS,
                V3_TYPE_DUT,
                V3_TYPE_TASK,
                V3_TYPE_LIBMAN,
                V3_TYPE_PROJECT_INFO,
                V3_TYPE_GLOBAL_TEXT_LIST,
            ):
                continue

            try:
                oval = deserialize(proj.read(obj_file), schemas, st)
            except Exception as exc:
                if tguid != V3_TYPE_LIBMAN:
                    summary.warnings.append(f"Could not deserialize {name} ({tguid[:8]}): {exc}")
                continue

            if not isinstance(oval, dict):
                continue

            if tguid == V3_TYPE_POU:
                raw_decl = extract_text_document(oval.get("Interface"))
                pou_type = pou_type_from_decl(raw_decl)
                vlist = parse_iec_var_decls(raw_decl, default_scope="VAR")

                impl = oval.get("Implementation")
                if isinstance(impl, dict):
                    lang, st_code, sfc, cfc, nwl = zip_members.decode_implementation(impl)
                else:
                    lang, st_code, sfc, cfc, nwl = "UNKNOWN", "", None, None, None
                top_pous.append(
                    (
                        guid,
                        PouInfo(
                            name=name,
                            pou_type=pou_type,
                            language=lang,
                            variables=vlist,
                            st_code=st_code,
                            sfc=sfc,
                            cfc=cfc,
                            nwl=nwl,
                            raw_decl=raw_decl,
                        ),
                    )
                )
            elif tguid in V3_GVL_TYPE_GUIDS:
                decl = extract_text_document(oval.get("Interface") or oval)
                summary.gvls[name] = parse_iec_var_decls(decl, default_scope="VAR_GLOBAL")
            elif tguid == V3_TYPE_DUT:
                decl = extract_text_document(oval.get("Interface") or oval)
                summary.duts.append((name, decl.strip()))
            elif tguid == V3_TYPE_TASK:
                kind = str(oval.get("Kindoftask") or "")
                prio = str(oval.get("Priority") or "")
                interval = ""
                iv = oval.get("Interval")
                if isinstance(iv, dict):
                    interval = str(iv.get("Interval") or "")
                calls: list[str] = []
                for pi in oval.get("PouList") or []:
                    if isinstance(pi, dict) and pi.get("Name"):
                        calls.append(str(pi["Name"]))
                core = ""
                raw_core = oval.get("Core")
                if raw_core is not None and str(raw_core).strip():
                    core = str(raw_core).strip()
                summary.tasks.append(
                    TaskInfo(
                        name=name,
                        interval=interval,
                        priority=prio,
                        kind=kind,
                        calls=calls,
                        core=core,
                    )
                )
            elif tguid == V3_TYPE_LIBMAN:
                for item in oval.get("Items") or []:
                    if not isinstance(item, dict):
                        continue
                    lib_str = str(
                        item.get("DefaultResolution")
                        or item.get("Title")
                        or item.get("Name")
                        or ""
                    ).strip()
                    if lib_str and lib_str not in seen_libs:
                        seen_libs.add(lib_str)
                        summary.libraries.append(lib_str)
            elif tguid == V3_TYPE_PROJECT_INFO:
                props = oval.get("Properties")
                if isinstance(props, dict):
                    pinfo: dict[str, Any] = {}
                    for k in ("Company", "Title", "Author", "Description", "DefaultNamespace", "Released"):
                        if k in props and props[k] not in (None, ""):
                            pinfo[k.lower()] = props[k]
                    ver = props.get("Version")
                    if isinstance(ver, dict) and ver.get("Version"):
                        pinfo["version"] = str(ver["Version"])
                    elif isinstance(ver, str) and ver:
                        pinfo["version"] = ver
                    if pinfo:
                        summary.meta["project_info"] = pinfo
            elif tguid == V3_TYPE_GLOBAL_TEXT_LIST:
                tl = oval.get("TextList")
                if isinstance(tl, list):
                    summary.meta["global_text_list_count"] = len(tl)

        oop = zip_members.decode_oop_members(
            metas, names, proj.read, deserialize, schemas, st
        )
        summary.meta["oop_members"] = oop["oop_members"]
        summary.pous = zip_members.assemble_pous(top_pous, oop)
        link_sfc_bodies(summary.pous)

    if recover_strings:
        attach_recovery(summary, st)
    return summary
