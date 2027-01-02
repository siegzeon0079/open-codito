"""CODESYS File-Based Storage (FBS) projects — ``.fbsproj`` / ``.fbslib``.

Clean-room parser for the public FBS on-disk layout (CODESYS "File-Based
Storage" whitepapers): a project *is* a folder tree.  Programming objects
are plain ST files named ``<Name>.<class>.<language>`` (e.g. ``Timer.fb.st``,
``PLC_PRG.prg.st``); object metadata is JSON (``ProjectInfo.json``); object
kinds without a text representation fall back to ``<Name>.<kind>.xml.v3``
(``.export``-style XML, inventoried but not deep-parsed).  Objects with
children live in a folder named ``<parent>.<class>.<language>^``.

The same tree zipped into a single archive (including ``.fbslibpack``
bundles) is also supported — entries are mapped to the folder layout
without extracting anything to disk.
"""

from __future__ import annotations

import io
import json
import pathlib
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable

from ..iec_decl import parse_iec_var_decls
from ..ir.models import PouInfo, ProjectSummary, TaskInfo
from ..ir.sfc_link import link_sfc_bodies
from ..safe_io import SafeZipFile
from ..xml.helpers import reject_unsafe_xml
from . import xml_v3

MAX_FBS_FILE_BYTES = 16 * 1024 * 1024
FBS_ROOT_SUFFIXES = (".fbsproj", ".fbslib")
FBS_ARCHIVE_SUFFIXES = (".fbsproj", ".fbslib", ".fbslibpack")

_ST_CLASS_RE = re.compile(
    r"^(?P<name>.+)\.(?P<cls>prg|fb|fun|fn|meth|act|gvl|dut|prop|itf|trans)\.st\^?$",
    re.IGNORECASE,
)
_OBJ_FOLDER_RE = re.compile(
    r"^(?P<name>.+)\.(?P<cls>prg|fb|fun|fn|meth|act|gvl|dut|prop|itf|trans)\.(?:st|xml\.v3)\^?$",
    re.IGNORECASE,
)
_XMLV3_RE = re.compile(r"^(?P<stem>.+)\.xml\.v3\^?$", re.IGNORECASE)
_ACCESSOR_RE = re.compile(r"^(?P<label>Get|Set)\.st\^?$", re.IGNORECASE)
_POU_CLASSES = {"prg": "program", "fb": "function_block", "fun": "function", "fn": "function"}
_MEMBER_CLASSES = {
    "meth": "method",
    "act": "action",
    "prop": "property",
    "itf": "interface",
    "trans": "transition",
}


def is_fbs_root(path: pathlib.Path) -> bool:
    """True for an FBS project/library root folder (``.fbsproj`` / ``.fbslib``)."""
    return path.is_dir() and path.name.lower().endswith(FBS_ROOT_SUFFIXES)


def looks_like_fbs_zip(names: Iterable[str], source: str) -> bool:
    """Heuristic: is this ZIP an FBS tree (or ``.fbslibpack``) bundle?"""
    name_list = list(names)
    if source.lower().endswith(FBS_ARCHIVE_SUFFIXES) and any(
        n.lower().endswith(".st") or n.lower().endswith(".json") for n in name_list
    ):
        return True
    if any(pathlib.PurePosixPath(n).name == "ProjectInfo.json" for n in name_list):
        return True
    return any(re.search(r"\.(prg|fb|fun|gvl|dut)\.st$", n, re.IGNORECASE) for n in name_list)


def _split_st_object(text: str) -> tuple[str, str]:
    """Tolerantly split an FBS ST object into (declaration, body)."""
    lines = text.splitlines()
    last_end_var = -1
    for idx, line in enumerate(lines):
        if re.match(r"^\s*END_VAR\b", line, re.IGNORECASE):
            last_end_var = idx
    if last_end_var < 0:
        return text.strip(), ""
    decl = "\n".join(lines[: last_end_var + 1]).strip()
    body = "\n".join(lines[last_end_var + 1 :]).strip()
    return decl, body


