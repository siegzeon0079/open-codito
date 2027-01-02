"""Lower SFC graph dicts into readable IEC 61131-3 Structured Text."""

from __future__ import annotations

import re
from typing import Any

_BAD_IDENT = re.compile(r"[^A-Za-z0-9_]+")


def _step_label(name: Any, index: int) -> str:
    raw = str(name or "").strip()
    label = _BAD_IDENT.sub("_", raw or f"Step{index + 1}").strip("_") or f"Step{index + 1}"
    if label[0].isdigit():
        label = f"_{label}"
    return label


def _strip_st_comments(text: str) -> str:
    out: list[str] = []
    i, n = 0, len(text)
    in_str: str | None = None
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "$" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
        elif ch in ("'", '"'):
            in_str = ch
            out.append(ch)
            i += 1
        elif ch == "(" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*)", i + 2)
            if end < 0:
                break
            out.append(" ")
            i = end + 2
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i + 2)
            if nl < 0:
                break
            i = nl
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _lookup_ci(mapping: dict[str, Any] | None, key: str) -> tuple[str, dict[str, Any] | None]:
    if not isinstance(mapping, dict) or not key:
        return key, None
    direct = mapping.get(key)
    if isinstance(direct, dict):
        return key, direct
    low = key.lower()
    for k, v in mapping.items():
        if k.lower() == low and isinstance(v, dict):
            return k, v
    return key, None


def _action_lines(actions: Any, action_bodies: dict[str, Any] | None = None) -> list[str]:
    lines: list[str] = []
    for act in actions or []:
        if not isinstance(act, dict):
            continue
        target = str(act.get("target") or "").strip()
        if not target:
            continue
        qualifier = str(act.get("qualifier") or "N").strip() or "N"
        duration = str(act.get("duration") or "").strip()
        suffix = f" [{duration}]" if duration else ""
        _, body = _lookup_ci(action_bodies, target)
        lang = str((body or {}).get("language") or "").strip()
        is_st = not lang or lang.upper() == "ST"
        st_body = str(body.get("st_code") or "").strip() if (body and is_st) else ""
        if st_body:
            lines.append(f"        (* {qualifier}{suffix}: {target} [ST] *)")
            for bline in st_body.splitlines():
                lines.append(f"        {bline}")
        else:
            lang_note = f" [{lang}]" if lang else ""
            lines.append(f"        (* {qualifier}{suffix}: {target}{lang_note} *)")
            lines.append(f"        {target}();")
    return lines


def _resolve_transition_cond(cond: str, trans_bodies: dict[str, Any]) -> tuple[str, str]:
    matched_key, body = _lookup_ci(trans_bodies, cond)
    if body is None:
        return cond, ""
    lang = str(body.get("language") or "ST").strip()
    if lang.upper() != "ST":
        return cond, f"{cond} [{lang}]"
    st_body = _strip_st_comments(str(body.get("st_code") or "")).strip()
    if not st_body:
        return cond, ""
    expr = " ".join(ln.strip() for ln in st_body.splitlines() if ln.strip()).rstrip(";").strip()
    short = str(body.get("pou") or "").rsplit(".", 1)[-1].strip()
    for cand in dict.fromkeys(c for c in (cond, matched_key, short) if c):
        m = re.match(rf"^{re.escape(cand)}\s*:=\s*", expr, flags=re.IGNORECASE)
        if m:
            expr = expr[m.end() :].strip()
            break
    return (expr or cond), cond


