"""Structured Text control-flow graph and CASE state-machine extractor."""
from __future__ import annotations

from typing import Any

from .parser import parse_st
from .to_fbd_tree import _fmt_expr

_FLOW_LIMIT = 6
_STATE_LIMIT = 5
def _clip(text: str, limit: int = 96) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."
def _capped(lines: list[str], limit: int) -> list[str]:
    return list(lines) if len(lines) <= limit else [*lines[: limit - 1], f"+{len(lines) - (limit - 1)} more"]
def _action_text(stmt: dict[str, Any]) -> str:
    kind = stmt.get("kind")
    if kind == "assign":
        op = "REF=" if stmt.get("op") == "REF=" else ":="
        return _clip(f"{stmt.get('target') or ''} {op} {_fmt_expr(stmt.get('expr'))}")
    if kind == "call":
        return _clip(_fmt_expr(stmt))
    if kind == "raw":
        return _clip(next((ln.strip() for ln in str(stmt.get("text") or "").splitlines() if ln.strip()), ""))
    return _clip(_fmt_expr(stmt))
def _action_lines(stmt: dict[str, Any]) -> list[str]:
    if stmt.get("kind") == "raw":
        return [_clip(ln.strip()) for ln in str(stmt.get("text") or "").splitlines() if ln.strip()]
    return [_action_text(stmt)]
def _collect_actions(stmt: Any, selector: str, out: list[str]) -> None:
    if not isinstance(stmt, dict):
        return
    kind = stmt.get("kind")
    if kind == "assign":
        if str(stmt.get("target") or "") != selector:
            out.append(_action_text(stmt))
        return
    if kind in ("call", "raw"):
        out.extend(_action_lines(stmt))
        return
    if kind == "if":
        for branch in stmt.get("branches") or []:
            for child in branch.get("body") or []:
                _collect_actions(child, selector, out)
        return
    if kind == "case":
        for arm in stmt.get("arms") or []:
            for child in arm.get("body") or []:
                _collect_actions(child, selector, out)
        for child in stmt.get("else_body") or []:
            _collect_actions(child, selector, out)
        return
    if kind in ("for", "while", "repeat"):
        for child in stmt.get("body") or []:
            _collect_actions(child, selector, out)
def _has_selector_assign(stmt: Any, selector: str) -> bool:
    if isinstance(stmt, list):
        return any(_has_selector_assign(x, selector) for x in stmt)
    if not isinstance(stmt, dict):
        return False
    if stmt.get("kind") == "assign" and str(stmt.get("target") or "") == selector:
        return True
    for value in stmt.values():
        if isinstance(value, list) and any(_has_selector_assign(x, selector) for x in value):
            return True
        if isinstance(value, dict) and _has_selector_assign(value, selector):
            return True
    return False
def _is_state_machine(stmt: dict[str, Any]) -> bool:
    if stmt.get("kind") != "case":
        return False
    selector = _fmt_expr(stmt.get("selector")).strip()
    return bool(selector) and any(_has_selector_assign(arm.get("body"), selector) for arm in stmt.get("arms") or [])
def _extract_transitions(arms: list[dict[str, Any]], else_body: list[Any], selector: str) -> list[dict[str, str]]:
    transitions: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    def add(src: str, dst: str, guard: str) -> None:
        key = (src, dst, guard)
        if key not in seen:
            seen.add(key)
            transitions.append({"src": src, "dst": dst, "guard": guard})
    def walk(body: list[Any], src: str, guard: str) -> None:
        for stmt in body:
            if not isinstance(stmt, dict):
                continue
            kind = stmt.get("kind")
            if kind == "assign" and str(stmt.get("target") or "") == selector:
                add(src, _fmt_expr(stmt.get("expr")).strip(), guard)
            elif kind == "if":
                for branch in stmt.get("branches") or []:
                    cond = branch.get("cond")
                    if cond is None:
                        walk(branch.get("body") or [], src, guard)
                    else:
                        cond_txt = _fmt_expr(cond).strip()
                        next_guard = cond_txt if not guard else f"{guard} AND {cond_txt}"
                        walk(branch.get("body") or [], src, next_guard)
            elif kind in ("for", "while", "repeat"):
                walk(stmt.get("body") or [], src, guard)
            elif kind == "case":
                for arm in stmt.get("arms") or []:
                    walk(arm.get("body") or [], src, guard)
                walk(stmt.get("else_body") or [], src, guard)
    for arm in arms:
        labels = [str(x) for x in (arm.get("labels") or [])]
        walk(arm.get("body") or [], ",".join(labels) if labels else "ELSE", "")
    if else_body:
        walk(else_body, "ELSE", "")
    return transitions
