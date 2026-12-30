"""CODESYS File-Based Storage (FBS) project support (``.fbsproj`` / ``.fbslib``)."""

from __future__ import annotations

from .folder import (
    is_fbs_root,
    looks_like_fbs_zip,
    parse_fbs_files,
    parse_fbs_folder,
    parse_fbs_zip,
)

__all__ = [
    "is_fbs_root",
    "looks_like_fbs_zip",
    "parse_fbs_files",
    "parse_fbs_folder",
    "parse_fbs_zip",
]
