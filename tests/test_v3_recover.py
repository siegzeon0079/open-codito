"""SP13-downgrade string-table recovery tests (advisory, opt-in ``--recover-strings``)."""

from __future__ import annotations

import io
import pathlib
import struct
import zipfile

from open_co3.cli.main import main
from open_co3.v3 import guids
from open_co3.v3.recover import classify_fragment, string_table_fragments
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
    payload = b"\x42" + value_bytes
    return b"\x02\x20\x09\x28" + b"\x00" * 12 + struct.pack("<I", len(payload)) + payload


class StringPool:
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


def map_of_strs(pool: StringPool, mapping: dict[str, str]) -> bytes:
    out = bytearray(varint(len(mapping))) + b"\x0e" + b"\x0e"
    for k, v in mapping.items():
        out += varint(pool.sid(k)) + varint(pool.sid(v))
    return bytes(out)


def map_of_maps(pool: StringPool, mapping: dict[str, bytes]) -> bytes:
    out = bytearray(varint(len(mapping))) + b"\x0e" + b"\x42"
    for k, v in mapping.items():
        out += varint(pool.sid(k)) + v
    return bytes(out)


def build_downgraded_zip() -> bytes:
    """Synthetic SP13-downgraded project: blank text docs, live string table."""
    pool = StringPool()
    # Fragments left behind by the downgrader (plus noise entries)
    pool.sid("Main")
    pool.sid("xStart := TRUE;")
    pool.sid("VAR_GLOBAL")
    pool.sid("System.Collections.ArrayList")
    pou_guid = "11111111-2222-3333-4444-555555555555"
    blank_doc = map_of_strs(pool, {})  # TextDocument without any text
    blobs = {
        pou_guid + ".meta": wrap_payload(
            map_of_strs(pool, {"Name": "Main", "TypeGuid": guids.V3_TYPE_POU, "ParentGuid": ""})
        ),
        pou_guid + ".object": wrap_payload(
            map_of_maps(
                pool,
                {"Interface": map_of_maps(pool, {"TextDocument": blank_doc}),
                 "Implementation": map_of_maps(pool, {"TextDocument": blank_doc})},
            )
        ),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("__shared_data_storage_string_table__.auxiliary", pool.table_bytes())
        zf.writestr("__shared_data_storage_schema_table__.auxiliary", varint(0))
        for name, blob in blobs.items():
            zf.writestr(name, blob)
    return buf.getvalue()


class TestClassify:
    def test_kinds(self) -> None:
        assert classify_fragment("PROGRAM Main") == "declaration"
        assert classify_fragment("VAR_INPUT") == "declaration"
        assert classify_fragment("xStart := TRUE;") == "st_fragment"
        assert classify_fragment("counter := counter + 1;") == "st_fragment"
        assert classify_fragment("Main") == "identifier"
        assert classify_fragment("") == ""
        assert classify_fragment("<html>markup</html>") == ""
        assert classify_fragment("line1\nline2") == ""
        assert classify_fragment("6f9dac99-8de1-4efc-8465-68ac443b7d08") == ""

    def test_string_table_fragments_sorted(self) -> None:
        frags = string_table_fragments({5: "xStart := TRUE;", 3: "Main", 7: "PROGRAM Main"})
        assert [f["sid"] for f in frags["identifier"]] == [3]
        assert [f["sid"] for f in frags["st_fragment"]] == [5]
        assert [f["sid"] for f in frags["declaration"]] == [7]


class TestRecovery:
    def test_recovery_is_advisory_and_never_overwrites(self) -> None:
        data = build_downgraded_zip()
        summary = parse_v3_zip_project(data, "Synthetic.project", recover_strings=True)
        pou = summary.pous[0]
        assert pou.name == "Main"
        assert pou.raw_decl == ""  # never fabricated
        assert pou.st_code == ""  # never fabricated
        assert any("[recovery] POU 'Main'" in w for w in summary.warnings)
        rec = summary.meta["recovered_strings"]
        assert rec["blank_pous"] == ["Main"]
        assert rec["st_fragments"] == 1
        assert rec["samples"] == ["xStart := TRUE;"]
        assert rec["pou_hits"]["Main"]["identifier_sid"] == 10

    def test_recovery_off_by_default(self) -> None:
        summary = parse_v3_zip_project(build_downgraded_zip(), "Synthetic.project")
        assert "recovered_strings" not in summary.meta
        assert summary.warnings == []

    def test_cli_flag(self, tmp_path: pathlib.Path, capsys) -> None:
        fp = tmp_path / "Synthetic.project"
        fp.write_bytes(build_downgraded_zip())
        rc = main(["open-co3", "--recover-strings", str(fp)])
        out = capsys.readouterr().out
        assert rc == 0
        assert "[recovery] POU 'Main'" in out
