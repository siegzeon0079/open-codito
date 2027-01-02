"""Link child Action and Transition POU bodies onto parent SFC dicts.

Runs as a Layer-0 IR post-pass across all input formats (``.project``,
``.export``, PLCopen ``.xml``, FBS) so downstream renderers, ``sfc_to_st()``,
CLI deep-dive, and the CD4 simulator see resolved action and transition bodies
directly inside ``pou.sfc["action_bodies"]`` and ``pou.sfc["transition_bodies"]``.
"""

from __future__ import annotations

from typing import Any

from .models import PouInfo


def _body_record(child: PouInfo) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "pou": child.name,
        "language": child.language,
    }
    if child.st_code.strip():
        rec["st_code"] = child.st_code.strip()
    if child.nwl:
        rec["has_nwl"] = True
    if child.cfc:
        rec["has_cfc"] = True
    return rec


def _short_name(qualified: str) -> str:
    return qualified.rsplit(".", 1)[-1].strip()


def link_sfc_bodies(pous: list[PouInfo]) -> None:
    """Attach child Action/Transition bodies to matching parent SFC POUs in place."""
    actions_by_parent: dict[str, dict[str, PouInfo]] = {}
    trans_by_parent: dict[str, dict[str, PouInfo]] = {}
    for child in pous:
        parent = child.parent_pou.strip()
        if not parent:
            continue
        short = _short_name(child.name)
        if not short:
            continue
        if child.pou_type == "action" or child.member_kind == "Action":
            actions_by_parent.setdefault(parent, {})[short] = child
        elif child.pou_type == "transition" or child.member_kind == "Transition":
            trans_by_parent.setdefault(parent, {})[short] = child

    for pou in pous:
        if not isinstance(pou.sfc, dict):
            continue
        own_acts = actions_by_parent.get(pou.name) or {}
        own_trns = trans_by_parent.get(pou.name) or {}
        sib_acts = (actions_by_parent.get(pou.parent_pou) or {}) if pou.parent_pou else {}
        sib_trns = (trans_by_parent.get(pou.parent_pou) or {}) if pou.parent_pou else {}
        act_map = {**{k: v for k, v in sib_acts.items() if v is not pou}, **own_acts}
        trn_map = {**{k: v for k, v in sib_trns.items() if v is not pou}, **own_trns}
        act_ci = {k.lower(): v for k, v in act_map.items()}
        trn_ci = {k.lower(): v for k, v in trn_map.items()}

        action_bodies: dict[str, dict[str, Any]] = {}
        for step in pou.sfc.get("steps") or []:
            if not isinstance(step, dict):
                continue
            for act in step.get("actions") or []:
                if not isinstance(act, dict):
                    continue
                target = str(act.get("target") or "").strip()
                if not target:
                    continue
                child = act_map.get(target) or act_ci.get(target.lower())
                if child is not None:
                    action_bodies[target] = _body_record(child)
        for short, child in own_acts.items():
            if short not in action_bodies and not any(k.lower() == short.lower() for k in action_bodies):
                action_bodies[short] = _body_record(child)

        transition_bodies: dict[str, dict[str, Any]] = {}
        for tr in pou.sfc.get("transitions") or []:
            if not isinstance(tr, dict):
                continue
            for key in (str(tr.get("condition") or "").strip(), str(tr.get("name") or "").strip()):
                if not key:
                    continue
                child = trn_map.get(key) or trn_ci.get(key.lower())
                if child is not None:
                    transition_bodies[key] = _body_record(child)
        for short, child in own_trns.items():
            if short not in transition_bodies and not any(k.lower() == short.lower() for k in transition_bodies):
                transition_bodies[short] = _body_record(child)

        if action_bodies:
            pou.sfc["action_bodies"] = action_bodies
        if transition_bodies:
            pou.sfc["transition_bodies"] = transition_bodies
