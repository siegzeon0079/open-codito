"""Layer-1 wire format: LEB128 varints, string/schema tables, 0x28092002.

Everything an unencrypted CODESYS V3 ZIP container shares between its
``__shared_data_storage_string_table__.auxiliary``,
``__shared_data_storage_schema_table__.auxiliary`` and per-object
``.meta`` / ``.object`` blobs.
"""

from __future__ import annotations

import struct
from typing import Any

DESER_MAGIC = b"\x02\x20\x09\x28"  # little-endian 0x28092002

StringTable = dict[int, str]
SchemaField = tuple[str, int, str | None]
SchemaTable = dict[int, tuple[str, list[SchemaField]]]


def read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    """Read an unsigned LEB128 varint; returns ``(value, new_pos)``."""
    val = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7


def read_wire_type(buf: bytes, pos: int, st: StringTable) -> tuple[int, str | None, int]:
    """Read a wire-type byte plus its optional schema type-id string."""
    wt = buf[pos]
    pos += 1
    tname = None
    if wt & 0x80:
        tsid, pos = read_varint(buf, pos)
        tname = st.get(tsid, f"#{tsid}")
    return wt, tname, pos


def parse_string_table(data: bytes) -> StringTable:
    """Decode a LEB128 string table (``id -> str``)."""
    pos = 0
    count, pos = read_varint(data, pos)
    table: StringTable = {}
    for _ in range(count):
        sid, pos = read_varint(data, pos)
        slen, pos = read_varint(data, pos)
        if pos + slen > len(data):
            break
        table[sid] = data[pos : pos + slen].decode("utf-8", errors="replace")
        pos += slen
    return table


def parse_schema_table(data: bytes, st: StringTable) -> SchemaTable:
    """Decode a LEB128 schema table (``id -> (type_name, fields)``)."""
    pos = 0
    count, pos = read_varint(data, pos)
    schemas: SchemaTable = {}
    for _ in range(count):
        sc_id, pos = read_varint(data, pos)
        type_sid, pos = read_varint(data, pos)
        fcnt, pos = read_varint(data, pos)
        fields: list[SchemaField] = []
        for _ in range(fcnt):
            fname_sid, pos = read_varint(data, pos)
            wt, tname, pos = read_wire_type(data, pos, st)
            fields.append((st.get(fname_sid, f"#{fname_sid}"), wt, tname))
        schemas[sc_id] = (st.get(type_sid, f"#{type_sid}"), fields)
    return schemas


