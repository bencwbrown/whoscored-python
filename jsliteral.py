"""Tolerant parser for JavaScript object/array literals as embedded in WhoScored pages.

Handles: unquoted keys, single/double-quoted strings with escapes, numbers,
true/false/null/undefined, nested arrays/objects, trailing commas, elided
array elements (``[1,,2]`` -> ``[1, None, 2]``), and ``new Date(...)`` (kept as
a string).  Anything else raises ``JSParseError``.
"""
from __future__ import annotations

import re

__all__ = ["parse", "extract_after", "page_params", "page_var", "JSParseError", "JSRef"]


class JSParseError(ValueError):
    pass


class JSRef(str):
    """A bare identifier used as a value (reference to another JS variable)."""


_NUM = re.compile(r"-?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?")
_IDENT = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
_WS = re.compile(r"(?:\s|//[^\n]*|/\*.*?\*/)*", re.S)


class _P:
    def __init__(self, s: str, pos: int = 0):
        self.s = s
        self.i = pos

    def ws(self):
        self.i = _WS.match(self.s, self.i).end()

    def peek(self):
        self.ws()
        return self.s[self.i] if self.i < len(self.s) else ""

    def err(self, msg):
        raise JSParseError(f"{msg} at {self.i}: {self.s[self.i:self.i+40]!r}")

    def value(self):
        v = self._value()
        # postfix indexing: expr[0][2]
        while True:
            save = self.i
            if self.peek() == "[":
                self.i += 1
                self.ws()
                m = _NUM.match(self.s, self.i)
                if m:
                    self.i = m.end()
                    if self.peek() == "]":
                        self.i += 1
                        try:
                            v = v[int(m.group(0))]
                        except Exception:
                            v = JSRef(f"index({m.group(0)})")
                        continue
                self.i = save
            return v

    def _value(self):
        c = self.peek()
        if c == "{":
            return self.obj()
        if c == "[":
            return self.arr()
        if c in "'\"":
            return self.string()
        if c == "-" or c == "." or c.isdigit():
            m = _NUM.match(self.s, self.i)
            if not m:
                self.err("bad number")
            self.i = m.end()
            t = m.group(0)
            return float(t) if any(x in t for x in ".eE") else int(t)
        m = _IDENT.match(self.s, self.i)
        if m:
            w = m.group(0)
            self.i = m.end()
            if w == "true":
                return True
            if w == "false":
                return False
            if w in ("null", "undefined", "NaN"):
                return None
            if w == "JSON":
                # JSON.parse('<json string>')
                self.ws()
                if not self.s.startswith(".parse", self.i):
                    self.err("expected .parse")
                self.i += len(".parse")
                self.ws()
                if self.s[self.i] != "(":
                    self.err("expected (")
                self.i += 1
                self.ws()
                inner = self.string()
                self.ws()
                if self.s[self.i] != ")":
                    self.err("expected )")
                self.i += 1
                import json as _json
                return _json.loads(inner)
            if w == "new":
                # new Date(...) etc: capture the call text verbatim
                self.ws()
                m2 = _IDENT.match(self.s, self.i)
                if not m2:
                    self.err("bad new")
                self.i = m2.end()
                self.ws()
                if self.s[self.i] != "(":
                    self.err("expected (")
                depth, j = 0, self.i
                while j < len(self.s):
                    ch = self.s[j]
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                txt = self.s[self.i + 1:j]
                self.i = j + 1
                return f"new {m2.group(0)}({txt})"
            return JSRef(w)
        self.err("unexpected char")

    def string(self):
        q = self.s[self.i]
        i = self.i + 1
        out = []
        while True:
            if i >= len(self.s):
                self.err("unterminated string")
            ch = self.s[i]
            if ch == q:
                break
            if ch == "\\":
                nxt = self.s[i + 1]
                if nxt == "u":
                    out.append(chr(int(self.s[i + 2:i + 6], 16)))
                    i += 6
                    continue
                if nxt == "x":
                    out.append(chr(int(self.s[i + 2:i + 4], 16)))
                    i += 4
                    continue
                out.append({"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "/": "/"}.get(nxt, nxt))
                i += 2
                continue
            out.append(ch)
            i += 1
        self.i = i + 1
        return "".join(out)

    def arr(self):
        self.i += 1
        out = []
        while True:
            c = self.peek()
            if c == "]":
                self.i += 1
                return out
            if c == ",":
                self.i += 1
                out.append(None)  # elided element
                if self.peek() == "]":
                    out.pop()  # trailing comma, not an elision
                continue
            out.append(self.value())
            c = self.peek()
            if c == ",":
                self.i += 1
                if self.peek() == "]":
                    self.i += 1
                    return out
            elif c == "]":
                self.i += 1
                return out
            else:
                self.err("expected , or ]")

    def obj(self):
        self.i += 1
        out = {}
        while True:
            c = self.peek()
            if c == "}":
                self.i += 1
                return out
            if c in "'\"":
                k = self.string()
            else:
                m = _IDENT.match(self.s, self.i)
                if not m:
                    m = _NUM.match(self.s, self.i)
                if not m:
                    self.err("bad key")
                k = m.group(0)
                self.i = m.end()
            if self.peek() != ":":
                self.err("expected :")
            self.i += 1
            out[k] = self.value()
            c = self.peek()
            if c == ",":
                self.i += 1
            elif c == "}":
                self.i += 1
                return out
            else:
                self.err("expected , or }")


def parse(text: str, pos: int = 0):
    """Parse one JS value starting at ``pos``. Returns (value, end_pos)."""
    p = _P(text, pos)
    v = p.value()
    return v, p.i


def extract_after(text: str, marker: str, occurrence: int = 0):
    """Find ``marker`` in ``text`` and parse the JS value that follows it
    (skipping whitespace and an optional ``=`` or ``:``)."""
    start = -1
    for _ in range(occurrence + 1):
        start = text.find(marker, start + 1)
        if start < 0:
            raise JSParseError(f"marker {marker!r} not found")
    i = start + len(marker)
    while i < len(text) and text[i] in " \t\r\n=:":
        i += 1
    v, _ = parse(text, i)
    return v


_PARAMS_RE = re.compile(r"require\.config\.params\[\s*['\"](\w+)['\"]\s*\]\s*=")


def page_params(html: str) -> dict:
    """Return every ``require.config.params['<name>'] = {...}`` block in a
    WhoScored page as ``{name: value}``.  Blocks that fail to parse are
    reported as ``{"__error__": message}`` rather than raising."""
    out = {}
    for m in _PARAMS_RE.finditer(html):
        name = m.group(1)
        try:
            v, _ = parse(html, m.end())
        except JSParseError as ex:  # pragma: no cover - defensive
            v = {"__error__": str(ex)}
        if isinstance(v, dict):
            for k, val in list(v.items()):
                if isinstance(val, JSRef):
                    try:
                        v[k] = page_var(html, str(val))
                    except JSParseError:
                        pass
        if name in out and isinstance(out[name], dict) and isinstance(v, dict):
            out[name].update(v)
        else:
            out[name] = v
    return out


def page_var(html: str, name: str):
    """Parse ``var <name> = <value>`` from a page."""
    return extract_after(html, f"var {name}")