def _parent_folder(parts: list[str]) -> tuple[str, str]:
    """Owner ``(name, class)`` from the parent ``<Name>.<class>.<lang>^`` folder."""
    if len(parts) < 2:
        return "", ""
    m = _OBJ_FOLDER_RE.match(parts[-2])
    return (m.group("name"), m.group("cls").lower()) if m else (parts[-2].rstrip("^").rsplit(".", 2)[0], "")


def _parent_of(parts: list[str]) -> str:
    return _parent_folder(parts)[0]


def _qualify(parent: str, name: str) -> str:
    return f"{parent}.{name}" if parent else name


def _split_member_st(text: str, cls: str) -> tuple[str, str]:
    """Split an FBS member ST file into declaration and body."""
    decl, body = _split_st_object(text)
    if body or not decl or cls == "itf":
        return decl, body
    if re.search(r"\bVAR(?:_[A-Z]+)?\b", decl, re.IGNORECASE):
        return decl, body
    header = re.match(
        r"^\s*(?:ACTION|TRANSITION|METHOD|PROPERTY)\b[^\n]*", decl, re.IGNORECASE
    )
    if header:
        rest = decl[header.end() :].lstrip("\r\n")
        if rest:
            return header.group(0).strip(), rest.strip()
        return decl, body
    if cls in ("act", "trans", "get", "set"):
        return "", decl
    return decl, body


def _decode_taskconfig(data: bytes, fallback_name: str) -> TaskInfo:
    """Best-effort task info from a ``*.taskconfig.xml.v3`` fallback object."""
    name, interval, priority, kind, calls = fallback_name, "", "", "", []
    try:
        if reject_unsafe_xml(data, fallback_name):
            return TaskInfo(name=fallback_name, kind="Cyclic")
        root = ET.fromstring(data)
        iv = root.findtext(".//Single[@Name='Interval']")
        if iv:
            interval = iv.strip()
        prio = root.findtext(".//Single[@Name='Priority']")
        if prio:
            priority = prio.strip()
        k = root.findtext(".//Single[@Name='Kindoftask']")
        if k:
            kind = k.strip()
        nm = root.findtext(".//Single[@Name='Name']")
        if nm and nm.strip():
            name = nm.strip()
        calls = [c.text.strip() for c in root.findall(".//Single[@Name='PouName']") if c.text]
    except ET.ParseError:
        pass
    return TaskInfo(name=name, interval=interval, priority=priority, kind=kind or "Cyclic", calls=calls)