def sfc_to_st(sfc: dict[str, Any], pou_name: str = "") -> str:
    """Synthesize a ``CASE _sfc_step OF`` state machine from an SFC dict."""
    if not isinstance(sfc, dict):
        return ""
    raw_steps = [s for s in (sfc.get("steps") or []) if isinstance(s, dict)]
    if not raw_steps:
        return ""

    labels: list[str] = []
    id_to_label: dict[str, str] = {}
    name_to_label: dict[str, str] = {}
    steps: list[dict[str, Any]] = []
    for index, step in enumerate(raw_steps):
        label = _step_label(step.get("name"), index)
        labels.append(label)
        steps.append(step)
        name = str(step.get("name") or "").strip()
        if name:
            name_to_label[name] = label
        local_id = str(step.get("localId") or step.get("id") or "").strip()
        if local_id:
            id_to_label[local_id] = label

    def resolve(ref: Any) -> str:
        key = str(ref or "").strip()
        return id_to_label.get(key) or name_to_label.get(key) or (_step_label(key, 0) if key else "")

    initial_index = next((i for i, s in enumerate(steps) if s.get("initial")), 0)
    initial_label = labels[initial_index]
    outgoing: dict[str, list[tuple[str, str]]] = {label: [] for label in labels}

    jump_by_source: dict[str, list[str]] = {}
    default_jumps: list[str] = []
    for jump in sfc.get("jumps") or []:
        if not isinstance(jump, dict):
            continue
        target = resolve(jump.get("target") or jump.get("to"))
        if not target:
            continue
        source_raw = jump.get("from") or jump.get("source") or ""
        source = resolve(source_raw) if source_raw else ""
        if source in outgoing:
            jump_by_source.setdefault(source, []).append(target)
        else:
            default_jumps.append(target)

    default_jump = default_jumps[0] if default_jumps else ""
    fallback_jump = default_jump
    for index, trans in enumerate(t for t in (sfc.get("transitions") or []) if isinstance(t, dict)):
        condition = str(trans.get("condition") or trans.get("name") or "").strip() or "TRUE"
        source_raw = trans.get("from") or trans.get("source") or ""
        source = resolve(source_raw) if source_raw else ""
        if source not in outgoing:
            source = labels[min(index, len(labels) - 1)]
        target_raw = trans.get("target") or trans.get("to") or ""
        target = resolve(target_raw) if target_raw else ""
        if not target:
            pending = jump_by_source.get(source)
            if pending:
                target = pending.pop(0)
            else:
                source_index = labels.index(source)
                if source_index + 1 < len(labels):
                    target = labels[source_index + 1]
                elif fallback_jump:
                    target = fallback_jump
                    fallback_jump = ""
                else:
                    target = initial_label
        outgoing[source].append((condition, target))

    for source, targets in jump_by_source.items():
        for target in targets:
            outgoing[source].append(("TRUE", target))
    if fallback_jump:
        outgoing[labels[-1]].append(("TRUE", fallback_jump))

    title = f"SFC lowered to ST: {pou_name}" if pou_name else "SFC lowered to ST"
    lines = [
        f"(* {title} *)",
        f"(* Initial step: {initial_label} *)",
        "CASE _sfc_step OF",
    ]
    for label, step in zip(labels, steps, strict=False):
        lines.append(f"    {label}:")
        comment = str(step.get("comment") or "").strip()
        if comment:
            lines.append(f"        (* {comment} *)")
        action_lines = _action_lines(step.get("actions"), sfc.get("action_bodies"))
        if action_lines:
            lines.extend(action_lines)
        else:
            lines.append("        (* no actions *)")
        trans_bodies = sfc.get("transition_bodies") or {}
        for condition, target in outgoing.get(label, []):
            expr, tname = _resolve_transition_cond(condition, trans_bodies)
            note = f" (* {tname} *)" if tname else ""
            if expr.upper() == "TRUE":
                lines.append(f"        _sfc_step := {target};{note}")
            else:
                lines.extend(
                    [
                        f"        IF {expr} THEN{note}",
                        f"            _sfc_step := {target};",
                        "        END_IF;",
                    ]
                )
        lines.append("")
    lines.extend(
        [
            "    ELSE",
            f"        (* unknown step -> initial step {initial_label} *)",
            f"        _sfc_step := {initial_label};",
            "END_CASE;",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"
