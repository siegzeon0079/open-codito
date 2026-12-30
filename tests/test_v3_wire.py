"""V3 wire layer tests: varints, string/schema tables, 0x28092002 deserializer."""

from __future__ import annotations

import struct

import pytest

from open_co3.v3 import wire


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


def string_table_bytes(entries: dict[int, str]) -> bytes:
    out = bytearray(varint(len(entries)))
    for sid, text in entries.items():
        raw = text.encode("utf-8")
        out += varint(sid) + varint(len(raw)) + raw
    return bytes(out)


def wrap_payload(payload: bytes) -> bytes:
    return wire.DESER_MAGIC + b"\x00" * 12 + struct.pack("<I", len(payload)) + payload


class TestVarint:
    def test_boundaries(self) -> None:
        for value in (0, 1, 127, 128, 300, 16384, 2**32):
            encoded = varint(value)
            decoded, pos = wire.read_varint(encoded + b"\x00", 0)
            assert decoded == value
            assert pos == len(encoded)

    def test_read_varint_advances_position(self) -> None:
        assert wire.read_varint(b"\x80\x01", 0) == (128, 2)


class TestStringTable:
    def test_roundtrip(self) -> None:
        entries = {1: "TextDocument", 2: "Main", 3: "PLC_PRG"}
        table = wire.parse_string_table(string_table_bytes(entries))
        assert table == entries

    def test_truncated_table_stops_cleanly(self) -> None:
        data = string_table_bytes({1: "alpha"}) + varint(2) + varint(99)
        table = wire.parse_string_table(data)
        assert table == {1: "alpha"}


class TestSchemaTable:
    def test_empty_schema_table(self) -> None:
        assert wire.parse_schema_table(varint(0), {}) == {}

    def test_one_schema(self) -> None:
        st = {5: "TestClass", 6: "Name", 7: "System.String"}
        data = varint(1) + varint(9) + varint(5) + varint(1) + varint(6) + b"\x0e"
        schemas = wire.parse_schema_table(data, st)
        assert schemas[9][0] == "TestClass"
        assert schemas[9][1] == [("Name", 0x0E, None)]


class TestDeserialize:
    def test_bool_true(self) -> None:
        assert wire.deserialize(wrap_payload(b"\x01\x01"), {}, {}) is True

    def test_bool_false(self) -> None:
        assert wire.deserialize(wrap_payload(b"\x01\x00"), {}, {}) is False

    def test_int32(self) -> None:
        payload = b"\x08" + struct.pack("<i", -12345)
        assert wire.deserialize(wrap_payload(payload), {}, {}) == -12345

    def test_string_ref(self) -> None:
        st = {4: "hello wire"}
        payload = b"\x0e" + varint(4)
        assert wire.deserialize(wrap_payload(payload), {}, st) == "hello wire"

    def test_schema_object(self) -> None:
        st = {1: "TestClass", 2: "Main"}
        schemas = {7: ("TestClass", [("Name", 0x0E, "System.String")])}
        # Field wire types come from the schema, not from the stream: payload is
        # [0x0F][schema-id][field value varints ...]
        payload = b"\x0f" + varint(7) + varint(2)
        value = wire.deserialize(wrap_payload(payload), schemas, st)
        assert value == {"_type": "TestClass", "Name": "Main"}

    def test_flat_map(self) -> None:
        st = {1: "Name", 2: "Main", 3: "Kind", 4: "program"}
        payload = b"\x42" + varint(2) + b"\x0e" + b"\x0e" + varint(1) + varint(2) + varint(3) + varint(4)
        value = wire.deserialize(wrap_payload(payload), {}, st)
        assert value == {"Name": "Main", "Kind": "program"}

    def test_bad_magic_raises(self) -> None:
        with pytest.raises(ValueError, match="magic"):
            wire.deserialize(b"\x00" * 32, {}, {})

    def test_unsupported_wire_type_raises(self) -> None:
        with pytest.raises(ValueError, match="wire type"):
            wire.deserialize(wrap_payload(b"\x7f"), {}, {})


class TestExtractTextDocument:
    def test_sp19_text_blob(self) -> None:
        node = {"TextDocument": {"TextBlobForSerialisation": "x := 1;"}}
        assert wire.extract_text_document(node) == "x := 1;"

    def test_sp14_text_lines(self) -> None:
        node = {"TextLines": [{"Text": "PROGRAM Main"}, {"Text": "END_PROGRAM"}]}
        assert wire.extract_text_document(node) == "PROGRAM Main\nEND_PROGRAM"

    def test_non_dict(self) -> None:
        assert wire.extract_text_document(None) == ""
        assert wire.extract_text_document("text") == ""
