"""Pure-stdlib Structured Text lexer and recursive-descent AST parser; never raises."""
from __future__ import annotations

import re
from typing import Any, NamedTuple

_MULTI_OPS = (":=", "=>", "<>", "<=", ">=", "..")
_BLOCK_ENDS = frozenset({"ELSIF", "ELSE", "END_IF", "END_CASE", "END_FOR", "END_WHILE", "UNTIL"})
_NORM = {"OR_ELSE": "OR", "AND_THEN": "AND", "&": "AND"}
_PREC = {key: prec for prec, keys in enumerate((("OR", "OR_ELSE"), ("XOR",), ("AND", "AND_THEN", "&"),
    ("=", "<>", "<", "<=", ">", ">="), ("+", "-"), ("*", "/", "MOD")), 1) for key in keys}
_LVALUE = re.compile(r"^[A-Za-z_]\w*(?:\^|\.[A-Za-z0-9_]+|\[[^\[\]]*\])*$")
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
def _lex(code: str) -> tuple[list[_Tok], str]:
    toks: list[_Tok] = []
    clean, n, i = list(code), len(code), 0
    def add(kind: str, a: int, b: int) -> None:
        toks.append(_Tok(kind, code[a:b], a, b))
    while i < n:
        ch = code[i]
        if ch.isspace():
            i += 1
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
class _ParseError(Exception):
    pass
