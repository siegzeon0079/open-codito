"""Bounded, traversal-safe I/O guards for archives and XML (pure stdlib).

Shared security layer (import DAG layer 1) used by every archive and XML
parser: ZIP bombs (bounded per-member and total decompressed sizes plus a
compression-ratio cap), archive nesting bombs (depth cap), path-traversal
member names, and oversized or DTD/ENTITY-carrying XML.  All limits are
checked *before* expensive decompression, so hostile inputs fail fast.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from typing import Any

__all__ = [
    "MAX_NATIVE_EXPORT_XML_BYTES",
    "MAX_XML_BYTES",
    "SafeZipFile",
    "UnsafeArchive",
    "UnsafeXml",
    "ZipPolicy",
    "check_member_name",
    "safe_zipfile",
]

MAX_ZIP_MEMBERS = 20_000
MAX_MEMBER_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
MAX_COMPRESSION_RATIO = 500
MAX_ARCHIVE_DEPTH = 8
MAX_XML_BYTES = 32 * 1024 * 1024
MAX_NATIVE_EXPORT_XML_BYTES = 96 * 1024 * 1024

_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")


class UnsafeArchive(ValueError):
    """Raised when an archive violates the safety policy (bomb/traversal)."""


class UnsafeXml(ValueError):
    """Raised when XML input is structurally unsafe (DTD/entities/size)."""


@dataclass(frozen=True)
class ZipPolicy:
    """Bounded-extraction limits for :class:`SafeZipFile`."""

    max_members: int = MAX_ZIP_MEMBERS
    max_member_bytes: int = MAX_MEMBER_BYTES
    max_total_bytes: int = MAX_TOTAL_BYTES
    max_ratio: int = MAX_COMPRESSION_RATIO
    max_depth: int = MAX_ARCHIVE_DEPTH


def check_member_name(name: str) -> None:
    """Reject absolute or ``..``-traversing archive member names (zip-slip guard)."""
    norm = name.replace("\\", "/")
    if norm.startswith("/") or _WINDOWS_DRIVE_RE.match(norm):
        raise UnsafeArchive(f"absolute archive member name: {name!r}")
    if any(part == ".." for part in norm.split("/")):
        raise UnsafeArchive(f"path traversal in archive member name: {name!r}")


class SafeZipFile(zipfile.ZipFile):
    """:class:`zipfile.ZipFile` with bomb and traversal guards on every read."""

    def __init__(
        self, file: Any, source: str = "", *, depth: int = 0, policy: ZipPolicy | None = None
    ) -> None:
        self.policy = policy or ZipPolicy()
        self.source = source or getattr(file, "name", "")
        if depth > self.policy.max_depth:
            raise UnsafeArchive(
                f"{self.source}: archive nesting deeper than {self.policy.max_depth} level(s)"
            )
        super().__init__(file)
        self.depth = depth
        self._total_read = 0
        infos = self.infolist()
        if len(infos) > self.policy.max_members:
            raise UnsafeArchive(
                f"{self.source}: {len(infos)} members exceed the cap of {self.policy.max_members}"
            )
        for info in infos:
            check_member_name(info.filename)

    def open(
        self,
        name: str | zipfile.ZipInfo,
        mode: str = "r",
        pwd: bytes | None = None,
        *,
        force_zip64: bool = False,
    ) -> io.BytesIO:
        """Return a bounded in-memory stream for read-only access."""
        if mode != "r":
            raise ValueError("SafeZipFile only supports read mode")
        return io.BytesIO(self.read(name, pwd=pwd))

    def read(self, name: str | zipfile.ZipInfo, pwd: bytes | None = None) -> bytes:  # type: ignore[override]
        """Read one member with size/ratio/total bounds (fails fast, no bombs)."""
        info = name if isinstance(name, zipfile.ZipInfo) else self.getinfo(name)
        check_member_name(info.filename)
        if info.file_size > self.policy.max_member_bytes:
            raise UnsafeArchive(
                f"{self.source}:{info.filename} declares {info.file_size:,} bytes "
                f"(cap {self.policy.max_member_bytes:,})"
            )
        comp = max(info.compress_size, 1)
        if info.file_size // comp > self.policy.max_ratio:
            raise UnsafeArchive(
                f"{self.source}:{info.filename} compression ratio "
                f"{info.file_size // comp:,} exceeds {self.policy.max_ratio} (zip bomb?)"
            )
        with super().open(info, pwd=pwd) as fh:
            data = fh.read(self.policy.max_member_bytes + 1)
        if len(data) > self.policy.max_member_bytes:
            raise UnsafeArchive(f"{self.source}:{info.filename} decompressed beyond the member cap")
        self._total_read += len(data)
        if self._total_read > self.policy.max_total_bytes:
            raise UnsafeArchive(
                f"{self.source}: total decompressed bytes exceed the {self.policy.max_total_bytes:,} cap"
            )
        return data


def safe_zipfile(
    file: Any, source: str = "", *, depth: int = 0, policy: ZipPolicy | None = None
) -> SafeZipFile:
    """Open a possibly-hostile ZIP archive with all guards enabled."""
    return SafeZipFile(file, source, depth=depth, policy=policy)
