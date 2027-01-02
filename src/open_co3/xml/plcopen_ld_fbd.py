"""PLCopen TC6 ``<LD>`` / ``<FBD>`` body decoder into ``nwl`` + ``fbd_tree`` IR.

Handles both ``tc6_0200`` and ``tc6_0201`` documents through the
namespace-tolerant helpers in :mod:`open_co3.xml.helpers`.  CODESYS exports
carry network titles in ``vendorElement`` ``fbdelementtype = networktitle``;
plain TC6 documents fall back to connected-component partitioning.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from . import plcopen_ld_fbd_helpers as hp
from .helpers import find_children, find_first, local_name


def _split_networks(body: ET.Element) -> list[dict[str, Any]]:
    children = list(body)
    has_titles = any(local_name(c.tag) == "vendorElement" and hp.network_title(c) is not None for c in children)
    if has_titles:
        nets: list[dict[str, Any]] = []
        cur: dict[str, Any] | None = None
        pending = ""
        pending_label = ""
        for c in children:
            tag = local_name(c.tag)
            if tag == "comment":
                txt = hp.comment_text(c)
                if txt:
                    pending = txt
                continue
            if tag == "label":
                lbl = c.attrib.get("label", "").strip()
                if lbl:
                    pending_label = lbl
                continue
            if tag == "vendorElement":
                title = hp.network_title(c)
                if title is not None:
                    if cur is not None and cur["elements"]:
                        nets.append(cur)
                    cur = {"title": title, "comment": pending, "label": pending_label, "elements": []}
                    pending = ""
                    pending_label = ""
                continue
            if tag not in hp.ELEM_TAGS:
                continue
            if cur is None:
                cur = {"title": "", "comment": pending, "label": pending_label, "elements": []}
                pending = ""
                pending_label = ""
            cur["elements"].append(c)
        if cur is not None and cur["elements"]:
            nets.append(cur)
        return nets

    items = [c for c in children if local_name(c.tag) in hp.ELEM_TAGS]
    ids = {c.attrib["localId"]: i for i, c in enumerate(items) if c.attrib.get("localId")}
    parent = list(range(len(items)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, c in enumerate(items):
        for con in c.iter():
            if local_name(con.tag) != "connection":
                continue
            j = ids.get(con.attrib.get("refLocalId", ""))
            if j is not None and j != i:
                ra, rb = find(i), find(j)
                if ra != rb:
                    parent[max(ra, rb)] = min(ra, rb)
    groups: dict[int, list[ET.Element]] = {}
    for i, c in enumerate(items):
        groups.setdefault(find(i), []).append(c)
    return [{"title": "", "comment": "", "label": "", "elements": els} for _, els in sorted(groups.items())]


def _parse_network(
    elements: list[ET.Element], index: int, title: str, comment: str, label: str = ""
) -> dict[str, Any]:
    by_id = {c.attrib.get("localId", ""): c for c in elements if c.attrib.get("localId")}
    block_ids = {lid for lid, c in by_id.items() if local_name(c.tag) == "block"}
    consumers: dict[str, set[str]] = {}
    non_en_block_consumers: dict[str, set[str]] = {}
    other_consumers: dict[str, set[str]] = {}
    terminal_targets: dict[tuple[str, str], list[str]] = {}
    for lid, c in by_id.items():
        tag = local_name(c.tag)
        if tag == "block":
            is_gate = c.attrib.get("typeName", "").upper() in hp.GATES and not c.attrib.get("instanceName", "")
            for cont_name in ("inputVariables", "inOutVariables"):
                cont = find_first(c, cont_name)
                if cont is None:
                    continue
                for v in find_children(cont, "variable"):
                    pin_upper = v.attrib.get("formalParameter", "").strip().upper()
                    for ref, _ in hp.connections(v):
                        consumers.setdefault(ref, set()).add(lid)
                        if pin_upper == "EN" or is_gate:
                            other_consumers.setdefault(ref, set()).add(lid)
                        else:
                            non_en_block_consumers.setdefault(ref, set()).add(lid)
        else:
            for ref, rpin in hp.connections(c):
                consumers.setdefault(ref, set()).add(lid)
                other_consumers.setdefault(ref, set()).add(lid)
                if tag in ("coil", "outVariable") and ref in block_ids:
                    target = hp.text(c, "variable") if tag == "coil" else hp.text(c, "expression")
                    vals = terminal_targets.setdefault((ref, rpin), [])
                    if target and target not in vals:
                        vals.append(target)

    memo: dict[str, dict[str, Any] | None] = {}
    stack: set[str] = set()
    block_flat: dict[str, dict[str, Any]] = {}

    def with_memo(lid: str, fn: Any) -> dict[str, Any] | None:
        if lid and lid in memo:
            return memo[lid]
        if lid and lid in stack:
            return None
        if lid:
            stack.add(lid)
        try:
            node = fn()
        finally:
            if lid:
                stack.remove(lid)
        if lid:
            memo[lid] = node
        return node

    def eval_source(ref: str, ref_pin: str = "") -> dict[str, Any] | None:
        el = by_id.get(ref)
        if el is None:
            return None
        tag = local_name(el.tag)
        if tag == "contact":
            return eval_contact(el)
        if tag == "block":
            return eval_block(el)
        if tag in ("inVariable", "inOutVariable", "outVariable"):
            name = hp.text(el, "expression")
            return hp.operand(name) if name else None
        if tag == "coil":
            name = hp.text(el, "variable")
            return hp.operand(name) if name else None
        if tag in ("jump", "return"):
            return hp.operand(el.attrib.get("label") or el.attrib.get("targetName") or tag.upper())
        return None

    def eval_contact(contact: ET.Element) -> dict[str, Any] | None:
        lid = contact.attrib.get("localId", "")

        def build() -> dict[str, Any] | None:
            op = hp.operand(
                hp.text(contact, "variable"), negated=hp.flag(contact, "negated"), edge=hp.edge_of(contact)
            )
            ups = [n for ref, _ in hp.connections(contact) if (n := eval_source(ref)) is not None]
            merged = hp.merge(">=1", ups)
            return hp.merge("&", [merged, op]) if merged is not None else op

        return with_memo(lid, build)

    def eval_block(block: ET.Element) -> dict[str, Any] | None:
        lid = block.attrib.get("localId", "")

        def build() -> dict[str, Any] | None:
            type_name = block.attrib.get("typeName", "")
            inst = block.attrib.get("instanceName", "")
            call_type, snippet = hp.call_type(block), hp.st_snippet(block)
            inputs: list[dict[str, Any]] = []
            flat_inputs: dict[str, str] = {}
            for cont_name in ("inputVariables", "inOutVariables"):
                cont = find_first(block, cont_name)
                if cont is None:
                    continue
                for v in find_children(cont, "variable"):
                    pin = v.attrib.get("formalParameter", "")
                    conns = hp.connections(v)
                    branches = [n for ref, rpin in conns if (n := eval_source(ref, rpin)) is not None]
                    node = hp.merge(">=1", branches) if len(branches) > 1 else (branches[0] if branches else None)
                    neg, edge = hp.flag(v, "negated"), hp.edge_of(v)
                    inputs.append({"pin": pin, "node": node, "negated": neg, "edge": edge})
                    flat_inputs[pin] = hp.pin_value(node, neg, edge, bool(conns))
            out_cont = find_first(block, "outputVariables")
            out_vars = find_children(out_cont, "variable") if out_cont is not None else []
            pin_names = [v.attrib.get("formalParameter", "") or f"OUT{i + 1}" for i, v in enumerate(out_vars)]
            outputs: list[dict[str, Any]] = []
            flat_outputs: dict[str, str] = {}
            for idx, v in enumerate(out_vars):
                pin = pin_names[idx]
                targets: list[str] = []
                cpo = find_first(v, "connectionPointOut")
                expr = hp.text(cpo, "expression") if cpo is not None else ""
                if expr:
                    targets.append(expr)
                for (bl, p), vals in terminal_targets.items():
                    if bl == lid and (p == pin or (not p and pin_names and pin == pin_names[0])):
                        targets.extend(t for t in vals if t not in targets)
                target = ", ".join(targets) if len(targets) > 1 else (targets[0] if targets else "")
                if target:
                    outputs.append({"pin": pin, "target": target, "negated": hp.flag(v, "negated")})
                    flat_outputs[pin] = target
            en = any(p.get("pin", "").upper() == "EN" for p in inputs)
            eno = any(pin.upper() == "ENO" for pin in pin_names)
            box_node: dict[str, Any] = {
                "kind": "box", "name": type_name, "instance": inst, "call_type": call_type,
                "en": en, "eno": eno, "inputs": inputs, "outputs": outputs,
                "eno_targets": [], "st_snippet": snippet,
            }
            output_pins = [p for p in pin_names if p.upper() != "ENO"]
            flat: dict[str, Any] = {
                "box_type": type_name, "instance": inst, "call_type": call_type,
                "inputs": flat_inputs, "outputs": flat_outputs,
            }
            if output_pins:
                flat["output_pins"] = output_pins
            if snippet:
                flat["st_snippet"] = snippet
            block_flat[lid] = flat
            if type_name.upper() in hp.GATES and not inst:
                g_inputs: list[dict[str, Any]] = []
                for p in inputs:
                    node = p.get("node")
                    if not isinstance(node, dict):
                        continue
                    neg, edge = bool(p.get("negated")), str(p.get("edge") or "")
                    if node.get("kind") == "operand":
                        if neg:
                            node = {**node, "negated": not bool(node.get("negated"))}
                        if edge and not node.get("edge"):
                            node = {**node, "edge": edge}
                    elif neg or edge:
                        node = {
                            **node, "negated": neg or bool(node.get("negated")),
                            "edge": edge or str(node.get("edge") or ""),
                        }
                    g_inputs.append(node)
                if len(g_inputs) > 1:
                    return {"kind": "gate", "op": hp.GATES[type_name.upper()], "inputs": g_inputs,
                            "negated": False}
                if len(g_inputs) == 1:
                    return g_inputs[0]
            return box_node

        return with_memo(lid, build)

    def assign_input(el: ET.Element) -> dict[str, Any] | None:
        branches = [n for ref, rpin in hp.connections(el) if (n := eval_source(ref, rpin)) is not None]
        return hp.merge(">=1", branches) if len(branches) > 1 else (branches[0] if branches else None)

    contacts: list[dict[str, Any]] = []
    coils: list[dict[str, Any]] = []
    roots: list[dict[str, Any]] = []
    for c in elements:
        tag = local_name(c.tag)
        lid = c.attrib.get("localId", "")
        if tag == "contact":
            has_upstream_elem = any(ref in by_id for ref, _ in hp.connections(c))
            pin_only = (
                bool(non_en_block_consumers.get(lid))
                and not other_consumers.get(lid)
                and not has_upstream_elem
            )
            if not pin_only:
                contacts.append({"operand": hp.text(c, "variable"), "negated": hp.flag(c, "negated"),
                                 "edge": hp.edge_of(c)})
        elif tag == "coil":
            storage, edge = hp.storage_of(c), hp.edge_of(c)
            coils.append({"operand": hp.text(c, "variable"), "negated": hp.flag(c, "negated"),
                          "op": storage if storage in ("S", "R") else edge})
        if tag == "coil":
            roots.append({
                "kind": "assign", "target": hp.text(c, "variable"), "op": hp.storage_of(c),
                "negated": hp.flag(c, "negated"), "edge": hp.edge_of(c), "input": assign_input(c),
            })
        elif tag == "outVariable":
            roots.append({
                "kind": "assign", "target": hp.text(c, "expression"), "op": hp.storage_of(c),
                "negated": hp.flag(c, "negated"), "edge": hp.edge_of(c), "input": assign_input(c),
            })
        elif tag == "block" and not consumers.get(lid):
            node = eval_block(c)
            if node is not None:
                roots.append(node)
        elif tag in ("jump", "return") and not consumers.get(lid):
            node = eval_source(lid)
            if node is not None:
                roots.append(node)
    if not roots:
        for c in elements:
            tag = local_name(c.tag)
            if tag == "contact":
                node = eval_contact(c)
            elif tag in ("inVariable", "inOutVariable"):
                node = eval_source(c.attrib.get("localId", ""))
            else:
                continue
            if node is not None:
                roots.append(node)
                break
    fb_calls: list[dict[str, Any]] = []
    operations: list[dict[str, Any]] = []
    for c in elements:
        if local_name(c.tag) != "block":
            continue
        lid = c.attrib.get("localId", "")
        eval_block(c)
        rec = block_flat.get(lid)
        if rec is None:
            continue
        ctype = str(rec.get("call_type") or "").strip().lower()
        if ctype == "functionblock" or (not ctype and rec.get("instance")):
            fb_calls.append(rec)
        else:
            operations.append(rec)
    return {
        "index": index, "title": title or "", "comment": comment or "",
        "is_commented": False, "out_commented": False, "contacts": contacts, "coils": coils,
        "fb_calls": fb_calls, "operations": operations, "parallel_branches": [], "rungs": [],
        "label": label or "", "box_count": len(fb_calls) + len(operations), "fbd_tree": roots,
    }


def parse_plcopen_ld_fbd(body_elem: ET.Element, lang: str) -> dict[str, Any]:
    """Decode a PLCopen ``<LD>`` or ``<FBD>`` body into the NWL IR dict."""
    details = [
        _parse_network(net["elements"], i, net["title"], net["comment"], net.get("label", ""))
        for i, net in enumerate(_split_networks(body_elem), 1)
    ]
    titles = [d["title"] for d in details if d["title"]]
    return {
        "mode": lang.upper(), "networks": titles, "network_count": len(details),
        "titles": titles, "boxes": sum(d["box_count"] for d in details),
        "contacts": sum(len(d["contacts"]) for d in details),
        "nc_contacts": sum(1 for d in details for c in d["contacts"] if c["negated"]),
        "coils": sum(len(d["coils"]) for d in details),
        "branches": 0,
        "fb_calls": sum(len(d["fb_calls"]) for d in details),
        "executes": sum(
            1 for d in details for o in d["operations"] if str(o.get("box_type") or "").upper() == "EXECUTE"
        ),
        "network_details": details,
    }
