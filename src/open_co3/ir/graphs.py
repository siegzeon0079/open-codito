"""Deterministic graph identity seams for graphic-language decoders.

Every graphic language decoder (NWL, CFC, SFC — XML or binary) emits plain
dict records.  This module centralizes the *identity* seams a future graph
simulator will need: stable ``node_id`` / ``wire_id`` / ``tag`` values that
depend only on the parsed structure — never on wall-clock time, ``id()``,
hash iteration order or random state — so two runs over the same input
always produce byte-identical ids.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from .models import PouInfo

_SANITIZE_RE = re.compile(r"[^A-Za-z0-9_.-]+")


def sanitize(part: object) -> str:
    """Reduce an arbitrary label to a stable, filesystem-safe token."""
    txt = str(part).strip()
    return _SANITIZE_RE.sub("-", txt) if txt else "-"


def tag(*parts: object) -> str:
    """Deterministic classification tag (e.g. ``nwl.contact.NO``)."""
    return ".".join(sanitize(p) for p in parts if str(p) != "")


def node_id(scope: str, kind: str, index: int) -> str:
    """Stable node identity: ``n:<scope>:<kind>:<index>`` (index zero-padded)."""
    return f"n:{sanitize(scope)}:{sanitize(kind)}:{int(index):04d}"


def wire_id(scope: str, src: str, dst: str) -> str:
    """Stable wire identity: ``w:<scope>:<src>-><dst>``."""
    return f"w:{sanitize(scope)}:{sanitize(src)}->{sanitize(dst)}"


class IdSequencer:
    """Deterministic id allocator.

    Ids depend only on the order of ``next_*`` calls, which is itself fixed
    by the deterministic parse order, so output is always reproducible.
    """

    def __init__(self, scope: str) -> None:
        self.scope = scope
        self._node_seq = 0
        self._wire_seq = 0

    def next_node_id(self, kind: str) -> str:
        self._node_seq += 1
        return node_id(self.scope, kind, self._node_seq)

    def next_wire_id(self, src: str, dst: str) -> str:
        self._wire_seq += 1
        return f"{wire_id(self.scope, src, dst)}#{self._wire_seq:03d}"


def iter_pou_nodes(pou: PouInfo) -> Iterator[tuple[str, str, dict[str, Any]]]:
    """Flatten a POU's decoded graphs into ``(node_id, tag, record)`` triples.

    Yields NWL contacts/coils/FB calls/operations, CFC blocks and SFC
    steps/transitions in deterministic document order.
    """
    seq = IdSequencer(pou.name)
    if isinstance(pou.nwl, dict):
        for net in pou.nwl.get("network_details", []):
            for rec in net.get("contacts", []):
                yield seq.next_node_id("nwl.contact"), tag("nwl", "contact", rec.get("kind")), rec
            for rec in net.get("coils", []):
                yield seq.next_node_id("nwl.coil"), tag("nwl", "coil", rec.get("kind")), rec
            for rec in net.get("fb_calls", []):
                yield seq.next_node_id("nwl.fb"), tag("nwl", "fb_call", rec.get("box_type")), rec
            for rec in net.get("operations", []):
                yield seq.next_node_id("nwl.op"), tag("nwl", "operation", rec.get("box_type")), rec
    if isinstance(pou.cfc, dict):
        for rec in pou.cfc.get("blocks", []):
            yield seq.next_node_id("cfc.block"), tag("cfc", "block", rec.get("typeName")), rec
    if isinstance(pou.sfc, dict):
        for rec in pou.sfc.get("steps", []):
            yield seq.next_node_id("sfc.step"), tag("sfc", "step", rec.get("name")), rec
        for rec in pou.sfc.get("transitions", []):
            yield seq.next_node_id("sfc.trans"), tag("sfc", "transition", rec.get("name")), rec
