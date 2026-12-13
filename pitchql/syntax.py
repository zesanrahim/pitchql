"""Parser: query text -> abstract syntax (docs/semantics.md 3.1, concrete syntax 3.2).

Accepted on top of 3.2, because the team's drafts already use them (listed in
docs/interpreter.md so 3.2 can adopt or reject them):
  * `INCLUDE path;` to load a library file
  * step kinds besides events: `p : player(test)`, `s : possession(test)`, and a
    step whose type is a STATE definition (`r : forward_run(p)`), which binds an interval
  * a step's closing `;` may be left out before WHERE / RETURN (P01 does this)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional, Tuple


class SyntaxErr(Exception):
    pass


# ---------------- tokens ----------------

KEYWORDS = {"PATTERN", "ON", "WITHIN", "POSSESSION", "FOR", "IN", "WHERE", "RETURN", "AFTER",
            "BEFORE", "AND", "OR", "NOT", "EXISTS", "ALL", "BETWEEN", "DEFINE", "AS", "STATE",
            "BRIDGE", "OF", "INCLUDE", "ZONE"}
UNITS = {"m": ("m", 1.0), "s": ("s", 1.0), "min": ("s", 60.0), "deg": ("deg", 1.0), "m/s": ("m/s", 1.0)}
TOKEN = re.compile(r"""
    (?P<ws>\s+|--[^\n]*)
  | (?P<num>\d+(?:\.\d+)?(?:(?:\s*m/s)|min|deg|m|s)?(?![A-Za-z0-9_]))
  | (?P<id>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op><=|>=|!=|\.\.|[<>=+\-*/(){},;:.@|])
