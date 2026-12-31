"""CODESYS LD2 ``LadderDataModel`` JSON decoding."""

from __future__ import annotations

import json
from typing import Any


def _records(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return next((value[k] for k in ("Elements", "InnerList", "Items") if isinstance(value.get(k), list)), [])
    return []


def _walk(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _find(value: Any, *keys: str) -> str:
    for wanted in keys:
        for node in _walk(value):
            for key, item in node.items():
                if key.lower() == wanted.lower() and isinstance(item, (str, int, float)) and str(item).strip():
                    return str(item).strip()
    return ""


def _kind(element: dict[str, Any], category: str) -> str:
    marker = " ".join(
        str(element.get(key) or "")
        for key in (
            "$type", "ElementType", "ContactType", "CoilType", "ContactKind", "CoilKind", "Kind", "Modifier", "Type"
        )
    ).lower()
    if category == "contact":
        return "NC" if "closed" in marker or "contactnc" in marker or marker.endswith(" nc") else (
            "N" if "falling" in marker or "negativeedge" in marker or "f_trig" in marker else
            "P" if "rising" in marker or "positiveedge" in marker or "r_trig" in marker else "NO"
        )
    return (
        "R" if "reset" in marker or "coilr" in marker else
        "S" if "set" in marker or "coils" in marker else
        "NOT" if "neg" in marker or "not" in marker else
        "N" if "falling" in marker else "P" if "rising" in marker else "OUT"
    )


def _empty_summary() -> dict[str, Any]:
    return {
        "mode": "LD", "networks": 0, "boxes": 0, "contacts": 0, "nc_contacts": 0,
        "coils": 0, "branches": 0, "fb_calls": 0, "executes": 0, "titles": [], "network_details": [],
    }


def summarize(impl: dict[str, Any]) -> dict[str, Any]:
    """Decode ``Implementation.ModelJson`` into the standard NWL summary shape."""
    model: Any = impl.get("ModelJson")
    if isinstance(model, str):
        try:
            model = json.loads(model)
        except json.JSONDecodeError:
            return _empty_summary()
    if not isinstance(model, dict) or (
        model.get("$type") and not str(model["$type"]).startswith("LadderDataModel")
    ):
        return _empty_summary()

    networks: list[dict[str, Any]] = []
    for index, network in enumerate(_records(model.get("Networks")), 1):
        if not isinstance(network, dict):
            continue
        sequence = network.get("Sequence")
        elements = _records(sequence.get("Elements")) if isinstance(sequence, dict) else []
        detail: dict[str, Any] = {
            "index": index, "id": network.get("Id"), "title": _find(network, "Title", "Name", "Label"),
            "comment": "", "label": "", "contacts": [], "coils": [], "boxes": [],
            "parallel_branches": [], "comments": [], "fb_calls": [], "operations": [], "rungs": [],
            "box_count": 0,
        }
        for element in _walk(elements):
            marker = " ".join(str(element.get(k) or "") for k in ("$type", "ElementType", "Kind", "Type")).lower()
            name = _find(element, "Operand", "VariableName", "Variable", "Identifier", "Address", "Name")
            if "contact" in marker:
                detail["contacts"].append({"operand": name, "type": "BOOL", "kind": _kind(element, "contact"),
                                           "id": element.get("Id")})
            elif "coil" in marker:
                detail["coils"].append({"operand": name, "type": "BOOL", "kind": _kind(element, "coil"),
                                        "id": element.get("Id")})
            elif "branch" in marker or "parallel" in marker:
                detail["parallel_branches"].append({
                    "mode": _find(element, "Mode", "Kind") or "Parallel", "input": "", "branches": [],
                    "id": element.get("Id"),
                })
            elif "box" in marker or "functionblock" in marker or "function_block" in marker:
                is_fb = "functionblock" in marker or "function_block" in marker
                box = {
                    "box_type": _find(element, "BoxType", "FunctionName", "TypeName", "Name") or marker,
                    "call_type": _find(element, "CallType"), "instance": _find(element, "InstanceName", "Instance"),
                    "en": bool(element.get("EN")), "eno": bool(element.get("ENO")),
                    "inputs": {}, "outputs": {}, "id": element.get("Id"),
                }
                detail["boxes"].append(box)
                detail["fb_calls" if is_fb else "operations"].append(box)
            elif "comment" in marker:
                comment = _find(element, "Text", "Comment", "Content", "Value")
                if comment:
                    detail["comments"].append(comment)
        detail["comment"] = "\n".join(detail["comments"])
        detail["box_count"] = len(detail["boxes"])
        networks.append(detail)

    result = _empty_summary()
    result.update(
        networks=len(networks),
        boxes=sum(net["box_count"] for net in networks),
        contacts=sum(len(net["contacts"]) for net in networks),
        nc_contacts=sum(sum(contact["kind"] == "NC" for contact in net["contacts"]) for net in networks),
        coils=sum(len(net["coils"]) for net in networks),
        branches=sum(len(net["parallel_branches"]) for net in networks),
        fb_calls=sum(len(net["fb_calls"]) for net in networks),
        titles=[net["title"] for net in networks if net["title"]],
        network_details=networks,
    )
    return result