def parse_fbs_files(files: list[tuple[str, bytes]], source: str, format_kind: str) -> ProjectSummary:
    """Parse FBS object files (sorted ``(relpath, data)`` pairs) into a summary."""
    summary = ProjectSummary(source=source, format_kind=format_kind, ide_version="CODESYS FBS")
    fallback_xml = 0
    top_pous: list[PouInfo] = []
    children_by_parent: dict[str, list[PouInfo]] = {}

    def record_oop(name: str, kind: str, parent: str) -> None:
        summary.meta.setdefault("oop_members", []).append(
            {"name": name, "kind": kind, "parent": parent}
        )

    def add_child(parent: str, pou: PouInfo) -> None:
        children_by_parent.setdefault(parent, []).append(pou)

    for rel, data in sorted(files):
        parts = [p for p in rel.split("/") if p]
        fname = parts[-1] if parts else ""
        if fname == "ProjectInfo.json":
            try:
                props = json.loads(data.decode("utf-8", errors="replace"))
                if isinstance(props, dict):
                    summary.meta["project_info"] = {
                        k.lower(): v for k, v in props.items()
                        if k in ("Company", "Title", "Author", "Description", "DefaultNamespace", "Released", "Version")
                        and v not in (None, "")
                    }
            except (ValueError, UnicodeDecodeError):
                summary.warnings.append("ProjectInfo.json is not valid JSON (skipped)")
            continue
        acc_m = _ACCESSOR_RE.match(fname)
        if acc_m and len(parts) >= 3:
            prop_folder = parts[-2]
            prop_m = _ST_CLASS_RE.match(prop_folder)
            if prop_m and prop_m.group("cls").lower() == "prop":
                prop_name = prop_m.group("name")
                grand_name, grand_cls = _parent_folder(parts[:-1])
                label = acc_m.group("label").capitalize()
                is_get = label.lower() == "get"
                text = data.decode("utf-8", errors="replace")
                decl, body = _split_member_st(text, label.lower())
                qualified_prop = _qualify(grand_name, prop_name)
                add_child(
                    qualified_prop,
                    PouInfo(
                        name=f"{qualified_prop}.{label}",
                        pou_type="property_get" if is_get else "property_set",
                        language="ST",
                        variables=parse_iec_var_decls(decl),
                        st_code=body,
                        raw_decl=decl,
                        parent_pou=grand_name,
                        member_kind="PropertyGet" if is_get else "PropertySet",
                    ),
                )
                record_oop(
                    label,
                    "itf_prop_accessor" if grand_cls == "itf" else "prop_accessor",
                    prop_name,
                )
                continue
        m = _ST_CLASS_RE.match(fname)
        if m:
            name, cls = m.group("name"), m.group("cls").lower()
            text = data.decode("utf-8", errors="replace")
            parent_name, parent_cls = _parent_folder(parts)
            qualified = _qualify(parent_name, name)
            if cls == "gvl":
                summary.gvls[name] = parse_iec_var_decls(text, default_scope="VAR_GLOBAL")
            elif cls == "dut":
                summary.duts.append((name, text.strip()))
            elif cls in _POU_CLASSES:
                decl, body = _split_st_object(text)
                top_pous.append(
                    PouInfo(
                        name=name,
                        pou_type=_POU_CLASSES[cls],
                        language="ST",
                        variables=parse_iec_var_decls(decl),
                        st_code=body,
                        raw_decl=decl,
                    )
                )
            elif cls == "meth":
                decl, body = _split_member_st(text, cls)
                is_itf = parent_cls == "itf"
                add_child(
                    parent_name,
                    PouInfo(
                        name=qualified,
                        pou_type="method",
                        language="ST",
                        variables=parse_iec_var_decls(decl),
                        st_code=body,
                        raw_decl=decl,
                        parent_pou=parent_name,
                        member_kind="InterfaceMethod" if is_itf else "Method",
                    ),
                )
                record_oop(name, "method", _parent_of(parts))
            elif cls in ("act", "trans"):
                decl, body = _split_member_st(text, cls)
                is_trans = cls == "trans"
                ptype = "transition" if is_trans else "action"
                add_child(
                    parent_name,
                    PouInfo(
                        name=qualified,
                        pou_type=ptype,
                        language="ST",
                        variables=parse_iec_var_decls(decl),
                        st_code=body,
                        raw_decl=decl,
                        parent_pou=parent_name,
                        member_kind="Transition" if is_trans else "Action",
                    ),
                )
                record_oop(name, ptype, _parent_of(parts))
            elif cls == "prop":
                decl, body = _split_member_st(text, cls)
                is_itf = parent_cls == "itf"
                add_child(
                    parent_name,
                    PouInfo(
                        name=qualified,
                        pou_type="property",
                        language="ST",
                        variables=parse_iec_var_decls(decl),
                        st_code=body,
                        raw_decl=decl,
                        parent_pou=parent_name,
                        member_kind="InterfaceProperty" if is_itf else "Property",
                    ),
                )
                record_oop(name, "property", _parent_of(parts))
            elif cls == "itf":
                decl, body = _split_member_st(text, cls)
                iface = PouInfo(
                    name=qualified,
                    pou_type="interface",
                    language="ST",
                    variables=parse_iec_var_decls(decl),
                    st_code=body,
                    raw_decl=decl,
                    parent_pou=parent_name,
                    member_kind="Interface",
                )
                if parent_name:
                    add_child(parent_name, iface)
                else:
                    top_pous.append(iface)
                record_oop(name, "interface", _parent_of(parts))
            else:
                record_oop(name, _MEMBER_CLASSES.get(cls, cls), _parent_of(parts))
            continue
        xm = _XMLV3_RE.match(fname)
        if xm:
            stem = xm.group("stem")
            kind_tok = stem.rsplit(".", 1)[-1].lower()
            if kind_tok in ("device", "application", "plclogic"):
                summary.meta.setdefault("devices", []).append(stem.rsplit(".", 1)[0])
            elif kind_tok == "taskconfig":
                summary.tasks.append(_decode_taskconfig(data, stem.rsplit(".", 1)[0]))
            elif (pou := xml_v3.decode_pou_xml_v3(data, stem, rel)) is not None:
                parent_name, _ = _parent_folder(parts)
                if parent_name and pou.pou_type in ("action", "transition", "method"):
                    short = pou.name
                    pou.name = _qualify(parent_name, short)
                    pou.parent_pou = parent_name
                    add_child(parent_name, pou)
                    record_oop(short, pou.pou_type, parent_name)
                else:
                    top_pous.append(pou)
                continue
            fallback_xml += 1
            continue
    result: list[PouInfo] = []
    seen: set[str] = set()

    def add_tree(pou: PouInfo) -> None:
        if pou.name in seen:
            return
        seen.add(pou.name)
        result.append(pou)
        for child in children_by_parent.get(pou.name, []):
            add_tree(child)

    for pou in top_pous:
        add_tree(pou)
    for children in children_by_parent.values():
        for pou in children:
            add_tree(pou)
    summary.pous = result
    link_sfc_bodies(summary.pous)
    if fallback_xml:
        summary.meta["xml_v3_fallback_objects"] = fallback_xml
    return summary