class _Parser:
    def __init__(self, toks: list[_Tok], clean: str) -> None:
        self.toks, self.clean, self.pos = toks, clean, 0
    def _tok(self, off: int = 0) -> _Tok:
        return self.toks[min(self.pos + off, len(self.toks) - 1)]
    def _advance(self) -> _Tok:
        tok = self.toks[self.pos]
        self.pos += tok.kind != "EOF"
        return tok
    def _match_text(self, text: str) -> bool:
        ok = self._tok().kind != "EOF" and self._tok().text == text
        self.pos += ok
        return ok
    def _match_kw(self, *words: str) -> str | None:
        tok = self._tok()
        ok = tok.kind == "ID" and tok.text.upper() in words
        self.pos += ok
        return tok.text.upper() if ok else None
    def _expect(self, word: str, keyword: bool = False) -> None:
        if not (self._match_kw(word) if keyword else self._match_text(word)):
            raise _ParseError(word)
    def _join(self, start: int, end: int) -> str:
        return "".join(t.text for t in self.toks[start:end])
    def _raw(self, start: int, end: int) -> str:
        return self.clean[self.toks[start].start : self.toks[end - 1].end].strip() if end > start else ""
    def _primary(self, allow_empty: bool) -> dict[str, Any]:
        tok = self._tok()
        if tok.kind in ("NUM", "STR", "LIT") or (tok.kind == "ID" and tok.text.upper() in ("TRUE", "FALSE")):
            self._advance()
            text = tok.text
            value: Any = text.upper() == "TRUE" if tok.kind == "ID" else (
                (float(text) if ("." in text or "e" in text.lower()) else int(text)) if tok.kind == "NUM" else text)
            return {"kind": "lit", "value": value}
        if tok.kind == "OP" and tok.text == "(":
            self._advance()
            expr = self._expr(allow_empty)
            self._expect(")")
            return expr
        if tok.kind == "ID":
            parts = [self._advance().text]
            while True:
                nxt = self._tok()
                if nxt.text == "^":
                    parts.append(self._advance().text)
                elif nxt.text == "." and self._tok(1).kind in ("ID", "NUM"):
                    parts.append(self._advance().text + self._advance().text)
                elif nxt.text == "[":
                    start, depth = self.pos, 0
                    while self._tok().kind != "EOF":
                        t = self._advance().text
                        depth += (t == "[") - (t == "]")
                        if depth == 0:
                            break
                    if depth:
                        raise _ParseError("]")
                    parts.append(self._join(start, self.pos))
                else:
                    break
            name = "".join(parts)
            if self._tok().text == "(":
                return {"kind": "call", "name": name, "args": self._args()}
            return {"kind": "var", "name": name}
        if allow_empty and (tok.kind == "EOF" or tok.text in (",", ")", ";", "]", ":")):
            return {"kind": "lit", "value": ""}
        raise _ParseError(tok.text)
    def _unary(self, allow_empty: bool) -> dict[str, Any]:
        if self._match_kw("NOT"):
            return {"kind": "unary", "op": "NOT", "operand": self._unary(allow_empty)}
        tok = self._tok()
        if tok.kind == "OP" and tok.text in ("-", "+"):
            self._advance()
            return {"kind": "unary", "op": tok.text, "operand": self._unary(allow_empty)}
        return self._primary(allow_empty)
    def _expr(self, allow_empty: bool = False, min_prec: int = 1) -> dict[str, Any]:
        left = self._unary(allow_empty)
        while True:
            tok = self._tok()
            key = tok.text.upper() if tok.kind == "ID" else tok.text
            prec = _PREC.get(key)
            if prec is None or prec < min_prec:
                return left
            self._advance()
            right = self._expr(allow_empty, prec + 1)
            left = {"kind": "binary", "op": _NORM.get(key, key), "left": left, "right": right}
    def _args(self) -> list[dict[str, Any]]:
        self._expect("(")
        args: list[dict[str, Any]] = []
        while self._tok().kind != "EOF" and self._tok().text != ")":
            if self._match_text(","):
                continue
            pin, direction = None, "in"
            if self._tok().kind == "ID" and self._tok(1).text in (":=", "=>"):
                pin = self._advance().text
                direction = "in" if self._advance().text == ":=" else "out"
            args.append({"pin": pin, "dir": direction, "expr": self._expr(allow_empty=True)})
            if not self._match_text(",") and self._tok().text != ")":
                raise _ParseError(")")
        self._expect(")")
        return args
    def _is_case_label(self) -> bool:
        depth = 0
        for tk in self.toks[self.pos :]:
            if tk.kind == "EOF":
                return False
            if depth == 0:
                if tk.text == ":":
                    return True
                if tk.text in (";", ":=", "=>", "(", ")", "]") or (
                    tk.kind == "ID" and tk.text.upper() in _BLOCK_ENDS
                ):
                    return False
            depth = max(0, depth + (tk.text in ("(", "[")) - (tk.text in (")", "]")))
        return False
    def _case_labels(self) -> list[str]:
        start, depth, i = self.pos, 0, self.pos
        while True:
            tk = self.toks[i]
            if tk.kind == "EOF":
                raise _ParseError(":")
            if depth == 0 and tk.text == ":":
                break
            depth = max(0, depth + (tk.text in ("(", "[")) - (tk.text in (")", "]")))
            i += 1
        labels, seg, depth = [], start, 0
        for j in range(start, i + 1):
            text = self.toks[j].text if j < i else ","
            if depth == 0 and text in (":", ","):
                if j == seg:
                    raise _ParseError("label")
                labels.append(self._join(seg, j))
                seg = j + 1
            else:
                depth = max(0, depth + (text in ("(", "[")) - (text in (")", "]")))
        self.pos = i + 1
        return labels
    def _recover(self, start: int) -> dict[str, Any]:
        if self.pos == start and self._tok().kind != "EOF":
            self.pos += 1
        depth = 0
        while self._tok().kind != "EOF":
            tok = self._tok()
            if depth == 0 and (tok.text == ";" or (tok.kind == "ID" and tok.text.upper() in _BLOCK_ENDS)):
                self.pos += tok.text == ";"
                break
            depth = max(0, depth + (tok.text in ("(", "[")) - (tok.text in (")", "]")))
            self.pos += 1
        end = self.pos - (self.pos > start and self.toks[self.pos - 1].text == ";")
        return {"kind": "raw", "text": self._raw(start, end)}
    def _body(self, stops: set[str], case_labels: bool = False) -> list[dict[str, Any]]:
        body: list[dict[str, Any]] = []
        while True:
            while self._match_text(";"):
                pass
            tok = self._tok()
            if tok.kind == "EOF" or (tok.kind == "ID" and tok.text.upper() in stops):
                return body
            if case_labels and self._is_case_label():
                return body
            start = self.pos
            try:
                stmt = self._statement()
            except _ParseError:
                stmt = self._recover(start)
            if stmt is not None:
                body.append(stmt)
            if self.pos == start:
                self.pos += 1
    def _at_end(self) -> bool:
        tok = self._tok()
        return tok.kind == "EOF" or tok.text == ";" or (tok.kind == "ID" and tok.text.upper() in _BLOCK_ENDS)
    def _simple(self, start: int) -> dict[str, Any]:
        i, depth, assign_at, call_open = start, 0, None, None
        while i < len(self.toks) and self.toks[i].kind != "EOF":
            tok = self.toks[i]
            if depth == 0:
                if tok.text == ";" or (tok.kind == "ID" and tok.text.upper() in _BLOCK_ENDS):
                    break
                if tok.text in (":=", "("):
                    assign_at, call_open = (i, None) if tok.text == ":=" else (None, i)
                    break
            depth = max(0, depth + (tok.text in ("(", "[")) - (tok.text in (")", "]")))
            i += 1
        if assign_at is not None:
            if not _LVALUE.match(self._raw(start, assign_at)):
                raise _ParseError("target")
            target, self.pos = self._join(start, assign_at), assign_at + 1
            expr = self._expr()
            if not self._at_end():
                raise _ParseError("expr")
            raw = self._raw(start, self.pos)
            self._match_text(";")
            return {"kind": "assign", "target": target, "expr": expr, "raw": raw}
        if call_open is not None:
            if not _LVALUE.match(self._raw(start, call_open)):
                raise _ParseError("call")
            name, self.pos = self._join(start, call_open), call_open
            args = self._args()
            if not self._at_end():
                raise _ParseError("call end")
            raw = self._raw(start, self.pos)
            self._match_text(";")
            return {"kind": "call", "name": name, "args": args, "raw": raw}
        raw = self._raw(start, i)
        if _LVALUE.match(raw):
            self.pos = i
            self._match_text(";")
            return {"kind": "call", "name": raw, "args": [], "raw": raw}
        raise _ParseError("statement")
    def _if(self) -> dict[str, Any]:
        self._expect("IF", True)
        cond, branches = self._expr(), []
        while True:
            self._expect("THEN", True)
            branches.append({"cond": cond, "body": self._body({"ELSIF", "ELSE", "END_IF"})})
            if not self._match_kw("ELSIF"):
                break
            cond = self._expr()
        if self._match_kw("ELSE"):
            branches.append({"cond": None, "body": self._body({"END_IF"})})
        self._expect("END_IF", True)
        self._match_text(";")
        return {"kind": "if", "branches": branches}
    def _case(self) -> dict[str, Any]:
        self._expect("CASE", True)
        selector = self._expr()
        self._expect("OF", True)
        arms: list[dict[str, Any]] = []
        while True:
            while self._match_text(";"):
                pass
            tok = self._tok()
            if tok.kind == "EOF" or (tok.kind == "ID" and tok.text.upper() in ("ELSE", "END_CASE")):
                break
            labels = self._case_labels()
            arms.append({"labels": labels, "body": self._body({"ELSE", "END_CASE"}, True)})
        else_body = self._body({"END_CASE"}) if self._match_kw("ELSE") else []
        self._expect("END_CASE", True)
        self._match_text(";")
        return {"kind": "case", "selector": selector, "arms": arms, "else_body": else_body}
    def _for(self) -> dict[str, Any]:
        self._expect("FOR", True)
        start_var = self.pos
        while self._tok().text != ":=":
            if self._tok().kind == "EOF" or self._tok().text in (";", "("):
                raise _ParseError("for var")
            self._advance()
        if not _LVALUE.match(self._raw(start_var, self.pos)):
            raise _ParseError("for var")
        var, self.pos = self._join(start_var, self.pos), self.pos
        self._expect(":=")
        start = self._expr()
        self._expect("TO", True)
        end = self._expr()
        step = self._expr() if self._match_kw("BY") else None
        self._expect("DO", True)
        body = self._body({"END_FOR"})
        self._expect("END_FOR", True)
        self._match_text(";")
        return {"kind": "for", "var": var, "start": start, "end": end, "step": step, "body": body}
    def _while(self) -> dict[str, Any]:
        self._expect("WHILE", True)
        cond = self._expr()
        self._expect("DO", True)
        body = self._body({"END_WHILE"})
        self._expect("END_WHILE", True)
        self._match_text(";")
        return {"kind": "while", "cond": cond, "body": body}
    def _statement(self) -> dict[str, Any]:
        start, tok = self.pos, self._tok()
        kw = tok.text.upper() if tok.kind == "ID" else ""
        if kw in ("IF", "CASE", "FOR", "WHILE"):
            return getattr(self, "_" + kw.lower())()
        if kw in ("RETURN", "EXIT"):
            self._advance()
            if not self._at_end():
                raise _ParseError(kw)
            self._match_text(";")
            return {"kind": kw.lower()}
        return self._simple(start)
def parse_st(code: str) -> list[dict[str, Any]]:
    """Parse ST source into a list of statement AST dicts; never raises."""
    try:
        toks, clean = _lex(code)
        return _Parser(toks, clean)._body(set())
    except Exception:
        return [{"kind": "raw", "text": code.strip()}] if code.strip() else []
