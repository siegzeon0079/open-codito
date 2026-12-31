"""Shared PLCopen XML helpers (namespace-tolerant element access)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from ..ir.models import VarDecl
from ..safe_io import MAX_XML_BYTES


def reject_unsafe_xml(data: bytes, source: str, *, max_bytes: int = MAX_XML_BYTES) -> str:
    """Return a structured warning when XML input is unsafe, else an empty string.

    Guards against DTD/ENTITY declarations (billion-laughs / XXE — a
    DOCTYPE never legitimately appears in PLCopen, export or symbol
    configuration documents) and against oversized documents, without
    crashing the caller.
    """
    if len(data) > max_bytes:
        return (
            f"{source} ({len(data):,} B) exceeds the {max_bytes // (1024 * 1024)} MiB "
            "XML size cap; rejected without parsing"
        )
    encoding = ""
    for bom, candidate in (
        (b"\x00\x00\xfe\xff", "utf-32"),
        (b"\xff\xfe\x00\x00", "utf-32"),
        (b"\xfe\xff", "utf-16"),
        (b"\xff\xfe", "utf-16"),
    ):
        if data.startswith(bom):
            encoding = candidate
            break
    if not encoding:
        sample = data[:256]
        even_nuls = sample[::2].count(0)
        odd_nuls = sample[1::2].count(0)
        if odd_nuls > len(sample) // 4:
            encoding = "utf-16-le"
        elif even_nuls > len(sample) // 4:
            encoding = "utf-16-be"
    try:
        text = data.decode(encoding or "utf-8", errors="ignore")
    except (LookupError, UnicodeError):
        try:
            text = data.decode("utf-8", errors="ignore")
        except UnicodeError:
            text = data.decode("latin-1", errors="ignore")
    upper = text.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        return f"{source}: rejected XML with DTD/ENTITY declarations (XXE/billion-laughs guard)"
    return ""


def local_name(tag: str) -> str:
    """Strip an XML namespace from a tag name."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def find_children(el: ET.Element, name: str) -> list[ET.Element]:
    """Direct child elements whose local tag equals ``name``."""
    return [c for c in el if local_name(c.tag) == name]


def find_first(el: ET.Element, name: str) -> ET.Element | None:
    """First direct child element whose local tag equals ``name``."""
    for c in el:
        if local_name(c.tag) == name:
            return c
    return None


def add_data_map(el: ET.Element) -> dict[str, list[ET.Element]]:
    """Map ``addData`` ``data@name`` values to their elements."""
    out: dict[str, list[ET.Element]] = {}
    ad = find_first(el, "addData")
    if ad is None:
        return out
    for d in find_children(ad, "data"):
        key = d.attrib.get("name", "")
        out.setdefault(key, []).append(d)
    return out


def xhtml_text(el: ET.Element | None) -> str:
    """Extract text from an ``<xhtml>`` wrapper (or the element itself)."""
    if el is None:
        return ""
    xh = find_first(el, "xhtml")
    if xh is not None:
        return "".join(xh.itertext()).strip("\r\n")
    return "".join(el.itertext()).strip("\r\n")


def parse_plcopen_type(type_el: ET.Element | None) -> str:
    """Convert a PLCopen type element into an IEC type string."""
    if type_el is None or len(type_el) == 0:
        return "UNKNOWN"
    child = type_el[0]
    lname = local_name(child.tag)
    if lname == "derived":
        return child.attrib.get("name", "DERIVED")
    if lname == "array":
        dims = [
            f"{d.attrib.get('lower', '0')}..{d.attrib.get('upper', '0')}"
            for d in find_children(child, "dimension")
        ]
        base = parse_plcopen_type(find_first(child, "baseType"))
        return f"ARRAY[{', '.join(dims)}] OF {base}"
    if lname in ("string", "wstring"):
        length = child.attrib.get("length")
        return f"{lname.upper()}({length})" if length else lname.upper()
    return lname.upper()


def parse_initial_value(iv_el: ET.Element | None) -> str:
    """Convert a PLCopen initialValue element into a literal string."""
    if iv_el is None or len(iv_el) == 0:
        return ""
    child = iv_el[0]
    lname = local_name(child.tag)
    if lname == "simpleValue":
        return child.attrib.get("value", "")
    if lname == "arrayValue":
        vals = []
        for v in find_children(child, "value"):
            sv = find_first(v, "simpleValue")
            vals.append(sv.attrib.get("value", "") if sv is not None else "?")
        return f"[{', '.join(vals)}]"
    return ""


def parse_var_list(container: ET.Element, scope: str) -> list[VarDecl]:
    """Parse a PLCopen ``<variable>`` list into :class:`VarDecl` records."""
    out: list[VarDecl] = []
    for v in find_children(container, "variable"):
        out.append(
            VarDecl(
                name=v.attrib.get("name", ""),
                data_type=parse_plcopen_type(find_first(v, "type")),
                scope=scope,
                initial=parse_initial_value(find_first(v, "initialValue")),
                comment=xhtml_text(find_first(v, "documentation")).strip(),
            )
        )
    return out
