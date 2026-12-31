"""Focused tests for the pure-stdlib ST lexer and recursive-descent parser."""

from __future__ import annotations

import json

from open_co3.st import parse_st


def _v(name: str) -> dict[str, object]:
    return {"kind": "var", "name": name}


def _lit(value: object) -> dict[str, object]:
    return {"kind": "lit", "value": value}


def _b(op: str, left: dict[str, object], right: dict[str, object]) -> dict[str, object]:
    return {"kind": "binary", "op": op, "left": left, "right": right}


def _u(op: str, operand: dict[str, object]) -> dict[str, object]:
    return {"kind": "unary", "op": op, "operand": operand}


def test_assignments_and_literals() -> None:
    stmts = parse_st(
        "a := 1; b.c[2]^ := 1.5 + 16#FF; Out[0].1 := T#2S;"
        " t := TIME#100ms; k := INT#5; bits := 2#1010; s := 'hello';"
    )
    assert [s["kind"] for s in stmts] == ["assign"] * 7
    assert [s["target"] for s in stmts] == ["a", "b.c[2]^", "Out[0].1", "t", "k", "bits", "s"]
    assert stmts[0]["expr"] == _lit(1)
    assert stmts[1]["expr"] == _b("+", _lit(1.5), _lit("16#FF"))
    assert [s["expr"] for s in stmts[2:]] == [
        _lit("T#2S"),
        _lit("TIME#100ms"),
        _lit("INT#5"),
        _lit("2#1010"),
        _lit("'hello'"),
    ]
    assert all(isinstance(s["raw"], str) and s["raw"] for s in stmts)


def test_expression_precedence() -> None:
    assert parse_st("r := a OR b AND c;")[0]["expr"] == _b("OR", _v("a"), _b("AND", _v("b"), _v("c")))
    assert parse_st("r := NOT a = b;")[0]["expr"] == _b("=", _u("NOT", _v("a")), _v("b"))
    arith = _b(
        "-",
        _b("+", _lit(1), _b("*", _lit(2), _lit(3))),
        _b("MOD", _b("/", _lit(4), _lit(2)), _lit(2)),
    )
    assert parse_st("r := 1 + 2 * 3 - 4 / 2 MOD 2;")[0]["expr"] == arith
    assert parse_st("r := a - b - c;")[0]["expr"] == _b("-", _b("-", _v("a"), _v("b")), _v("c"))
    assert parse_st("r := a OR b XOR c AND d;")[0]["expr"] == _b(
        "OR", _v("a"), _b("XOR", _v("b"), _b("AND", _v("c"), _v("d")))
    )
    assert parse_st("r := -a * 2;")[0]["expr"] == _b("*", _u("-", _v("a")), _lit(2))


def test_fb_calls_and_chains() -> None:
    stmts = parse_st(
        "tonTimer(IN := xStart, PT := T#2S); fb(IN := a, Q => y); foo(1, 2, 3);"
        " val := ADR(x); res := a.b(1, flag := TRUE); SUPER^.m(x);"
        " ptr := arr[i].field; deref := ptr^; Config;"
    )
    assert [s["kind"] for s in stmts] == [
        "call", "call", "call", "assign", "assign", "call", "assign", "assign", "call"
    ]
    assert stmts[0]["name"] == "tonTimer"
    assert stmts[0]["args"] == [
        {"pin": "IN", "dir": "in", "expr": _v("xStart")},
        {"pin": "PT", "dir": "in", "expr": _lit("T#2S")},
    ]
    assert stmts[1]["name"] == "fb"
    assert stmts[1]["args"] == [
        {"pin": "IN", "dir": "in", "expr": _v("a")},
        {"pin": "Q", "dir": "out", "expr": _v("y")},
    ]
    assert stmts[2]["name"] == "foo"
    assert [(a["pin"], a["dir"], a["expr"]) for a in stmts[2]["args"]] == [
        (None, "in", _lit(1)),
        (None, "in", _lit(2)),
        (None, "in", _lit(3)),
    ]
    assert stmts[3]["expr"] == {
        "kind": "call",
        "name": "ADR",
        "args": [{"pin": None, "dir": "in", "expr": _v("x")}],
    }
    method = stmts[4]["expr"]
    assert method["kind"] == "call" and method["name"] == "a.b"
    assert method["args"] == [
        {"pin": None, "dir": "in", "expr": _lit(1)},
        {"pin": "flag", "dir": "in", "expr": _lit(True)},
    ]
    assert stmts[5]["name"] == "SUPER^.m"
    assert stmts[5]["args"][0]["expr"] == _v("x")
    assert stmts[6]["expr"] == _v("arr[i].field")
    assert stmts[7]["expr"] == _v("ptr^")
    assert stmts[8]["name"] == "Config" and stmts[8]["args"] == []
    assert all(isinstance(s["raw"], str) and s["raw"] for s in stmts)


