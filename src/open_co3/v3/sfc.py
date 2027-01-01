"""Binary 0x28092002 SFC implementation decoding (74f81948-...)."""

from __future__ import annotations

from typing import Any

from .guids import (
    SFC_ATTR_ACTION_PREFIX,
    SFC_ATTR_ENTRY_ACTION_PREFIX,
    SFC_ATTR_EXIT_ACTION_PREFIX,
    SFC_ATTR_INITIAL_PREFIX,
    SFC_ATTR_NAME_PREFIX,
    SFC_ATTR_PARALLEL_PREFIX,
    SFC_ATTR_QUALIFIER_PREFIX,
    SFC_TYPE_BRANCH,
    SFC_TYPE_JUMP,
    SFC_TYPE_STEP,
    SFC_TYPE_STEP_ACTION,
    SFC_TYPE_TRANSITION,
)

_STEP_ACTION_ATTRS = (
    (SFC_ATTR_ACTION_PREFIX, "N"),
    (SFC_ATTR_ENTRY_ACTION_PREFIX, "E"),
    (SFC_ATTR_EXIT_ACTION_PREFIX, "X"),
)


def decode_sfc(impl: dict[str, Any]) -> dict[str, Any]:
    """Decode an SFCImplementationObject into steps/transitions/jumps and branch tree."""
    steps: list[dict[str, Any]] = []
    transitions: list[dict[str, Any]] = []
    jumps: list[dict[str, Any]] = []
    branches = 0

    def _attr_val(node: dict[str, Any], prefix: str) -> str:
        for a in node.get("Attributes") or []:
            if isinstance(a, dict) and str(a.get("AttributeId") or "").startswith(prefix):
                v = a.get("Value")
                if isinstance(v, dict):
                    return str(v.get("Value") or "").strip()
        return ""

    def walk_seq(node: Any) -> list[dict[str, Any]]:
        nonlocal branches
        if not isinstance(node, dict):
            return []
        t = str(node.get("_type") or "")
        lid = str(node.get("Id") or "")

        if t == SFC_TYPE_STEP:
            actions: list[dict[str, str]] = []
            for attr_prefix, qualifier in _STEP_ACTION_ATTRS:
                target = _attr_val(node, attr_prefix)
                if target:
                    actions.append({"qualifier": qualifier, "duration": "", "target": target})
            for ch in (node.get("ElementList") or {}).get("InnerList") or []:
                if isinstance(ch, dict) and ch.get("_type") == SFC_TYPE_STEP_ACTION:
                    target = _attr_val(ch, SFC_ATTR_NAME_PREFIX)
                    qual_raw = _attr_val(ch, SFC_ATTR_QUALIFIER_PREFIX)
                    parts = qual_raw.split(None, 1)
                    qual = parts[0] if parts else ""
                    dur = parts[1] if len(parts) > 1 else ""
                    actions.append({"qualifier": qual, "duration": dur, "target": target})
            rec = {
                "localId": lid,
                "name": _attr_val(node, SFC_ATTR_NAME_PREFIX),
                "initial": _attr_val(node, SFC_ATTR_INITIAL_PREFIX).upper() == "TRUE",
                "actions": actions,
            }
            steps.append(rec)
            return [{"kind": "step", "step_index": len(steps) - 1, **rec}]

        if t == SFC_TYPE_TRANSITION:
            rec = {
                "localId": lid,
                "name": str(node.get("VariableName") or ""),
                "condition": _attr_val(node, SFC_ATTR_NAME_PREFIX),
            }
            transitions.append(rec)
            return [{"kind": "transition", "trans_index": len(transitions) - 1, **rec}]

        if t == SFC_TYPE_JUMP:
            rec = {"localId": lid, "target": _attr_val(node, SFC_ATTR_NAME_PREFIX)}
            jumps.append(rec)
            return [{"kind": "jump", "jump_index": len(jumps) - 1, **rec}]

        if t == SFC_TYPE_BRANCH:
            branches += 1
            is_parallel = _attr_val(node, SFC_ATTR_PARALLEL_PREFIX).upper() == "TRUE"
            el = node.get("ElementList")
            raw_arms = (el.get("InnerList") or []) if isinstance(el, dict) else []
            arms = [seq for ch in raw_arms if (seq := walk_seq(ch))]
            return [{"kind": "branch", "parallel": is_parallel, "arms": arms}] if arms else []

        el = node.get("ElementList")
        out: list[dict[str, Any]] = []
        if isinstance(el, dict):
            for ch in el.get("InnerList") or []:
                out.extend(walk_seq(ch))
        return out

    tree = walk_seq(impl.get("Root"))
    return {
        "steps": steps,
        "transitions": transitions,
        "jumps": jumps,
        "divergences": branches,
        "convergences": branches,
        "tree": tree,
    }
