"""Pure-stdlib Structured Text lexer with CODESYS pragma stripping."""
from __future__ import annotations

from typing import NamedTuple

_MULTI_OPS = (":=", "=>", "<>", "<=", ">=", "..")


class _Tok(NamedTuple):
    kind: str
    text: str
    start: int
    end: int


def _hash_end(code: str, i: int) -> int:
    n = len(code)
    while i < n and (code[i].isalnum() or code[i] in "_.#" or (code[i] in "-:" and code[i + 1 : i + 2].isdigit())):
        i += 1
    return i


def _quoted(code: str, i: int) -> int:
    quote, n = code[i], len(code)
    while (i := i + 1) < n:
        if code[i] == quote:
            return i + 1
        i += code[i] == "$" and i + 1 < n
    return i


def _pragma_end(code: str, i: int) -> int:
    n, depth, quote = len(code), 1, ""
    i += 1
    while i < n:
        ch = code[i]
        if quote:
            if ch == quote:
                quote = ""
            elif ch == "$" and i + 1 < n:
                i += 1
        elif ch in "'\"":
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def _lex(code: str) -> tuple[list[_Tok], str]:
    toks: list[_Tok] = []
    clean, n, i = list(code), len(code), 0

    def add(kind: str, a: int, b: int) -> None:
        toks.append(_Tok(kind, code[a:b], a, b))

    while i < n:
        ch = code[i]
        if ch.isspace():
            i += 1
        elif ch == "{":
            a = i
            i = _pragma_end(code, i)
            clean[a:i] = [c if c == "\n" else " " for c in clean[a:i]]
        elif code.startswith("//", i):
            a = i
            while i < n and code[i] not in "\r\n":
                i += 1
            clean[a:i] = [" "] * (i - a)
        elif code.startswith("(*", i):
            a, depth, i = i, 1, i + 2
            while i < n and depth:
                if code.startswith("(*", i):
                    depth, i = depth + 1, i + 2
                elif code.startswith("*)", i):
                    depth, i = depth - 1, i + 2
                else:
                    i += 1
            clean[a:i] = [c if c == "\n" else " " for c in clean[a:i]]
        elif ch in "'\"":
            a, i = i, _quoted(code, i)
            add("STR", a, i)
        elif ch.isalpha() or ch == "_":
            a = i
            while i < n and (code[i].isalnum() or code[i] == "_"):
                i += 1
            if i < n and code[i] == "#":
                i = _hash_end(code, i + 1)
                if i < n and code[i] in "'\"":
                    i = _quoted(code, i)
                add("LIT", a, i)
            else:
                add("ID", a, i)
        elif ch.isdigit():
            a = i
            while i < n and code[i].isdigit():
                i += 1
            if i < n and code[i] == "#":
                i = _hash_end(code, i + 1)
                add("LIT", a, i)
                continue
            if i + 1 < n and code[i] == "." and code[i + 1].isdigit():
                i += 2
                while i < n and code[i].isdigit():
                    i += 1
            if i < n and code[i] in "eE":
                j = i + 1 + (i + 1 < n and code[i + 1] in "+-")
                if j < n and code[j].isdigit():
                    i = j
                    while i < n and code[i].isdigit():
                        i += 1
            add("NUM", a, i)
        else:
            op = next((op for op in _MULTI_OPS if code.startswith(op, i)), ch)
            add("OP", i, i + len(op))
            i += len(op)
    toks.append(_Tok("EOF", "", n, n))
    return toks, "".join(clean)
