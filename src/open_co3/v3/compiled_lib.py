"""Unencrypted compiled-library (``.compiled-library``) support.

Compiled libraries hide their POUs behind ``e6a830b2-...`` stubs; the public
signatures live in the ``__lmd__.auxiliary`` Sphinx-HTML documentation ZIP.
This module extracts those signatures plus the profile / language-model
metadata that distinguishes a compiled library from a plain project.
"""

from __future__ import annotations

import html.parser
import io
import re
import uuid
from typing import Any

from ..detect import V3_LANGUAGE_MODEL_NAME
from ..ir.models import VarDecl
from ..safe_io import SafeZipFile

PROFILE_IDE_HINTS = ("CODESYS", "WAGO", "e!COCKPIT", "TURCK", "Machine")

_SCOPE_MAP = {
    "input": "VAR_INPUT",
    "output": "VAR_OUTPUT",
    "inout": "VAR_IN_OUT",
    "in_out": "VAR_IN_OUT",
    "return": "RETURN",
    "global": "VAR_GLOBAL",
    "constant": "VAR_CONSTANT",
    "local": "VAR",
}

_KIND_MAP = {
    "FB": "function_block",
    "FUN": "function",
    "PRG": "program",
    "STRUCT": "struct",
    "GVL": "gvl",
    "ENUM": "enum",
    "ALIAS": "alias",
    "ITF": "interface",
}


class LmdHtmlTableParser(html.parser.HTMLParser):
    """Minimal stdlib HTML parser for CODESYS ``__lmd__`` Sphinx doc pages."""

    def __init__(self) -> None:
        super().__init__()
        self.h1_text = ""
        self._in_h1 = False
        self.tables: list[list[list[str]]] = []
        self._in_table = False
        self._cur_table: list[list[str]] = []
        self._cur_row: list[str] | None = None
        self._in_cell = False
        self._cell_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "h1":
            self._in_h1 = True
        elif t == "table":
            self._in_table = True
            self._cur_table = []
        elif t == "tr" and self._in_table:
            self._cur_row = []
        elif t in ("th", "td") and self._cur_row is not None:
            self._in_cell = True
            self._cell_parts = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "h1":
            self._in_h1 = False
        elif t in ("th", "td") and self._in_cell:
            self._in_cell = False
            if self._cur_row is not None:
                val = re.sub(r"\s+", " ", "".join(self._cell_parts)).strip()
                self._cur_row.append(val)
        elif t == "tr" and self._cur_row is not None:
            if self._cur_row:
                self._cur_table.append(self._cur_row)
            self._cur_row = None
        elif t == "table" and self._in_table:
            self._in_table = False
            if self._cur_table:
                self.tables.append(self._cur_table)

    def handle_data(self, data: str) -> None:
        if self._in_h1:
            self.h1_text += data
        elif self._in_cell:
            self._cell_parts.append(data)


def parse_lmd_html_docs(lmd_bytes: bytes, depth: int = 0) -> dict[str, dict[str, Any]]:
    """Extract public POU/DUT/GVL signatures from an unencrypted ``__lmd__`` ZIP."""
    if not lmd_bytes.startswith(b"PK\x03\x04"):
        return {}
    docs: dict[str, dict[str, Any]] = {}
    with SafeZipFile(io.BytesIO(lmd_bytes), "__lmd__", depth=depth) as lzf:
        for fn in sorted(lzf.namelist()):
            if not fn.endswith(".html"):
                continue
            parser = LmdHtmlTableParser()
            parser.feed(lzf.read(fn).decode("utf-8", errors="replace"))
            h1 = parser.h1_text.replace("¶", "").strip()
            hm = re.match(r"^([A-Za-z_]\w*)\s*\(([A-Z]+)\)$", h1)
            if not hm:
                continue
            sym_name, sym_tag = hm.group(1), hm.group(2)
            sym_kind = _KIND_MAP.get(sym_tag, sym_tag.lower())
            variables: list[VarDecl] = []

            for table in parser.tables:
                if not table:
                    continue
                hdr = [c.lower() for c in table[0]]
                if "name" not in hdr or "type" not in hdr:
                    continue
                has_scope = hdr[0] == "scope"
                cur_scope = "FIELD" if sym_kind == "struct" else ("VAR_GLOBAL" if sym_kind == "gvl" else "VAR")
                for row in table[1:]:
                    if has_scope:
                        if len(row) == len(hdr):
                            raw_sc = row[0].strip().lower()
                            if raw_sc:
                                cur_scope = _SCOPE_MAP.get(raw_sc, raw_sc.upper())
                            cells = row[1:]
                        elif len(row) == len(hdr) - 1:
                            cells = row
                        else:
                            continue
                    else:
                        cells = row
                    if len(cells) < 2 or not cells[0]:
                        continue
                    vname = cells[0]
                    vtype = cells[1]
                    vinit = cells[2] if len(cells) > 2 else ""
                    vcomm = cells[3] if len(cells) > 3 else ""
                    variables.append(
                        VarDecl(
                            name=vname,
                            data_type=vtype,
                            scope=cur_scope,
                            initial=vinit,
                            comment=vcomm,
                        )
                    )
                if variables:
                    break

            docs[sym_name] = {
                "kind": sym_kind,
                "tag": sym_tag,
                "variables": variables,
                "html_path": fn,
            }
    return docs


def is_compiled_library(names: set[str] | list[str], source: str) -> bool:
    """True when the ZIP carries a language model or a compiled-library name."""
    name_set = set(names)
    return V3_LANGUAGE_MODEL_NAME in name_set or source.lower().endswith(".compiled-library")


def profile_ide_version(profile_bytes: bytes) -> str:
    """Scan the UTF-16 ``profile.auxiliary`` for a recognizable IDE string."""
    for m in re.findall(rb"(?:[\x20-\x7e]\x00){6,}", profile_bytes):
        s = m.decode("utf-16le", errors="ignore")
        if any(k in s for k in PROFILE_IDE_HINTS):
            return s
    return ""


def language_model_meta(lm_raw: bytes) -> dict[str, Any]:
    """Metadata for ``__languagemodel.auxiliary`` (size + leading GUID)."""
    meta: dict[str, Any] = {"languagemodel_bytes": len(lm_raw)}
    if len(lm_raw) >= 16:
        meta["languagemodel_guid"] = str(uuid.UUID(bytes_le=lm_raw[:16]))
    return meta