def read_value(
    data: bytes,
    pos: int,
    wt: int,
    tname: str | None,
    schemas: SchemaTable,
    st: StringTable,
) -> tuple[Any, int]:
    """Recursively decode one typed 0x28092002 value."""
    if wt == 0x00:
        return None, pos + 1
    if wt == 0x01:
        return bool(data[pos]), pos + 1
    if wt == 0x02:
        return data[pos], pos + 1
    if wt == 0x03:
        return struct.unpack_from("<b", data, pos)[0], pos + 1
    if wt == 0x04:
        return struct.unpack_from("<h", data, pos)[0], pos + 2
    if wt == 0x05:
        return struct.unpack_from("<H", data, pos)[0], pos + 2
    if wt == 0x06:
        return struct.unpack_from("<d", data, pos)[0], pos + 8
    if wt == 0x07:
        return struct.unpack_from("<f", data, pos)[0], pos + 4
    if wt == 0x08:
        return struct.unpack_from("<i", data, pos)[0], pos + 4
    if wt == 0x09:
        return struct.unpack_from("<I", data, pos)[0], pos + 4
    if wt == 0x0A:
        return struct.unpack_from("<q", data, pos)[0], pos + 8
    if wt == 0x0B:
        return struct.unpack_from("<Q", data, pos)[0], pos + 8
    if wt == 0x0C:
        # 2-byte unsigned value (e.g. LanguageModel Length/Position); decoding
        # this as 4 bytes desynchronised the stream into bogus 0xbe/0xac tags.
        return struct.unpack_from("<H", data, pos)[0], pos + 2
    if wt == 0x0D:
        return struct.unpack_from("<d", data, pos)[0], pos + 8
    if wt in (0x0E, 0x80):
        sid, pos = read_varint(data, pos)
        return st.get(sid, f"#{sid}"), pos
    if wt == 0x0F:
        sc_id, pos = read_varint(data, pos)
        if sc_id == 0:
            # Schema id 0 is a null/empty inline-object sentinel, not a table entry.
            return None, pos
        tguid, fields = schemas[sc_id]
        obj: dict[str, Any] = {"_type": tguid}
        for fname, fwt, ftname in fields:
            val, pos = read_value(data, pos, fwt, ftname, schemas, st)
            obj[fname] = val
        return obj, pos
    if wt in (0x40, 0x81, 0x83):
        cnt, pos = read_varint(data, pos)
        ewt, etname, pos = read_wire_type(data, pos, st)
        if ewt == 0x02 and tname == "System.Byte":
            return f"<bytes:{cnt}>", pos + cnt
        items = []
        for _ in range(cnt):
            val, pos = read_value(data, pos, ewt, etname, schemas, st)
            items.append(val)
        return items, pos
    if wt in (0x41, 0x84):
        cnt, pos = read_varint(data, pos)
        items = []
        for _ in range(cnt):
            ewt, etname, pos = read_wire_type(data, pos, st)
            val, pos = read_value(data, pos, ewt, etname, schemas, st)
            items.append(val)
        return items, pos
    if wt in (0x42, 0x85):
        cnt, pos = read_varint(data, pos)
        kwt, ktname, pos = read_wire_type(data, pos, st)
        vwt, vtname, pos = read_wire_type(data, pos, st)
        out: dict[str, Any] = {}
        for _ in range(cnt):
            k, pos = read_value(data, pos, kwt, ktname, schemas, st)
            v, pos = read_value(data, pos, vwt, vtname, schemas, st)
            out[str(k)] = v
        return out, pos
    if wt == 0x86:
        cnt, pos = read_varint(data, pos)
        kwt, ktname, pos = read_wire_type(data, pos, st)
        out: dict[str, Any] = {}
        for _ in range(cnt):
            k, pos = read_value(data, pos, kwt, ktname, schemas, st)
            vwt, vtname, pos = read_wire_type(data, pos, st)
            v, pos = read_value(data, pos, vwt, vtname, schemas, st)
            out[str(k)] = v
        return out, pos
    raise ValueError(f"Unsupported 0x28092002 wire type 0x{wt:02x} ({tname}) at pos {pos}")


def deserialize(raw: bytes, schemas: SchemaTable, st: StringTable) -> Any:
    """Validate the 0x28092002 header and decode the payload value."""
    if len(raw) < 20 or raw[:4] != DESER_MAGIC:
        raise ValueError("Invalid 0x28092002 magic")
    payload_len = struct.unpack_from("<I", raw, 16)[0]
    p = raw[20 : 20 + payload_len]
    wt, tname, pos = read_wire_type(p, 0, st)
    val, _ = read_value(p, pos, wt, tname, schemas, st)
    return val


def extract_text_document(node: Any) -> str:
    """Extract source text from SP14 ``TextLines`` or SP19+ ``TextBlobForSerialisation``."""
    if not isinstance(node, dict):
        return ""
    td = node.get("TextDocument") if "TextDocument" in node else node
    if not isinstance(td, dict):
        return ""
    if isinstance(td.get("TextBlobForSerialisation"), str):
        return td["TextBlobForSerialisation"]
    lines = td.get("TextLines")
    if isinstance(lines, list):
        return "\n".join(str(item.get("Text", "")) for item in lines if isinstance(item, dict))
    return ""