def parse_fbs_folder(root: pathlib.Path, source: str) -> ProjectSummary:
    """Parse an on-disk FBS project/library folder tree."""
    kind = "fbs_library" if root.name.lower().endswith(".fbslib") else "fbs_project"
    root_resolved = root.resolve()
    files: list[tuple[str, bytes]] = []
    warnings: list[str] = []
    for fp in sorted(root.rglob("*")):
        rel = fp.relative_to(root).as_posix()
        if fp.is_symlink():
            warnings.append(f"{rel}: skipped symlink in FBS project")
            continue
        try:
            fp.resolve().relative_to(root_resolved)
        except ValueError:
            warnings.append(f"{rel}: skipped path outside FBS project root")
            continue
        except (OSError, RuntimeError) as exc:
            warnings.append(f"{rel}: could not safely resolve FBS path ({exc})")
            continue
        if not fp.is_file():
            continue
        try:
            if fp.stat().st_size > MAX_FBS_FILE_BYTES:
                warnings.append(
                    f"{rel}: skipped file larger than the {MAX_FBS_FILE_BYTES:,}-byte FBS file cap"
                )
                continue
            with fp.open("rb") as stream:
                data = stream.read(MAX_FBS_FILE_BYTES + 1)
        except OSError as exc:
            warnings.append(f"{rel}: could not read FBS file ({exc})")
            continue
        if len(data) > MAX_FBS_FILE_BYTES:
            warnings.append(
                f"{rel}: skipped file larger than the {MAX_FBS_FILE_BYTES:,}-byte FBS file cap"
            )
            continue
        files.append((rel, data))
    summary = parse_fbs_files(files, source, kind)
    summary.warnings.extend(warnings)
    return summary


def parse_fbs_zip(data: bytes, source: str, depth: int = 0) -> ProjectSummary:
    """Parse a zipped FBS folder tree (or ``.fbslibpack``) without extraction."""
    kind = "fbs_libpack" if source.lower().endswith(".fbslibpack") else "fbs_project"
    with SafeZipFile(io.BytesIO(data), source, depth=depth) as zf:
        files = [(n, zf.read(n)) for n in sorted(zf.namelist()) if not n.endswith("/")]
    return parse_fbs_files(files, source, kind)
