"""Binary 0x28092002 CFC implementation decoding (32d3375e-...).

Emits blocks / in- and out-variables / wires (with deterministic
``wire_id`` seams from :mod:`open_co3.ir.graphs`) and comments.
"""

from __future__ import annotations

from typing import Any

from ..ir.graphs import wire_id
from .guids import (
    CFC_TYPE_BOX_ELEMENT,
    CFC_TYPE_COMMENT,
    CFC_TYPE_CONNECTION,
    CFC_TYPE_FUNCTION_ELEMENT,
    CFC_TYPE_INOUT_PIN,
    CFC_TYPE_INPUT_ELEMENT,
    CFC_TYPE_OUTPUT_ELEMENT,
    CFC_TYPE_OUTPUT_ELEMENT_ALT,
    CFC_TYPE_OUTPUT_ELEMENT_DYN,
    CFC_TYPE_STRUCT_ELEMENT,
    CFC_TYPE_TEXT_ELEMENT,
)


def _pin_negated(pin: Any) -> bool:
    """True when a V3 CFC pin node carries a negation flag or modifier."""
    if not isinstance(pin, dict):
        return False
    neg = pin.get("Negated")
    if isinstance(neg, bool) and neg:
        return True
    if isinstance(neg, str) and neg.strip().lower() == "true":
        return True
    mods = pin.get("Modifiers")
    if isinstance(mods, str) and "negat" in mods.lower():
        return True
    return isinstance(mods, dict) and bool(mods.get("Negated"))