def test_if_elsif_else_nested() -> None:
    stmts = parse_st(
        "IF x THEN y := 1;"
        " ELSIF z THEN IF q THEN y := 2; ELSE y := 3; END_IF;"
        " ELSE y := 4; END_IF"
    )
    assert len(stmts) == 1 and stmts[0]["kind"] == "if"
    branches = stmts[0]["branches"]
    assert [b["cond"] for b in branches] == [_v("x"), _v("z"), None]
    assert branches[0]["body"][0]["kind"] == "assign"
    nested = branches[1]["body"][0]
    assert nested["kind"] == "if"
    assert [b["cond"] for b in nested["branches"]] == [_v("q"), None]
    assert nested["branches"][0]["body"][0]["expr"] == _lit(2)
    assert nested["branches"][1]["body"][0]["expr"] == _lit(3)
    assert branches[2]["body"][0]["expr"] == _lit(4)


def test_case_labels_ranges_and_else() -> None:
    stmts = parse_st(
        "CASE state OF"
        " 0: x := 1;"
        " 1, 2: x := 2;"
        " 10..20: x := 3;"
        " E_State.Init: x := 4;"
        " E_State.Stop, E_State.Run: x := 5;"
        " ELSE x := 6;"
        " END_CASE"
    )
    assert len(stmts) == 1 and stmts[0]["kind"] == "case"
    case_stmt = stmts[0]
    assert case_stmt["selector"] == _v("state")
    arms = case_stmt["arms"]
    assert [a["labels"] for a in arms] == [
        ["0"],
        ["1", "2"],
        ["10..20"],
        ["E_State.Init"],
        ["E_State.Stop", "E_State.Run"],
    ]
    assert [a["body"][0]["expr"] for a in arms] == [_lit(i) for i in range(1, 6)]
    assert len(case_stmt["else_body"]) == 1
    assert case_stmt["else_body"][0]["expr"] == _lit(6)


def test_for_while_exit_return() -> None:
    stmts = parse_st(
        "FOR i := 1 TO 10 BY 2 DO IF i = 5 THEN EXIT; END_IF; total := total + i; END_FOR "
        "FOR j := 1 TO 3 DO j := j; END_FOR; "
        "WHILE running DO running := FALSE; RETURN; END_WHILE; RETURN;"
    )
    assert [s["kind"] for s in stmts] == ["for", "for", "while", "return"]
    loop = stmts[0]
    assert loop["var"] == "i"
    assert (loop["start"], loop["end"], loop["step"]) == (_lit(1), _lit(10), _lit(2))
    assert loop["body"][0]["kind"] == "if"
    assert loop["body"][0]["branches"][0]["body"] == [{"kind": "exit"}]
    assert loop["body"][1]["kind"] == "assign"
    assert stmts[1]["var"] == "j" and stmts[1]["step"] is None
    while_stmt = stmts[2]
    assert while_stmt["cond"] == _v("running")
    assert [s["kind"] for s in while_stmt["body"]] == ["assign", "return"]
    assert stmts[3] == {"kind": "return"}


def test_comments_are_stripped() -> None:
    stmts = parse_st(
        "// line comment with := and IF\n"
        "x := 1; (* block comment\n spanning lines with ; and END_IF *)\n"
        "y := (* inline *) x + 2; // trailing\n"
        "z := '(* not a comment *)';"
    )
    assert [s["target"] for s in stmts] == ["x", "y", "z"]
    assert stmts[0]["raw"] == "x := 1"
    assert "(*" not in stmts[1]["raw"] and "//" not in stmts[1]["raw"]
    assert stmts[1]["expr"] == _b("+", _v("x"), _lit(2))
    assert stmts[2]["expr"] == _lit("'(* not a comment *)'")


def test_malformed_input_returns_raw_without_raising() -> None:
    cases = [
        ("this is not valid ST;", "this is not valid ST"),
        ("x := ;", "x :="),
        ("x := @ + 1;", "x := @ + 1"),
        ("IF x", "IF x"),
    ]
    for code, expected_raw in cases:
        result = parse_st(code)
        assert result == [{"kind": "raw", "text": expected_raw}]
        json.dumps(result)
    nested = parse_st("IF x THEN ??? END_IF")
    assert nested[0]["kind"] == "if"
    assert nested[0]["branches"][0]["body"] == [{"kind": "raw", "text": "???"}]
    for code in (
        "",
        "(* unterminated",
        "'unterminated",
        "CASE x OF bad END_CASE",
        "FOR ; DO END_FOR",
        "a := b + ;",
        "@@@;",
        "WHILE x DO y := ; END_WHILE",
    ):
        result = parse_st(code)
        assert isinstance(result, list)
        assert all(isinstance(stmt, dict) and "kind" in stmt for stmt in result)
        json.dumps(result)