""", re.X)


@dataclass
class Tok:
    kind: str   # num | id | kw | op | eof
    text: str
    line: int
    value: Any = None


def tokenize(src: str) -> List[Tok]:
    out, pos, line = [], 0, 1
    while pos < len(src):
        m = TOKEN.match(src, pos)
        if not m:
            raise SyntaxErr(f"line {line}: unexpected character {src[pos]!r}")
        text = m.group()
        if m.lastgroup == "num":
            n = re.match(r"\d+(?:\.\d+)?", text).group()
            unit = text[len(n):].strip()
            u, f = UNITS[unit] if unit else ("", 1.0)
            out.append(Tok("num", text, line, (float(n) * f, u)))
        elif m.lastgroup == "id":
            out.append(Tok("kw" if text in KEYWORDS else "id", text, line))
        elif m.lastgroup == "op":
            out.append(Tok("op", text, line))
        line += text.count("\n")
        pos = m.end()
    out.append(Tok("eof", "", line))
    return out


# ---------------- abstract syntax (3.1) ----------------

@dataclass
class Num:
    value: float
    unit: str            # "" (Number) | m | s | m/s | deg
    line: int = 0


@dataclass
class Name:
    id: str
    line: int = 0


@dataclass
class Attr:
    obj: Any
    name: str
    line: int = 0


@dataclass
class ZoneRef:
    name: str
    role: str            # US | OPP | or a side variable
    line: int = 0


@dataclass
class Call:
    fn: str
    args: List[Any]
    line: int = 0


@dataclass
class Of:                # `measure OF set`, an aggregate's argument
    measure: Any
    set: Any
    line: int = 0


@dataclass
class Filter:            # `set WHERE truth`
    set: Any
    cond: Any
    line: int = 0


@dataclass
class SetLit:
    items: List[Any]
    line: int = 0


@dataclass
class Bin:               # + - * /
    op: str
    left: Any
    right: Any
    line: int = 0


@dataclass
class Abs:               # |e|
    expr: Any
    line: int = 0


@dataclass
class Cmp:               # = != < <= > >=
    op: str
    left: Any
    right: Any
    line: int = 0


@dataclass
class In:
    left: Any
    right: Any
    negated: bool = False
    line: int = 0


@dataclass
class And:
    left: Any
    right: Any
    line: int = 0


@dataclass
class Or:
    left: Any
    right: Any
    line: int = 0


@dataclass
class Not:
    expr: Any
    line: int = 0


@dataclass
class Quant:             # EXISTS / ALL var IN set WHERE cond  (D-051)
    kind: str
    var: str
    set: Any
    cond: Any
    line: int = 0


@dataclass
class Absent:            # NOT EXISTS var : type(test) BETWEEN a AND b  (D-050)
    var: str
    type: str
    args: List[Any]
    test: Any
    frm: Any
    to: Any
    line: int = 0


@dataclass
class Step:
    name: str
    type: str
    args: List[Any]      # positional arguments (state steps: `forward_run(p)`)
    test: Any            # Truth or None
    min: int = 1
    repeated: bool = False
    after: Any = None
    before: Any = None
    line: int = 0


@dataclass
class Result:
    kind: str            # clip | instant | steps
    args: List[Any]


@dataclass
class Pattern:
    name: str
    match_var: str
    within_possession: bool
    sides: Optional[Tuple[str, List[str]]]
    steps: List[Step]
    where: Any
    result: Result
    line: int = 0


@dataclass
class Define:
    name: str
    params: List[str]
    body: Any
    state: bool = False
    min_len: Any = None
    bridge: Any = None
    line: int = 0


@dataclass
class ZoneDef:           # ZONE name AS condition on x and y  (1.9, D-068)
    name: str
    cond: Any
    line: int = 0


@dataclass
class Program:
    defines: List[Define] = field(default_factory=list)
    patterns: List[Pattern] = field(default_factory=list)
    includes: List[str] = field(default_factory=list)
    zones: List[ZoneDef] = field(default_factory=list)


# ---------------- parser ----------------

class Parser:
    def __init__(self, src: str):
        self.toks = tokenize(src)
        self.i = 0

    # helpers
    @property
    def tok(self) -> Tok:
        return self.toks[self.i]

    def peek(self, k=1) -> Tok:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def at(self, text: str) -> bool:
        return self.tok.kind in ("kw", "op") and self.tok.text == text

    def take(self, text: str = None, kind: str = None) -> Tok:
        t = self.tok
        if (text is not None and not (t.kind in ("kw", "op", "id") and t.text == text)) or \
           (kind is not None and t.kind != kind):
            want = text or kind
            raise SyntaxErr(f"line {t.line}: expected {want!r}, found {t.text or 'end of file'!r}")
        self.i += 1
        return t

    def opt(self, text: str) -> bool:
        if self.at(text) or (self.tok.kind == "id" and self.tok.text == text):
            self.i += 1
            return True
        return False

    def more(self, close: str) -> bool:
        """Take a comma between list items; one just before `close` is an error."""
        if not self.opt(","):
            return False
        if self.at(close):
            raise SyntaxErr(f"line {self.tok.line}: a comma before {close!r}")
        return True

    def ident(self) -> str:
        return self.take(kind="id").text

    # program
    def program(self) -> Program:
        prog = Program()
        while self.tok.kind != "eof":
            if self.at("DEFINE"):
                prog.defines.append(self.define())
            elif self.at("PATTERN"):
                prog.patterns.append(self.pattern())
            elif self.at("ZONE"):
                line = self.take("ZONE").line
                name = self.ident()
                self.take("AS")
                prog.zones.append(ZoneDef(name, self.expr(), line))
                self.take(";")
            elif self.at("INCLUDE"):
                self.take("INCLUDE")
                path = []
                while not self.at(";"):
                    path.append(self.tok.text)
                    self.i += 1
                self.take(";")
                prog.includes.append("".join(path))
            else:
                t = self.tok
                raise SyntaxErr(f"line {t.line}: expected PATTERN, DEFINE, ZONE or INCLUDE, found {t.text!r}")
        return prog

    def define(self) -> Define:
        line = self.take("DEFINE").line
        name = self.ident()
        self.take("(")
        params = []
        while not self.at(")"):
            params.append(self.ident())
            if not self.more(")"):
                break
        self.take(")")
        self.take("AS")
        if self.opt("STATE"):
            body = self.expr()
            self.take("FOR")
            self.take(">=")
            min_len = self.additive()
            bridge = self.additive() if self.opt("BRIDGE") else None
            self.take(";")
            return Define(name, params, body, True, min_len, bridge, line)
        body = self.arg()
        self.take(";")
        return Define(name, params, body, line=line)

    def pattern(self) -> Pattern:
        line = self.take("PATTERN").line
        name = self.ident()
        self.take("ON")
        self.take("match")
        mvar = self.ident()
        within = False
        sides = None
        if self.opt("WITHIN"):
            self.take("POSSESSION")
            within = True
        if self.opt("FOR"):
            var = self.ident()
            self.take("IN")
            self.take("{")
            zs = [self.ident()]
            while self.opt(","):
                zs.append(self.ident())
            self.take("}")
            sides = (var, zs)
        self.take(":")
        steps = []
        while self.tok.kind == "id" and self.peek().text == ":":
            steps.append(self.step())
        if not steps:
            raise SyntaxErr(f"line {self.tok.line}: a pattern needs at least one step")
        where = self.expr() if self.opt("WHERE") else None
        self.take("RETURN")
        result = self.result()
        self.take(";")
        return Pattern(name, mvar, within, sides, steps, where, result, line)

    def step(self) -> Step:
        t = self.tok
        name = self.ident()
        self.take(":")
        typ = self.ident()
        self.take("(")
        items = []
        while not self.at(")"):
            items.append(self.expr())
            if not self.more(")"):
                break
        self.take(")")
        args = [x for x in items if isinstance(x, Name)]          # bare names: state-step arguments
        tests = [x for x in items if not isinstance(x, Name)]
        test = None
        for x in tests:
            test = x if test is None else And(test, x, x_line(x))
        st = Step(name, typ, args, test, line=t.line)
        if self.opt("+"):
            st.min, st.repeated = 1, True
        elif self.opt("*"):
            st.min, st.repeated = 0, True
        elif self.at("{") and self.peek().kind == "num":
            self.take("{")
            n = self.take(kind="num")
            if n.value[1]:
                raise SyntaxErr(f"line {n.line}: a repeat count has no unit")
            if n.value[0] != int(n.value[0]):
                raise SyntaxErr(f"line {n.line}: a repeat count is a whole number")
            self.take(",")
            if not self.at("}"):
                raise SyntaxErr(f"line {n.line}: only {{n,}} is allowed, no maximum (D-049)")
            self.take("}")
            st.min, st.repeated = int(n.value[0]), True
        while self.at("AFTER") or self.at("BEFORE"):
            which = self.take().text
            if getattr(st, which.lower()) is not None:
                raise SyntaxErr(f"line {self.tok.line}: step {name!r} has two {which}")
            val = self.additive()
            setattr(st, which.lower(), val)
        if not self.opt(";") and not (self.at("WHERE") or self.at("RETURN")):
            raise SyntaxErr(f"line {self.tok.line}: expected ';' after step {name!r}")
        return st

    def result(self) -> Result:
        if self.tok.text in ("clip", "instant") and self.peek().text == "(":
            kind = self.ident()
            self.take("(")
            args = [self.additive()]
            while self.opt(","):
                args.append(self.additive())
            self.take(")")
            if kind == "clip" and len(args) != 2 or kind == "instant" and len(args) != 1:
                raise SyntaxErr(f"line {self.tok.line}: {kind} takes {2 if kind == 'clip' else 1} argument(s)")
            return Result(kind, args)
        names = [self.ident()]
        while self.opt(","):
            names.append(self.ident())
        return Result("steps", names)

    # expressions
    def expr(self):
        left = self.conj()
        while self.at("OR"):
            line = self.take().line
            left = Or(left, self.conj(), line)
        return left

    def conj(self):
        left = self.neg()
        while self.at("AND"):
            line = self.take().line
            left = And(left, self.neg(), line)
        return left

    def neg(self):
        if self.at("NOT") and self.peek().text == "EXISTS" and self.peek(3).text == ":":
            return self.absent()
        if self.at("NOT"):
            line = self.take().line
            return Not(self.neg(), line)
        return self.comparison()

    def absent(self):
        line = self.take("NOT").line
        self.take("EXISTS")
        var = self.ident()
        self.take(":")
        typ = self.ident()
        self.take("(")
        items = []
        while not self.at(")"):
            items.append(self.expr())
            if not self.more(")"):
                break
        self.take(")")
        test = None
        for x in items:
            test = x if test is None else And(test, x)
        self.take("BETWEEN")
        frm = self.additive()
        self.take("AND")
        to = self.additive()
        return Absent(var, typ, [], test, frm, to, line)

    def comparison(self):
        left = self.additive()
        t = self.tok
        if t.kind == "op" and t.text in ("=", "!=", "<", "<=", ">", ">="):
            self.i += 1
            return Cmp(t.text, left, self.additive(), t.line)
        if self.at("IN"):
            self.i += 1
            return In(left, self.additive(), False, t.line)
        if self.at("NOT") and self.peek().text == "IN":
            self.i += 2
            return In(left, self.additive(), True, t.line)
        return left

    def additive(self):
        left = self.term()
        while self.tok.kind == "op" and self.tok.text in ("+", "-") and not self._repeat_marker():
            t = self.take()
            left = Bin(t.text, left, self.term(), t.line)
        return left

    def _repeat_marker(self) -> bool:
        # `pressure(team = US)+ AFTER ...` : a `+` followed by AFTER/BEFORE/;/WHERE ends the step
        nxt = self.peek()
        return self.tok.text == "+" and (nxt.text in (";", "AFTER", "BEFORE", "WHERE", "RETURN"))

    def term(self):
        left = self.unary()
        while self.tok.kind == "op" and self.tok.text in ("*", "/") and not \
                (self.tok.text == "*" and self.peek().text in (";", "AFTER", "BEFORE", "WHERE", "RETURN")):
            t = self.take()
            left = Bin(t.text, left, self.unary(), t.line)
        return left

    def unary(self):
        if self.at("-"):
            t = self.take()
            e = self.unary()
            if isinstance(e, Num):
                return Num(-e.value, e.unit, t.line)
            return Bin("*", Num(-1.0, "", t.line), e, t.line)
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while True:
            if self.at(".") and self.peek().kind == "id":
                self.take(".")
                t = self.take(kind="id")
                e = Attr(e, t.text, t.line)
            elif self.at("@"):
                t = self.take("@")
                role = self.ident()
                if not isinstance(e, Name):
                    raise SyntaxErr(f"line {t.line}: only a zone name can take @role")
                e = ZoneRef(e.id, role, t.line)
            else:
                return e

    def primary(self):
        t = self.tok
        if t.kind == "num":
            self.i += 1
            return Num(t.value[0], t.value[1], t.line)
        if self.at("("):
            self.take("(")
            e = self.expr()
            self.take(")")
            return e
        if self.at("{"):
            self.take("{")
            items = []
            while not self.at("}"):
                items.append(self.additive())
                if not self.more("}"):
                    break
            self.take("}")
            return SetLit(items, t.line)
        if self.at("|"):
            self.take("|")
            e = self.additive()
            self.take("|")
            return Abs(e, t.line)
        if self.at("EXISTS") or self.at("ALL"):
            kind = self.take().text
            var = self.ident()
            self.take("IN")
            s = self.additive()
            self.take("WHERE")
            return Quant(kind, var, s, self.neg_or_paren(), t.line)
        if t.kind == "id":
            self.i += 1
            if self.at("("):
                self.take("(")
                args = []
                while not self.at(")"):
                    args.append(self.arg())
                    if not self.more(")"):
                        break
                self.take(")")
                return Call(t.text, args, t.line)
            return Name(t.text, t.line)
        raise SyntaxErr(f"line {t.line}: unexpected {t.text or 'end of file'!r}")

    def neg_or_paren(self):
        # the body of EXISTS/ALL: one comparison, a NOT, or a parenthesised condition.
        # Write `EXISTS x IN s WHERE (a AND b)` to combine, so the quantifier's reach is visible.
        return self.neg()

    def arg(self):
        """A call argument: `expr`, `set WHERE cond`, or `measure OF set [WHERE cond]`."""
        e = self.expr()
        if self.opt("OF"):
            s = self.additive()
            if self.opt("WHERE"):
                s = Filter(s, self.expr(), x_line(s))
            return Of(e, s, x_line(e))
        if self.opt("WHERE"):
            return Filter(e, self.expr(), x_line(e))
        return e


def x_line(node) -> int:
    return getattr(node, "line", 0)


def parse(src: str) -> Program:
    return Parser(src).program()


def parse_file(path, _seen=None) -> Program:
    """Parse a file and, recursively, the files it INCLUDEs (paths relative to queries/)."""
    path = Path(path).resolve()
    _seen = set() if _seen is None else _seen
    if path in _seen:
        return Program()
    _seen.add(path)
    try:
        prog = parse(path.read_text(encoding="utf-8"))
    except SyntaxErr as e:
        raise SyntaxErr(f"{path.name}: {e}") from None
    root = next((p for p in [path.parent, *path.parents] if p.name == "queries"), path.parent)
    merged = Program()
    for inc in prog.includes:
        sub = parse_file(root / inc, _seen)
        merged.defines += sub.defines
        merged.patterns += sub.patterns
        merged.zones += sub.zones
    merged.defines += prog.defines
    merged.patterns += prog.patterns
    merged.zones += prog.zones
    merged.includes = prog.includes
    return merged


def show(n) -> str:
    """Print a node back as query text (for error messages)."""
    if isinstance(n, Num):
        v = int(n.value) if n.value == int(n.value) else n.value
        return f"{v}{n.unit}" if n.unit != "m/s" else f"{v} m/s"
    if isinstance(n, Name):
        return n.id
    if isinstance(n, Attr):
        return f"{show(n.obj)}.{n.name}"
    if isinstance(n, ZoneRef):
        return f"{n.name}@{n.role}"
    if isinstance(n, Call):
        return f"{n.fn}({', '.join(show(a) for a in n.args)})"
    if isinstance(n, Of):
        return f"{show(n.measure)} OF {show(n.set)}"
    if isinstance(n, Filter):
        return f"{show(n.set)} WHERE {show(n.cond)}"
    if isinstance(n, SetLit):
        return "{" + ", ".join(show(a) for a in n.items) + "}"
    if isinstance(n, Bin):
        return f"{show(n.left)} {n.op} {show(n.right)}"
    if isinstance(n, Abs):
        return f"|{show(n.expr)}|"
    if isinstance(n, Cmp):
        return f"{show(n.left)} {n.op} {show(n.right)}"
    if isinstance(n, In):
        return f"{show(n.left)} {'NOT IN' if n.negated else 'IN'} {show(n.right)}"
    if isinstance(n, And):
        return f"{show(n.left)} AND {show(n.right)}"
    if isinstance(n, Or):
        return f"({show(n.left)} OR {show(n.right)})"
    if isinstance(n, Not):
        return f"NOT {show(n.expr)}"
    if isinstance(n, Quant):
        return f"{n.kind} {n.var} IN {show(n.set)} WHERE {show(n.cond)}"
    if isinstance(n, Absent):
        return f"NOT EXISTS {n.var} : {n.type}({show(n.test) if n.test else ''}) BETWEEN {show(n.frm)} AND {show(n.to)}"
    return repr(n)