def decode_cfc(impl: dict[str, Any]) -> dict[str, Any]:
    """Decode a CFCImplementationObject into a deterministic graph dict."""
    items = (impl.get("Items") or {}).get("InnerList") or []
    pin_owner: dict[int, tuple[str, str]] = {}  # pin_id -> (element_id, pin_name)
    in_vars: list[dict[str, Any]] = []
    out_vars: list[dict[str, Any]] = []
    blocks: list[dict[str, Any]] = []
    comments: list[str] = []
    raw_conns: list[dict[str, Any]] = []

    def _parse_bounds(bstr: Any) -> tuple[int, int]:
        parts = [x.strip() for x in str(bstr or "0,0").split(",")]
        try:
            return (int(parts[0]), int(parts[1])) if len(parts) >= 2 else (0, 0)
        except ValueError:
            return (0, 0)

    for el in items:
        if not isinstance(el, dict):
            continue
        t = str(el.get("_type") or "")
        lid = str(el.get("Id") or "")
        pos = _parse_bounds(el.get("Bounds"))

        if t == CFC_TYPE_INPUT_ELEMENT:
            expr = str((el.get("Text") or {}).get("Text") or "").strip()
            out_pin = el.get("Output") or {}
            if isinstance(out_pin, dict) and out_pin.get("Id") is not None:
                pin_owner[int(out_pin["Id"])] = (lid, expr or "OUT")
            in_vars.append({"localId": lid, "expression": expr, "pos": pos})

        elif t in (
            CFC_TYPE_OUTPUT_ELEMENT,
            CFC_TYPE_OUTPUT_ELEMENT_ALT,
            CFC_TYPE_OUTPUT_ELEMENT_DYN,
        ):
            expr = str((el.get("Text") or {}).get("Text") or "").strip()
            in_pin = el.get("Input") or {}
            if isinstance(in_pin, dict) and in_pin.get("Id") is not None:
                pin_owner[int(in_pin["Id"])] = (lid, "IN")
            out_rec: dict[str, Any] = {"localId": lid, "expression": expr, "pos": pos}
            if _pin_negated(in_pin):
                out_rec["negated"] = True
            out_vars.append(out_rec)

        elif t == CFC_TYPE_BOX_ELEMENT:
            in_pins = (el.get("Inputs") or {}).get("InnerList") or []
            out_pins = (el.get("Outputs") or {}).get("InnerList") or []
            texts = [
                str(tx.get("Text") or "").strip()
                for tx in ((el.get("Texts") or {}).get("InnerList") or [])
                if isinstance(tx, dict)
            ]
            n_in, n_out = len(in_pins), len(out_pins)
            in_names = texts[:n_in]
            out_names = texts[n_in : n_in + n_out]
            rem = texts[n_in + n_out :]
            type_name = rem[0] if len(rem) >= 1 else ""
            inst_name = rem[1] if len(rem) >= 2 else ""

            neg_in: list[int] = []
            inout_in: list[int] = []
            neg_out: list[int] = []
            for i, pin in enumerate(in_pins):
                if isinstance(pin, dict) and pin.get("Id") is not None:
                    pname = in_names[i] if i < len(in_names) and in_names[i] else f"IN{i + 1}"
                    pin_owner[int(pin["Id"])] = (lid, pname)
                if isinstance(pin, dict) and str(pin.get("_type") or "") == CFC_TYPE_INOUT_PIN:
                    inout_in.append(i)
                if _pin_negated(pin):
                    neg_in.append(i)
            for i, pin in enumerate(out_pins):
                if isinstance(pin, dict) and pin.get("Id") is not None:
                    pname = out_names[i] if i < len(out_names) and out_names[i] else f"OUT{i + 1}"
                    pin_owner[int(pin["Id"])] = (lid, pname)
                if _pin_negated(pin):
                    neg_out.append(i)

            blk: dict[str, Any] = {
                "localId": lid,
                "typeName": type_name,
                "instanceName": inst_name,
                "callType": str(el.get("KindOfCall") or ""),
                "enEno": bool(el.get("EnEno")),
                "pos": pos,
                "inputs": in_names,
                "outputs": out_names,
            }
            if neg_in:
                blk["negated_inputs"] = neg_in
            if inout_in:
                blk["inout_inputs"] = inout_in
            if neg_out:
                blk["negated_outputs"] = neg_out
            blocks.append(blk)

        elif t == CFC_TYPE_FUNCTION_ELEMENT:
            in_pins = (el.get("Inputs") or {}).get("InnerList") or []
            out_pin = el.get("Output") or {}
            texts = [
                str(tx.get("Text") or "").strip()
                for tx in ((el.get("Texts") or {}).get("InnerList") or [])
                if isinstance(tx, dict)
            ]
            in_names = texts[: len(in_pins)]
            rem = texts[len(in_pins) :]
            type_name = rem[0] if rem else ""
            inst_name = rem[1] if len(rem) >= 2 else ""
            neg_in, inout_in = [], []
            for i, pin in enumerate(in_pins):
                if isinstance(pin, dict) and pin.get("Id") is not None:
                    pname = in_names[i] if i < len(in_names) and in_names[i] else f"IN{i + 1}"
                    pin_owner[int(pin["Id"])] = (lid, pname)
                if isinstance(pin, dict) and str(pin.get("_type") or "") == CFC_TYPE_INOUT_PIN:
                    inout_in.append(i)
                if _pin_negated(pin):
                    neg_in.append(i)
            out_name = "OUT"
            if isinstance(out_pin, dict) and out_pin.get("Id") is not None:
                pin_owner[int(out_pin["Id"])] = (lid, out_name)
            blk = {
                "localId": lid,
                "typeName": type_name,
                "instanceName": inst_name,
                "callType": str(el.get("KindOfCall") or ""),
                "enEno": bool(el.get("EnEno")),
                "pos": pos,
                "inputs": in_names,
                "outputs": [out_name],
            }
            if neg_in:
                blk["negated_inputs"] = neg_in
            if inout_in:
                blk["inout_inputs"] = inout_in
            if _pin_negated(out_pin):
                blk["negated_outputs"] = [0]
            blocks.append(blk)

        elif t == CFC_TYPE_STRUCT_ELEMENT:
            in_pin = el.get("Input") or {}
            out_pins = (el.get("Outputs") or {}).get("InnerList") or []
            texts = [
                str(tx.get("Text") or "").strip()
                for tx in ((el.get("Texts") or {}).get("InnerList") or [])
                if isinstance(tx, dict)
            ]
            type_name = texts[0] if texts else ""
            out_names = texts[1:]
            if isinstance(in_pin, dict) and in_pin.get("Id") is not None:
                pin_owner[int(in_pin["Id"])] = (lid, "IN")
            resolved_out: list[str] = []
            neg_out = []
            for i, pin in enumerate(out_pins):
                pname = out_names[i] if i < len(out_names) and out_names[i] else f"OUT{i + 1}"
                resolved_out.append(pname)
                if isinstance(pin, dict) and pin.get("Id") is not None:
                    pin_owner[int(pin["Id"])] = (lid, pname)
                if _pin_negated(pin):
                    neg_out.append(i)
            blk = {
                "localId": lid,
                "typeName": type_name,
                "instanceName": "",
                "callType": str(el.get("KindOfCall") or ""),
                "enEno": bool(el.get("EnEno")),
                "pos": pos,
                "inputs": ["IN"],
                "outputs": resolved_out,
            }
            if _pin_negated(in_pin):
                blk["negated_inputs"] = [0]
            if neg_out:
                blk["negated_outputs"] = neg_out
            blocks.append(blk)

        elif t == CFC_TYPE_CONNECTION:
            raw_conns.append(el)

        elif t in (CFC_TYPE_COMMENT, CFC_TYPE_TEXT_ELEMENT):
            txt = str((el.get("Text") or {}).get("Text") or "").strip()
            if txt:
                comments.append(txt)

    wires: list[dict[str, str]] = []
    for c in raw_conns:
        sp = c.get("SourcePinId")
        dp = c.get("DestPinId")
        src_id, src_pin = pin_owner.get(int(sp), (str(sp), "")) if sp is not None else ("", "")
        dst_id, dst_pin = pin_owner.get(int(dp), (str(dp), "")) if dp is not None else ("", "")
        wires.append(
            {
                "from_id": src_id,
                "from_pin": src_pin,
                "to_id": dst_id,
                "to_pin": dst_pin,
                "wire_id": wire_id("cfc", src_id, dst_id),
            }
        )

    return {
        "blocks": blocks,
        "inVariables": in_vars,
        "outVariables": out_vars,
        "wires": wires,
        "connectors_collapsed": 0,
        "comments": comments,
    }
