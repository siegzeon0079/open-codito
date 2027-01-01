"""Unified intermediate-representation (IR) data model.

These dataclasses are the single lingua franca shared by every format
parser: whatever the input (PLCopen XML, V3 ZIP containers, V2.3 binaries,
fallback archives), each parser produces a :class:`ProjectSummary`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class VarDecl:
    """One IEC 61131-3 variable declaration."""

    name: str
    data_type: str
    scope: str = "VAR"
    initial: str = ""
    comment: str = ""
    address: str = ""
    qualifiers: str = ""

    @property
    def qualifier(self) -> str:
        """Singular alias for the variable block qualifiers."""
        return self.qualifiers


@dataclass
class TaskInfo:
    """One task configuration entry."""

    name: str
    interval: str = ""
    priority: str = ""
    kind: str = ""
    calls: list[str] = field(default_factory=list)
    core: str = ""


@dataclass
class PouInfo:
    """One POU (program / function block / function) view.

    ``sfc`` / ``cfc`` / ``nwl`` hold the decoded graphic-language graphs as
    plain deterministic dicts (see :mod:`open_co3.ir.graphs`).
    """

    name: str
    pou_type: str
    language: str
    variables: list[VarDecl] = field(default_factory=list)
    st_code: str = ""
    sfc: dict[str, Any] | None = None
    cfc: dict[str, Any] | None = None
    nwl: dict[str, Any] | None = None
    mtime: str = ""
    raw_decl: str = ""
    parent_pou: str = ""
    member_kind: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict view of this POU, including child metadata."""
        return asdict(self)


@dataclass
class ProjectSummary:
    """Top-level parse result for one project / library / archive view."""

    source: str
    format_kind: str
    ide_version: str = ""
    target: str = ""
    tasks: list[TaskInfo] = field(default_factory=list)
    gvls: dict[str, list[VarDecl]] = field(default_factory=dict)
    duts: list[tuple[str, str]] = field(default_factory=list)
    pous: list[PouInfo] = field(default_factory=list)
    libraries: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
