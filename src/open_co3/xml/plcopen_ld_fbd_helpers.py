"""Shared element/connection helpers for PLCopen TC6 LD/FBD decoding."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from .helpers import add_data_map, find_children, find_first, local_name, xhtml_text

NS_ELEM = "http://www.3s-software.com/plcopenxml/fbdelementtype"
NS_CALL = "http://www.3s-software.com/plcopenxml/fbdcalltype"
NS_STCODE = "http://www.3s-software.com/plcopenxml/stcode"
EDGE = {"rising": "P", "falling": "N"}
STORAGE = {"set": "S", "reset": "R", "none": ""}
GATES = {"AND": "&", "OR": ">=1", "XOR": "=1"}
ELEM_TAGS = {
    "contact", "coil", "inVariable", "outVariable", "inOutVariable", "block", "jump", "return",
}


def text(el: ET.Element, name: str) -> str:
    child = find_first(el, name)
    return "".join(child.itertext()).strip() if child is not None else ""


def flag(el: ET.Element, name: str) -> bool:
    return str(el.attrib.get(name, "")).strip().lower() == "true"


def edge_of(el: ET.Element) -> str:
    return EDGE.get(str(el.attrib.get("edge", "")).strip().lower(), "")


def storage_of(el: ET.Element) -> str:
    return STORAGE.get(str(el.attrib.get("storage", "")).strip().lower(), "")


def connections(el: ET.Element) -> list[tuple[str, str]]:
    cpi = find_first(el, "connectionPointIn")
    if cpi is None:
        return []
    out = []
    for con in find_children(cpi, "connection"):
        ref = con.attrib.get("refLocalId", "")
        if ref:
            out.append((ref, con.attrib.get("formalParameter", "")))
    return out


def comment_text(el: ET.Element) -> str:
    content = find_first(el, "content")
    return xhtml_text(content).strip() if content is not None else ""


def network_title(el: ET.Element) -> str | None:
    if local_name(el.tag) != "vendorElement":
        return None
    for data in add_data_map(el).get(NS_ELEM, []):
        et = find_first(data, "ElementType")
        if et is not None and (et.text or "").strip().lower() == "networktitle":
            alt = find_first(el, "alternativeText")
            return xhtml_text(alt).strip() if alt is not None else ""
    return None


def call_type(block: ET.Element) -> str:
    for data in add_data_map(block).get(NS_CALL, []):
        ct = find_first(data, "CallType")
        if ct is not None and (ct.text or "").strip():
            return (ct.text or "").strip()
    return ""


def st_snippet(block: ET.Element) -> str:
    for data in add_data_map(block).get(NS_STCODE, []):
        for sub in data.iter():
            if local_name(sub.tag) == "xhtml":
                txt = "".join(sub.itertext()).strip()
                if txt:
                    return txt
        raw = "".join(data.itertext()).strip()
        if raw:
            return raw
    return ""


def operand(name: str, *, negated: bool = False, edge: str = "") -> dict[str, Any]:
    return {"kind": "operand", "name": name, "negated": bool(negated), "edge": edge}


def merge(op: str, nodes: list[dict[str, Any]]) -> dict[str, Any] | None:
    vals = [n for n in nodes if isinstance(n, dict)]
    if not vals:
        return None
    flat: list[dict[str, Any]] = []
    for n in vals:
        if n.get("kind") == "gate" and n.get("op") == op and not n.get("negated"):
            flat.extend(n.get("inputs") or [])
        else:
            flat.append(n)
    if len(flat) == 1:
        return flat[0]
    return {"kind": "gate", "op": op, "inputs": flat, "negated": False}


def node_text(node: dict[str, Any] | None) -> str:
    if not isinstance(node, dict):
        return ""
    kind = node.get("kind")
    if kind == "operand":
        name, edge = str(node.get("name") or ""), str(node.get("edge") or "")
        txt = f"{edge}({name})" if edge in ("P", "N") else name
        return f"NOT {txt}" if node.get("negated") else txt
    if kind == "gate":
        op = str(node.get("op") or "&")
        sep = {"&": " AND ", ">=1": " OR ", "=1": " XOR "}.get(op, f" {op} ")
        txt = "(" + sep.join(node_text(x) for x in node.get("inputs") or []) + ")"
        return f"NOT {txt}" if node.get("negated") else txt
    if kind == "box":
        name, inst = str(node.get("name") or "FB"), str(node.get("instance") or "")
        head = f"{inst}:{name}" if inst else name
        args = ", ".join(
            f"{p.get('pin')}:={node_text(p.get('node'))}" for p in node.get("inputs") or [] if isinstance(p, dict)
        )
        return f"{head}({args})" if args else head
    return str(node.get("target") or "")


def pin_value(node: dict[str, Any] | None, negated: bool, edge: str, has_conn: bool) -> str:
    txt = "RAIL" if node is None and has_conn else ("" if node is None else node_text(node))
    if negated and txt:
        txt = txt[4:] if txt.startswith("NOT ") else f"NOT {txt}"
    if edge in ("P", "N") and txt:
        txt = f"{edge}({txt})"
    return txt
