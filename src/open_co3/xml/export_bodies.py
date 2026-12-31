"""Native ``.export`` graphical body decoding (NWL / CFC / SFC implementations).

Converts the ``IArchivable`` XML of a ``.export`` ``<Implementation>``
element into the exact plain-dict node shape that the binary 0x28092002
deserializer produces for the same object, then reuses the *same*
deterministic graph decoders as ``.project`` parsing — so a graphical POU
decoded from a ``.export`` yields node-for-node identical NWL / CFC / SFC
graphs (identical ``node_id`` / ``wire_id`` / ``tag`` seams via
:mod:`open_co3.ir.graphs`).
"""

from __future__ import annotations

import base64
import xml.etree.ElementTree as ET
from typing import Any

from ..v3 import cfc as cfc_dec
from ..v3 import ld2 as ld2_dec
from ..v3 import nwl as nwl_dec
from ..v3 import sfc as sfc_dec
from .helpers import local_name

_INT_TYPES = frozenset({"byte", "int", "long", "sbyte", "short", "uint16", "uint32", "uint64"})
_CONTAINER_TAGS = frozenset({"List", "List2", "Array"})


def _scalar(el: ET.Element) -> Any:
    """Convert a leaf ``<Single>`` to its wire-format scalar value."""
    etype = (el.get("Type") or "").strip().lower()
    text = el.text or ""
    if etype == "bool":
        return text.strip().lower() == "true"
    if etype in _INT_TYPES:
        try:
            return int(text.strip())
        except ValueError:
            return text
    if etype == "system.guid":
        return text.strip().strip("{}").lower()
    return text


def element_to_node(el: ET.Element) -> Any:
    """Recursively convert one export-XML element into the wire-dict shape.

    ``<Single Type="{guid}" Method="IArchivable">`` becomes a dict with a
    ``_type`` key, ``<Null>`` becomes ``None``, ``<List>`` / ``<List2>`` /
    ``<Array>`` become lists and ``<Dictionary>`` becomes a plain dict —
    mirroring :func:`open_co3.v3.wire.deserialize` output.
    """
    kind = local_name(el.tag)
    if kind == "Null":
        return None
    if kind in _CONTAINER_TAGS:
        children = list(el)
        if not children and el.text and (el.get("Type") or "").strip().lower() == "byte":
            try:
                return f"<bytes:{len(base64.b64decode(el.text))}>"
            except Exception:
                return el.text
        return [element_to_node(child) for child in children]
    if kind == "Dictionary":
        out: dict[str, Any] = {}
        for entry in el:
            if local_name(entry.tag) != "Entry":
                continue
            key_el = entry.find("Key")
            val_el = entry.find("Value")
            if key_el is None or val_el is None:
                continue
            kchild = next(iter(key_el), None)
            vchild = next(iter(val_el), None)
            if kchild is None or vchild is None:
                continue
            out[str(element_to_node(kchild))] = element_to_node(vchild)
        return out
    if kind == "Single":
        children = list(el)
        if not children:
            etype = (el.get("Type") or "").strip()
            if etype.lower() == "byte" and el.text:
                try:
                    return f"<bytes:{len(base64.b64decode(el.text))}>"
                except Exception:
                    return el.text
            return _scalar(el)
        obj: dict[str, Any] = {}
        tguid = (el.get("Type") or "").strip()
        if tguid.startswith("{") and tguid.endswith("}"):
            obj["_type"] = tguid.strip("{}").lower()
        for idx, child in enumerate(children):
            name = child.get("Name")
            if name:
                obj[name] = element_to_node(child)
            elif local_name(child.tag) in _CONTAINER_TAGS:
                obj[f"item{idx}"] = element_to_node(child)
        return obj
    return None


def decode_graph_body(impl_el: ET.Element | None, lang: str) -> dict[str, Any] | None:
    """Decode a graphical (NWL / LD2 / CFC / SFC) export implementation element.

    Returns the same deterministic summary dict the binary decoder emits
    (``nwl.summarize`` / ``ld2.summarize`` / ``cfc.decode_cfc`` /
    ``sfc.decode_sfc``), or ``None`` when the element cannot be converted.
    """
    if lang == "CFC_PAGE":
        lang = "CFC"
    if impl_el is None or lang not in ("NWL", "CFC", "SFC", "LD"):
        return None
    node = element_to_node(impl_el)
    if not isinstance(node, dict):
        return None
    if lang == "LD":
        return ld2_dec.summarize(node)
    if lang == "NWL":
        return nwl_dec.summarize(node)
    if lang == "CFC":
        return cfc_dec.decode_cfc(node)
    return sfc_dec.decode_sfc(node)