def _build_state_machine(stmt: dict[str, Any]) -> dict[str, Any]:
    selector = _fmt_expr(stmt.get("selector")).strip()
    arms = stmt.get("arms") or []
    states: list[dict[str, Any]] = []
    for arm in arms:
        labels = [str(x) for x in (arm.get("labels") or [])]
        sid = ",".join(labels) if labels else "ELSE"
        actions: list[str] = []
        for child in arm.get("body") or []:
            _collect_actions(child, selector, actions)
        states.append({"id": sid, "label": ", ".join(labels) if labels else "ELSE",
                       "actions": _capped(actions, _STATE_LIMIT)})
    else_body = stmt.get("else_body") or []
    if else_body:
        actions = []
        for child in else_body:
            _collect_actions(child, selector, actions)
        states.append({"id": "ELSE", "label": "ELSE", "actions": _capped(actions, _STATE_LIMIT)})
    return {"selector": selector, "states": states,
            "transitions": _extract_transitions(arms, else_body, selector)}
class _FlowBuilder:
    def __init__(self) -> None:
        self.nodes: list[dict[str, Any]] = []
        self.edges: list[dict[str, Any]] = []
        self._counter = 0
    def _node(self, kind: str, **fields: Any) -> str:
        self._counter += 1
        nid = f"n{self._counter}"
        self.nodes.append({"id": nid, "kind": kind, **fields})
        return nid
    def _edge(self, src: str, dst: str, label: str = "", *, back: bool = False) -> None:
        edge: dict[str, Any] = {"src": src, "dst": dst}
        if label:
            edge["label"] = label
        if back:
            edge["back_edge"] = True
        self.edges.append(edge)
    def _seq(self, stmts: list[Any]) -> tuple[str | None, list[tuple[str, str]]]:
        entry: str | None = None
        pending: list[tuple[str, str]] = []
        i = 0
        while i < len(stmts):
            stmt = stmts[i]
            if not isinstance(stmt, dict):
                i += 1
                continue
            kind = stmt.get("kind")
            if kind in ("assign", "call", "raw"):
                lines: list[str] = []
                while (i < len(stmts) and isinstance(stmts[i], dict)
                       and stmts[i].get("kind") in ("assign", "call", "raw")):
                    lines.extend(_action_lines(stmts[i]))
                    i += 1
                nid = self._node("action", lines=_capped(lines, _FLOW_LIMIT))
                frag: tuple[str | None, list[tuple[str, str]]] = (nid, [(nid, "")])
            elif kind == "if":
                frag, i = self._if(stmt), i + 1
            elif kind in ("for", "while", "repeat"):
                frag, i = self._loop(stmt, str(kind)), i + 1
            elif kind == "case":
                frag, i = self._case(stmt), i + 1
            elif kind in ("return", "exit"):
                nid = self._node(str(kind), label=str(kind).upper())
                frag, i = (nid, []), i + 1
            else:
                nid = self._node("action", lines=[str(kind or stmt)])
                frag, i = (nid, [(nid, "")]), i + 1
            f_entry, f_exits = frag
            if f_entry is not None:
                if entry is None:
                    entry = f_entry
                else:
                    for src, label in pending:
                        self._edge(src, f_entry, label)
                pending = f_exits
                if not pending:
                    break
        return entry, pending
    def _if(self, stmt: dict[str, Any]) -> tuple[str | None, list[tuple[str, str]]]:
        first: str | None = None
        prev: str | None = None
        exits: list[tuple[str, str]] = []
        for branch in stmt.get("branches") or []:
            cond, body = branch.get("cond"), branch.get("body") or []
            if cond is not None:
                cond_txt = _fmt_expr(cond).strip()
                dec = self._node("decision", cond=cond_txt, label=f"IF {cond_txt}")
                if first is None:
                    first = dec
                if prev is not None:
                    self._edge(prev, dec, "F")
                entry, child_exits = self._seq(body)
                if entry is not None:
                    self._edge(dec, entry, "T")
                    exits.extend(child_exits)
                else:
                    exits.append((dec, "T"))
                prev = dec
            else:
                entry, child_exits = self._seq(body)
                if prev is not None:
                    if entry is not None:
                        self._edge(prev, entry, "F")
                        exits.extend(child_exits)
                    else:
                        exits.append((prev, "F"))
                    prev = None
        if prev is not None:
            exits.append((prev, "F"))
        return first, exits
    def _loop(self, stmt: dict[str, Any], kind: str) -> tuple[str | None, list[tuple[str, str]]]:
        if kind == "for":
            step = f" BY {_fmt_expr(stmt.get('step'))}" if stmt.get("step") is not None else ""
            label = (f"FOR {stmt.get('var') or ''} := {_fmt_expr(stmt.get('start'))} "
                     f"TO {_fmt_expr(stmt.get('end'))}{step} DO")
        elif kind == "repeat":
            until = stmt.get("until") if stmt.get("until") is not None else stmt.get("cond")
            label = f"REPEAT ... UNTIL {_fmt_expr(until)}"
        else:
            label = f"WHILE {_fmt_expr(stmt.get('cond'))} DO"
        loop = self._node("loop", loop_kind=kind.upper(), label=label)
        entry, exits = self._seq(stmt.get("body") or [])
        if entry is not None:
            self._edge(loop, entry, "body")
            for src, _ in exits:
                self._edge(src, loop, "back", back=True)
        else:
            self._edge(loop, loop, "back", back=True)
        return loop, [(loop, "F")]
    def _case(self, stmt: dict[str, Any]) -> tuple[str | None, list[tuple[str, str]]]:
        selector = _fmt_expr(stmt.get("selector")).strip()
        first: str | None = None
        prev: str | None = None
        exits: list[tuple[str, str]] = []
        for arm in stmt.get("arms") or []:
            labels = ", ".join(str(x) for x in (arm.get("labels") or []))
            cond_txt = f"{selector} = {labels}"
            dec = self._node("decision", cond=cond_txt, label=cond_txt)
            if first is None:
                first = dec
            if prev is not None:
                self._edge(prev, dec, "F")
            entry, child_exits = self._seq(arm.get("body") or [])
            if entry is not None:
                self._edge(dec, entry, "T")
                exits.extend(child_exits)
            else:
                exits.append((dec, "T"))
            prev = dec
        else_body = stmt.get("else_body") or []
        if else_body:
            entry, child_exits = self._seq(else_body)
            if prev is not None:
                if entry is not None:
                    self._edge(prev, entry, "F")
                    exits.extend(child_exits)
                else:
                    exits.append((prev, "F"))
                prev = None
        if prev is not None:
            exits.append((prev, "F"))
        return first, exits
    def build(self, stmts: list[Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        if not stmts:
            return [], []
        start = self._node("start", label="START")
        entry, exits = self._seq(stmts)
        end = self._node("end", label="END")
        if entry is None:
            self._edge(start, end)
        else:
            self._edge(start, entry)
            for src, label in exits:
                self._edge(src, end, label)
        return self.nodes, self.edges
def build_st_cfg(pou: Any) -> dict[str, Any]:
    """Build a JSON-serializable state-machine / structured CFG for an ST POU."""
    if isinstance(pou, dict):
        name = str(pou.get("name") or pou.get("pou_name") or "ST")
        st_code = str(pou.get("st_code") or "")
    else:
        name = str(getattr(pou, "name", None) or getattr(pou, "pou_name", None) or "ST")
        st_code = str(getattr(pou, "st_code", None) or "")
    stmts = parse_st(st_code)
    if not stmts:
        return {"pou_name": name, "mode": "empty", "state_machines": [], "nodes": [], "edges": []}
    state_machines: list[dict[str, Any]] = []
    flow_stmts: list[Any] = []
    for stmt in stmts:
        if isinstance(stmt, dict) and _is_state_machine(stmt):
            state_machines.append(_build_state_machine(stmt))
        else:
            flow_stmts.append(stmt)
    nodes, edges = _FlowBuilder().build(flow_stmts)
    return {"pou_name": name, "mode": "state_machine" if state_machines else "flowchart",
            "state_machines": state_machines, "nodes": nodes, "edges": edges}
