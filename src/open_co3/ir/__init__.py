"""Intermediate representation: models, deterministic graph seams, JSON."""

from __future__ import annotations

from .fbd_flow import build_fbd_flow_graph
from .graphs import IdSequencer, iter_pou_nodes, node_id, sanitize, tag, wire_id
from .models import PouInfo, ProjectSummary, TaskInfo, VarDecl
from .serialize import (
    PAYLOAD_SCHEMA_V01,
    SCHEMA_VERSION,
    dump_json,
    json_payload,
    summary_to_dict,
    write_json,
)

__all__ = [
    "PAYLOAD_SCHEMA_V01",
    "SCHEMA_VERSION",
    "IdSequencer",
    "PouInfo",
    "ProjectSummary",
    "TaskInfo",
    "VarDecl",
    "build_fbd_flow_graph",
    "dump_json",
    "iter_pou_nodes",
    "json_payload",
    "node_id",
    "sanitize",
    "summary_to_dict",
    "tag",
    "wire_id",
    "write_json",
]
