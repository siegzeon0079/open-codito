"""JSON serialization of :class:`ProjectSummary` payloads (schema v0.1).

The payload shape is::

    {"schema_version": "0.1", "count": N, "projects": [ ... ]}

and is versioned: bump :data:`SCHEMA_VERSION` only deliberately, together
with ``docs/TODO.md`` (CD4.3) and ``CHANGELOG.md``.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

from .models import ProjectSummary

SCHEMA_VERSION = "0.1"

#: Human-readable description of the v0.1 payload schema (flat map).
PAYLOAD_SCHEMA_V01: dict[str, str] = {
    "schema_version": "Always '0.1' for this release.",
    "count": "Number of project views in 'projects'.",
    "projects[]": "One ProjectSummary per parsed container / POU view.",
    "projects[].format_kind": "Detection label (plcopen_xml, v3_zip_project, ...).",
    "projects[].duts[]": "Objects: {name, declaration} (tuple-free form).",
    "projects[].pous[].nwl.network_details[]": "Decoded LD/FBD/IL networks.",
    "projects[].warnings[]": "Human-readable non-fatal notices.",
}


def summary_to_dict(summary: ProjectSummary) -> dict[str, Any]:
    """Convert one summary to a JSON-safe dict (DUT tuples become objects)."""
    d = dataclasses.asdict(summary)
    d["duts"] = [{"name": name, "declaration": decl} for name, decl in summary.duts]
    return d


def json_payload(projects: list[ProjectSummary]) -> dict[str, Any]:
    """Build the versioned ``{schema_version, count, projects}`` payload."""
    return {
        "schema_version": SCHEMA_VERSION,
        "count": len(projects),
        "projects": [summary_to_dict(s) for s in projects],
    }


def dump_json(projects: list[ProjectSummary], indent: int = 2) -> str:
    """Serialize projects to a JSON string."""
    return json.dumps(json_payload(projects), indent=indent, ensure_ascii=False)


def write_json(path: str | Path, projects: list[ProjectSummary]) -> None:
    """Write the JSON payload to ``path`` (UTF-8, trailing newline)."""
    Path(path).write_text(dump_json(projects) + "\n", encoding="utf-8")
