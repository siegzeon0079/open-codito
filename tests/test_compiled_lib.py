"""Synthetic unencrypted V3 ZIP container tests (project + compiled library)."""

from __future__ import annotations

import io
import struct
import zipfile

from open_co3.v3 import guids
from open_co3.v3.zip_project import parse_v3_zip_project


def varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def wrap_payload(value_bytes: bytes) -> bytes:
    """Wrap wire VALUE bytes (no leading wire-type byte) in a 0x28092002 blob.

    The deserializer reads one wire-type byte at the start of the payload,
    then decodes the value: so the top-level value byte is written here and
    nested values must NOT repeat their own wire-type byte.
    """
    payload = b"\x42" + value_bytes
    return b"\x02\x20\x09\x28" + b"\x00" * 12 + struct.pack("<I", len(payload)) + payload


class StringPool:
    """Assigns deterministic string ids while encoding wire values."""

    def __init__(self) -> None:
        self.entries: dict[int, str] = {}
        self._next = 10

    def sid(self, text: str) -> int:
        for sid, existing in self.entries.items():
            if existing == text:
                return sid
        sid = self._next
        self._next += 1
        self.entries[sid] = text
        return sid

    def table_bytes(self) -> bytes:
        out = bytearray(varint(len(self.entries)))
        for sid, text in self.entries.items():
            raw = text.encode("utf-8")
            out += varint(sid) + varint(len(raw)) + raw
        return bytes(out)


def map_value_of_strs(pool: StringPool, mapping: dict[str, str]) -> bytes:
    """Wire value for a flat dict[str, str]: [cnt][kwt=0e][vwt=0e][pairs...]."""
    out = bytearray(varint(len(mapping))) + b"\x0e" + b"\x0e"
    for k, v in mapping.items():
        out += varint(pool.sid(k)) + varint(pool.sid(v))
    return bytes(out)


def map_value_of_maps(pool: StringPool, mapping: dict[str, bytes]) -> bytes:
    """Wire value for dict[str, nested-map]: [cnt][kwt=0e][vwt=42][pairs...]."""
    out = bytearray(varint(len(mapping))) + b"\x0e" + b"\x42"
    for k, v in mapping.items():
        out += varint(pool.sid(k)) + v
    return bytes(out)


def text_doc(pool: StringPool, text: str) -> bytes:
    """Wire value for a TextDocument-style map holding one text blob."""
    return map_value_of_strs(pool, {"TextBlobForSerialisation": text})


def build_v3_zip(pool: StringPool, blobs: dict[str, bytes], languagemodel: bytes | None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("__shared_data_storage_string_table__.auxiliary", pool.table_bytes())
        zf.writestr("__shared_data_storage_schema_table__.auxiliary", varint(0))
        for name, blob in blobs.items():
            zf.writestr(name, blob)
        if languagemodel is not None:
            zf.writestr("__languagemodel.auxiliary", languagemodel)
    return buf.getvalue()


def make_container(languagemodel: bytes | None) -> bytes:
    pool = StringPool()
    pou_guid = "11111111-2222-3333-4444-555555555555"
    gvl_guid = "66666666-7777-8888-9999-aaaaaaaaaaaa"

    pou_decl = "PROGRAM Main\nVAR\n x : INT;\nEND_VAR\n"
    pou_code = "x := x + 1;"
    gvl_decl = "VAR_GLOBAL\n g : BOOL;\nEND_VAR\n"

    blobs = {
        pou_guid + ".meta": wrap_payload(
            map_value_of_strs(pool, {"Name": "Main", "TypeGuid": guids.V3_TYPE_POU, "ParentGuid": ""})
        ),
        pou_guid + ".object": wrap_payload(
            map_value_of_maps(
                pool,
                {
                    "Interface": map_value_of_maps(pool, {"TextDocument": text_doc(pool, pou_decl)}),
                    "Implementation": map_value_of_maps(pool, {"TextDocument": text_doc(pool, pou_code)}),
                },
            )
        ),
        gvl_guid + ".meta": wrap_payload(
            map_value_of_strs(pool, {"Name": "StandardVars", "TypeGuid": guids.V3_TYPE_GVL, "ParentGuid": ""})
        ),
        gvl_guid + ".object": wrap_payload(
            map_value_of_maps(pool, {"Interface": map_value_of_maps(pool, {"TextDocument": text_doc(pool, gvl_decl)})})
        ),
    }
    return build_v3_zip(pool, blobs, languagemodel)


def test_plain_project_container() -> None:
    data = make_container(languagemodel=None)
    summary = parse_v3_zip_project(data, "Synthetic.project")

    assert summary.format_kind == "v3_zip_project"
    assert summary.ide_version == "CODESYS V3.5"
    assert len(summary.pous) == 1
    pou = summary.pous[0]
    assert pou.name == "Main"
    assert pou.pou_type == "program"
    assert pou.language == "ST"
    assert pou.st_code == "x := x + 1;"
    assert pou.variables[0].name == "x"
    assert pou.variables[0].data_type == "INT"
    assert pou.variables[0].scope == "VAR"
    assert summary.gvls["StandardVars"][0].name == "g"
    assert summary.gvls["StandardVars"][0].data_type == "BOOL"
    assert summary.warnings == []


def test_compiled_library_container() -> None:
    # 16 arbitrary bytes -> read as a bytes_le GUID by the language-model probe
    languagemodel = bytes(range(16))
    data = make_container(languagemodel=languagemodel)
    summary = parse_v3_zip_project(data, "Synthetic.compiled-library")

    assert summary.format_kind == "v3_zip_compiled_lib"
    assert summary.meta["languagemodel_bytes"] == 16
    assert len(summary.meta["languagemodel_guid"]) == 36
    assert summary.meta["string_table_entries"] > 0
    assert summary.meta["schema_count"] == 0
