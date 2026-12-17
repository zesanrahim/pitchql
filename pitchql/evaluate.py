"""Naive reference evaluator over events, 360 frames (StatsBomb) and 25 Hz tracking
(Metrica, IDSSE).

Meaning follows docs/semantics.md sections 1-4 (frozen 2026-12-13). Where this file had
to choose something the semantics leaves open (time step for speed, sampling grid for
unseen players), the choice is listed in docs/interpreter.md ("Choices the interpreter
made"), so the interpreter does not define the language silently.

Naive on purpose: candidates are enumerated step by step, WHERE conditions are checked
as soon as the steps they name are bound (only a definite false prunes, so this does not
change any answer), and a STATE is evaluated at every frame.
"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .model import HALF_X, HALF_Y, OPP, UNKNOWN, US, Event, Frame, Match, PlayerPos, inside
from .syntax import (Abs, Absent, And, Attr, Bin, Call, Cmp, Define, Filter, In, Name, Not, Num,
                     Of, Or, Pattern, Program, Quant, SetLit, Step, ZoneRef, show)
from .types import EVENT_TYPES, TRACKING_ONLY, norm


class EvalErr(Exception):
    pass


class NeedsTracking(EvalErr):
    pass


# ---------------- values ----------------

@dataclass(frozen=True)
class Q:                       # a measure with its unit ("" = Number)
    v: float
    unit: str


@dataclass(frozen=True)
class Rng:                     # a range of possible values (D-027); maybe_none: the set may be empty
    lo: float
    hi: float
    unit: str
    maybe_none: bool = False


@dataclass(frozen=True)
class Inst:                    # game-clock instant; `ev` set when it is an event's own instant
    period: int
    t: float
    ev: Any = None

    @property
    def key(self):
        return self.ev.key if self.ev is not None else (self.period, self.t, -1)


@dataclass
class Poss:
    team: str
    period: int
    first: int                 # index of its first event (a controlling event)
    end_idx: int               # index of the first event after it (exclusive)
    start: Inst = None
    end: Inst = None


@dataclass
class Zone:
    name: str
    pred: Any                  # Point -> bool


@dataclass(frozen=True)
class Vec:                     # a velocity, m/s, canonical axes
    x: float
    y: float


@dataclass(frozen=True)
class Ivl:                     # an interval [start, end) of one period (1.10)
    period: int
    start: float
    end: float

    @property
    def start_key(self):
        return (self.period, self.start, -1)

    @property
    def end_key(self):
        return (self.period, self.end, -1)


class Pl(str):
    """A player id that knows its team, and the instant it was read at if it came from an
    event (`e.player`): that is the frame D-060 uses for its position."""
    team: str = None
    at: Any = None

    def __new__(cls, pid, team, at=None):
        o = super().__new__(cls, pid)
        o.team, o.at = team, at
        return o


@dataclass
class StateIntervals:
    """A STATE's result (4.5): each possible interval after BRIDGE and FOR, with the
    definite intervals inside it that pass FOR."""
    items: List[Tuple[Ivl, List[Ivl]]]

    def bindings(self):
        for pos, defs in self.items:
            if defs:
                for d in defs:
                    yield d, True
            else:
                yield pos, UNKNOWN

    def holds_at(self, period, t):
        r = False
        for pos, defs in self.items:
            if pos.period == period and pos.start <= t < pos.end:
                r = UNKNOWN
                if any(d.start <= t < d.end for d in defs):
                    return True
        return r


@dataclass
class PS:                      # PlayerSet (1.11) as seen in one frame, with filters still to apply
    role: str
    inst: Inst
    frame: Optional[Frame]
    listed: List[PlayerPos]
    unseen_outfield: int
    unseen_keeper: int
    conds: List[Tuple[Any, dict]] = field(default_factory=list)


# ---------------- three-valued logic (2.3) ----------------

def t_and(a, b):
    if a is False or b is False:
        return False
    if a is UNKNOWN or b is UNKNOWN:
        return UNKNOWN
    return True


def t_or(a, b):
    if a is True or b is True:
        return True
    if a is UNKNOWN or b is UNKNOWN:
        return UNKNOWN
    return False


def t_not(a):
    return UNKNOWN if a is UNKNOWN else (not a)


def as_truth(v):
    if v is UNKNOWN:
        return UNKNOWN
    if v is None:
        return False           # a condition on none is false (D-022)
    if isinstance(v, bool):
        return v
    raise EvalErr(f"not a condition: {v!r}")


def from_set(results: List[Any]):
    """Combine per-completion results: true if all true, false if all false (1.5)."""
    if all(r is True for r in results):
        return True
    if all(r is False for r in results):
        return False
    return UNKNOWN


# ---------------- the run context ----------------

POS_NAMES = {"x", "y", "loc", "ball"}
STEP = 1.0                     # metres between sample points used for unseen players (1.5)
DIFF_FRAMES = 5                # speed and velocity: difference over 5 frames (0.2 s at 25 Hz), backward
CARRIER_RADIUS = 2.0           # D-038
LIB_ZONES = {
    "DefThird": lambda p, L, W: p[0] <= -L / 6,
    "MidThird": lambda p, L, W: -L / 6 <= p[0] <= L / 6,
    "AttThird": lambda p, L, W: p[0] >= L / 6,
    "OwnHalf": lambda p, L, W: p[0] <= 0,
    "OppHalf": lambda p, L, W: p[0] >= 0,
    "Left": lambda p, L, W: p[1] >= W / 6,
    "Centre": lambda p, L, W: -W / 6 <= p[1] <= W / 6,
    "Right": lambda p, L, W: p[1] <= -W / 6,
    "LeftBuildupThird": lambda p, L, W: p[1] >= W / 6 and p[0] <= -L / 6,
    "RightBuildupThird": lambda p, L, W: p[1] <= -W / 6 and p[0] <= -L / 6,
    "Pitch": lambda p, L, W: True,
}


def zone(name: str, role: str = US, L: float = 2 * HALF_X, W: float = 2 * HALF_Y) -> Zone:
    f = LIB_ZONES[name]
    if role == US:
        return Zone(name, lambda p: f(p, L, W))
    return Zone(f"{name}@OPP", lambda p: f((-p[0], -p[1]), L, W))   # 1.9: mirrored in x and y


def zone_value(n, p):
    """A value inside a ZONE condition at point p (the checker limits what can appear)."""
    if isinstance(n, Num):
        return n.value
    if isinstance(n, Name):
        return p[0 if n.id == "x" else 1]
    if isinstance(n, Abs):
        return abs(zone_value(n.expr, p))
    if isinstance(n, Call):                        # abs(...)
        return abs(zone_value(n.args[0], p))
    a, b = zone_value(n.left, p), zone_value(n.right, p)
    return a + b if n.op == "+" else a - b if n.op == "-" else a * b if n.op == "*" else a / b


def zone_holds(n, p) -> bool:
    if isinstance(n, And):
        return zone_holds(n.left, p) and zone_holds(n.right, p)
    if isinstance(n, Or):
        return zone_holds(n.left, p) or zone_holds(n.right, p)
    a, b = zone_value(n.left, p), zone_value(n.right, p)
    return a <= b if n.op == "<=" else a >= b


def is_regain(e: Event) -> bool:
    """Same as `regain` in queries/lib/events.pql (checked by a test)."""
    return e.outcome == "succeeded" and (
        e.type in ("recovery", "interception") or (e.type == "duel" and e.subtype == "tackle"))


def is_controlling(e: Event) -> bool:
    """1.8: pass, shot, carry, set-piece restart, clearance, keeper save or catch, recovery."""
    return (e.type in ("pass", "shot", "carry", "clearance") or is_regain(e)
            or (e.type == "goalkeeper" and e.outcome == "succeeded"))


class Context:
    def __init__(self, m: Match, prog: Program):
        self.m = m
        self.ev = m.events
        self.keys = [e.key for e in self.ev]
        self.clock = [(e.period, e.t) for e in self.ev]
        self.idx = {e.id: i for i, e in enumerate(self.ev)}
        self.defs: Dict[str, Define] = {d.name: d for d in prog.defines}
        self.zones = {z.name: z.cond for z in prog.zones}
        self.period_end = {p.n: p.end for p in m.periods}
        self._samples: Dict[Any, List[Tuple[float, float]]] = {}
        self._build_possessions()
        self.tr = m.tracking
        self._frames: Dict[Tuple[int, int], Frame] = {}
        self._carrier: Dict[Tuple[int, int], Any] = {}
        self.poss_keys = [p.start.key for p in self.poss]
        self.team_of: Dict[Any, str] = {}
        for role in (US, OPP):
            for pid, _ in m.starters.get(role, []):
                self.team_of[pid] = role
        for c in m.lineup_changes:
            if c.on is not None:
                self.team_of[c.on] = c.team
        if self.tr is not None:
            for tp in self.tr.periods.values():
                for pid, (side, _, _, _) in tp.players.items():
                    if pid in tp.span:
                        self.team_of[pid] = US if side == self.tr.us_side else OPP

    # ---- 25 Hz tracking (1.5, 1.7) ----
    def frame_index(self, inst: "Inst"):
        """(period, i) of the last tracking frame at or before the instant, or None."""
        if self.tr is None or inst is None or inst is UNKNOWN:
            return None
        tp = self.tr.periods.get(inst.period)
        i = tp.index_at(inst.t) if tp else None
        return None if i is None else (inst.period, i)

    def tframe(self, period: int, i: int) -> Frame:
        k = (period, i)
        f = self._frames.get(k)
        if f is None:
            if len(self._frames) > 2000:
                self._frames.clear()
            f = self._frames[k] = self.tr.frame(period, i)
        return f

    def pos(self, pid, period: int, i: int):
        """A player's canonical position at frame i: None if off the pitch, UNKNOWN if missing."""
        tp = self.tr.periods[period]
        pl = tp.players.get(pid)
        span = tp.span.get(pid)
        if pl is None or span is None or not span[0] <= i <= span[1]:
            return None
        x, y = pl[2][i], pl[3][i]
        if x != x or y != y:
            return UNKNOWN
        sg = self.tr.sign[period]
        return (sg * x, sg * y)

    def velocity(self, pid, period: int, i: int):
        """Backward difference over DIFF_FRAMES (forward at the start of a period)."""
        tp = self.tr.periods[period]
        j = i - DIFF_FRAMES
        a, b = (j, i) if j >= 0 else (i, min(tp.size - 1, i + DIFF_FRAMES))
        p, q = self.pos(pid, period, a), self.pos(pid, period, b)
        if p is None or q is None:
            return None
        if p is UNKNOWN or q is UNKNOWN or a == b:
            return UNKNOWN
        dt = (b - a) / tp.hz
        return Vec((q[0] - p[0]) / dt, (q[1] - p[1]) / dt)

    def poss_at(self, period: int, t: float):
        """The possession (1.8) whose interval contains (period, t), or None."""
        k = bisect.bisect_right(self.poss_keys, (period, t, float("inf"))) - 1
        if k < 0:
            return None
        p = self.poss[k]
        if p.period != period or not (p.start.t <= t < p.end.t):
            return None
        return p

    def carrier(self, period: int, i: int):
        """D-038: the nearest player of the team in possession within CARRIER_RADIUS of the ball."""
        k = (period, i)
        if k in self._carrier:
            return self._carrier[k]
        f = self.tframe(period, i)
        poss = self.poss_at(period, f.t)
        out = None
        if f.ball is UNKNOWN:
            out = UNKNOWN
        elif poss is not None:
            best = None
            for pp in f.players:
                if pp.team != poss.team:
                    continue
                if pp.loc is UNKNOWN:
                    out = UNKNOWN
                    continue
                d = math.dist(pp.loc, f.ball)
                if d <= CARRIER_RADIUS and (best is None or d < best[0]):
                    best = (d, pp.player)
            if best is not None:
                out = Pl(best[1], poss.team)
        self._carrier[k] = out
        return out

    def zone(self, name: str, role: str = US) -> Zone:
        """A built-in zone, or one the author defined (fixed metres, US view; 1.9)."""
        if name not in self.zones:
            return zone(name, role)
        cond = self.zones[name]
        if role == US:
            return Zone(name, lambda p: zone_holds(cond, p))
        return Zone(f"{name}@OPP", lambda p: zone_holds(cond, (-p[0], -p[1])))

    # 1.8 possession
    def _build_possessions(self):
        self.poss: List[Poss] = []
        self.poss_of: List[Optional[int]] = [None] * len(self.ev)
        cur, period = None, None
        for i, e in enumerate(self.ev):
            if e.period != period:
                if cur is not None:
                    self.poss[cur].end_idx = i
                cur, period = None, e.period
            if is_controlling(e) and (cur is None or self.poss[cur].team != e.team):
                if cur is not None:
                    self.poss[cur].end_idx = i
                self.poss.append(Poss(e.team, e.period, i, len(self.ev)))
                cur = len(self.poss) - 1
            self.poss_of[i] = cur
        if cur is not None:
            self.poss[cur].end_idx = len(self.ev)
        for k, p in enumerate(self.poss):
            p.start = Inst(p.period, self.ev[p.first].t, self.ev[p.first])
            nxt = self.poss[k + 1] if k + 1 < len(self.poss) else None
            p.end = (Inst(p.period, self.ev[nxt.first].t, self.ev[nxt.first])
                     if nxt is not None and nxt.period == p.period
                     else Inst(p.period, self.period_end.get(p.period, self.ev[p.end_idx - 1].t)))

    def change_of_holder(self, e: Event) -> bool:
        i = self.idx[e.id]
        k = self.poss_of[i]
        if k is None or self.poss[k].first != i or k == 0:
            return False
        prev = self.poss[k - 1]
        return prev.period == e.period and prev.team != e.team

    # samples of the pitch outside a frame's visible area (for unseen players, 1.5)
    def samples(self, frame: Optional[Frame]) -> List[Tuple[float, float]]:
        if frame is not None and frame.kind == "tracking":
            return []                       # the whole pitch is seen (1.5)
        key = id(frame) if frame is not None and frame.seen else None
        if key not in self._samples:
            pts, rest = [], []
            n_x, n_y = int(2 * HALF_X / STEP), int(2 * HALF_Y / STEP)
            for i in range(n_x + 1):
                for j in range(n_y + 1):
                    p = (-HALF_X + i * STEP, -HALF_Y + j * STEP)
                    if key is None or not inside(frame.seen, p):
                        (pts if i % 4 == 0 and j % 4 == 0 else rest).append(p)
            self._samples[key] = pts + rest      # a coarse spread first, so a count can stop early
        return self._samples[key]

    def sample_bounds(self, frame, axis):
        pts = self.samples(frame)
        k = 0 if axis == "x" else 1
        return min(p[k] for p in pts), max(p[k] for p in pts)

    def player_set(self, role: str, inst: Inst) -> PS:
        if inst is None or inst is UNKNOWN:
            return inst
        if self.tr is not None:            # tracking: every player on the pitch is listed (1.5)
            fi = self.frame_index(inst)
            if fi is None:
                return None
            f = self.tframe(*fi)
            return PS(role, inst, f, [p for p in f.players if p.team == role], 0, 0)
        e = inst.ev
        if e is None:   # a clock instant: use the last event at or before it (1.7)
            i = bisect.bisect_right(self.clock, (inst.period, inst.t)) - 1
            key = self.keys[i] if i >= 0 else (inst.period, inst.t, -1)
        else:
            key = e.key
        on = self.m.players(role, key)
        n_keepers = sum(1 for k in on.values() if k)
        frame = self.m.frames360.get(e.id) if e is not None else None
        if frame is None or not frame.seen:
            return PS(role, inst, None, [], len(on) - n_keepers, n_keepers)
        listed = [p for p in frame.players if p.team == role]
        unseen = max(0, len(on) - len(listed))
        uk = 1 if unseen and n_keepers and not any(p.keeper for p in listed) else 0
        return PS(role, inst, frame, listed, unseen - uk, uk)

    def inst_of(self, v) -> Any:
        if isinstance(v, Event):
            return Inst(v.period, v.t, v)
        if isinstance(v, (Inst,)) or v is None or v is UNKNOWN:
            return v
        raise EvalErr(f"not an instant: {v!r}")


# ---------------- expressions ----------------

class Evaluator:
    def __init__(self, ctx: Context):
        self._counts = {}
        self.ctx = ctx
        self.memo: Dict[Tuple, Any] = {}

    def truth(self, n, env):
        return as_truth(self.ev(n, env))

    def ev(self, n, env):
        m = getattr(self, "e_" + type(n).__name__, None)
        if m is None:
            raise EvalErr(f"cannot evaluate {show(n)}")
        return m(n, env)

    def e_Num(self, n: Num, env):
        return Q(n.value, n.unit)

    def e_ZoneRef(self, n: ZoneRef, env):
        return self.ctx.zone(n.name, n.role)

    def e_SetLit(self, n: SetLit, env):
        return [self.ev(x, env) for x in n.items]

    def e_Name(self, n: Name, env):
        if n.id in env:
            return env[n.id]
        me = env.get("__self__")
        if isinstance(me, Event):
            if n.id == "angle_from_straight_back":
                return self.angle_back(me)
            if n.id in ("location", "end_location", "t", "team", "type", "restart", "outcome",
                        "subtype", "player", "recipient", "period"):
                return self.field(me, n.id)
        if isinstance(me, Pl) and n.id == "team":
            return me.team
        if isinstance(me, Poss) and n.id in ("team", "start", "end", "period"):
            return getattr(me, n.id)
        if isinstance(me, PlayerPos):
            if n.id in ("x", "y"):
                return me.loc if me.loc is UNKNOWN else Q(me.loc[0 if n.id == "x" else 1], "m")
            if n.id == "loc":
                return me.loc
            if n.id in ("keeper", "actor"):
                return getattr(me, n.id)
            if n.id == "team":
                return me.team
        if n.id == "ball" and "__frame__" in env:
            f = env["__frame__"]
            return f.ball if f is not None else UNKNOWN
        if n.id in ("US", "OPP"):
            return n.id
        if n.id in LIB_ZONES or n.id in self.ctx.zones:
            return self.ctx.zone(n.id)
        if n.id in self.ctx.defs:
            return self.call_def(self.ctx.defs[n.id], [], env)
        return n.id    # an enumeration value (open_play, succeeded, Pressure, ...)

    def field(self, e: Event, name: str):
        if name == "t":
            return Inst(e.period, e.t, e)
        v = getattr(e, name)
        if name in ("player", "recipient") and isinstance(v, str):
            team = e.team if name == "player" else self.ctx.team_of.get(v, e.team)
            return Pl(v, team, Inst(e.period, e.t, e))
        if name == "location" or name == "end_location":
            return v
        return v

    def e_Attr(self, n: Attr, env):
        o = self.ev(n.obj, env)
        a = n.name
        if o is None or o is UNKNOWN:
            return o
        if isinstance(o, list):                      # a repeated step (2.4)
            if a == "first":
                return o[0] if o else None
            if a == "last":
                return o[-1] if o else None
            raise EvalErr(f"{show(n)}: a list has no part {a}")
        if isinstance(o, Event):
            return self.field(o, a)
        if isinstance(o, tuple):                     # Location
            return Q(o[0] if a == "x" else o[1], "m")
        if isinstance(o, Poss):
            if a in ("first", "last"):
                return self.ctx.ev[o.first if a == "first" else o.end_idx - 1]
            return getattr(o, a)
        if isinstance(o, Inst):
            if a == "period":
                return Q(o.period, "")
            if a == "clock":
                return Q(o.t, "s")
        if isinstance(o, PlayerPos):
            return self.e_Name(Name(a), {"__self__": o})
        if isinstance(o, Vec):
            return Q(o.x if a == "x" else o.y, "m/s")
        if isinstance(o, Ivl):
            if a in ("start", "end"):
                return Inst(o.period, getattr(o, a))
            if a == "period":
                return Q(o.period, "")
        if isinstance(o, str) and a == "team":       # a player id
            return o.team if isinstance(o, Pl) else self.ctx.team_of.get(o, UNKNOWN)
        raise EvalErr(f"{show(n)}: no part {a} on {type(o).__name__}")

    # arithmetic
    def e_Bin(self, n: Bin, env):
        l, r = self.ev(n.left, env), self.ev(n.right, env)
        if isinstance(l, Event):
            l = self.ctx.inst_of(l)
        if isinstance(r, Event):
            r = self.ctx.inst_of(r)
        if l is None or r is None:
            return None
        if l is UNKNOWN or r is UNKNOWN:
            return UNKNOWN
        if isinstance(l, Inst) and isinstance(r, Inst):
            if n.op != "-":
                raise EvalErr(f"{show(n)}: instants can only be subtracted")
            return Q(l.t - r.t, "s") if l.period == r.period else None   # 2.2: same period only
        if isinstance(l, Inst) and isinstance(r, Q):
            return Inst(l.period, l.t + (r.v if n.op == "+" else -r.v))
        lo1, hi1, u1, mn1 = self.bounds(l)
        lo2, hi2, u2, mn2 = self.bounds(r)
        if n.op == "+":
            lo, hi, u = lo1 + lo2, hi1 + hi2, u1 or u2
        elif n.op == "-":
            lo, hi, u = lo1 - hi2, hi1 - lo2, u1 or u2
        else:
            c = [lo1 * lo2, lo1 * hi2, hi1 * lo2, hi1 * hi2] if n.op == "*" else \
                ([a / b for a in (lo1, hi1) for b in (lo2, hi2)] if lo2 > 0 or hi2 < 0 else None)
            if c is None:
                return UNKNOWN if lo2 != hi2 else None
            lo, hi = min(c), max(c)
            u = mul_unit(n.op, u1, u2)
        if lo == hi and not (mn1 or mn2):
            return Q(lo, u)
        return Rng(lo, hi, u, mn1 or mn2)

    @staticmethod
    def bounds(v):
        if isinstance(v, Q):
            return v.v, v.v, v.unit, False
        if isinstance(v, Rng):
            return v.lo, v.hi, v.unit, v.maybe_none
        raise EvalErr(f"not a measure: {v!r}")

    def e_Abs(self, n: Abs, env):
        v = self.ev(n.expr, env)
        if v is None or v is UNKNOWN:
            return v
        lo, hi, u, mn = self.bounds(v)
        a, b = sorted((abs(lo), abs(hi)))
        if lo <= 0 <= hi:
            a = 0.0
        return Q(a, u) if a == b and not mn else Rng(a, b, u, mn)

    # comparisons
    def e_Cmp(self, n: Cmp, env):
        return compare(n.op, self.ev(n.left, env), self.ev(n.right, env), self.ctx)

    def e_In(self, n: In, env):
        l, r = self.ev(n.left, env), self.ev(n.right, env)
        if isinstance(r, Zone):
            if l is None:
                res = False
            elif l is UNKNOWN:
                res = UNKNOWN
            else:
                res = bool(r.pred(l))
        elif isinstance(r, Ivl):                    # t IN i: start <= t < end (1.10)
            i = self.ctx.inst_of(l)
            res = i if i is None or i is UNKNOWN else (i.period == r.period and r.start <= i.t < r.end)
            res = False if res is None else res
        elif isinstance(r, StateIntervals):         # an instant inside a state (4.5)
            i = self.ctx.inst_of(l)
            res = i if i is None or i is UNKNOWN else r.holds_at(i.period, i.t)
            res = False if res is None else res
        elif isinstance(r, list):
            res = False
            for x in r:
                res = t_or(res, compare("=", l, x, self.ctx))
        else:
            raise EvalErr(f"{show(n)}: cannot test IN {type(r).__name__}")
        return t_not(res) if n.negated else res

    def e_And(self, n: And, env):
        a = self.truth(n.left, env)
        if a is False:
            return False
        return t_and(a, self.truth(n.right, env))

    def e_Or(self, n: Or, env):
        a = self.truth(n.left, env)
        if a is True:
            return True
        return t_or(a, self.truth(n.right, env))

    def e_Not(self, n: Not, env):
        return t_not(self.truth(n.expr, env))

    def e_Quant(self, n: Quant, env):
        s = self.ev(n.set, env)
        if isinstance(s, PS):
            if n.kind == "EXISTS":
                return compare(">=", self.count(PS(**{**s.__dict__, "conds": s.conds + [(n.cond, {**env, "__var__": n.var})]})), Q(1, ""), self.ctx)
            neg = Not(n.cond)
            return compare("=", self.count(PS(**{**s.__dict__, "conds": s.conds + [(neg, {**env, "__var__": n.var})]})), Q(0, ""), self.ctx)
        if isinstance(s, StateIntervals):          # over a state's intervals (4.5)
            acc = n.kind == "ALL"
            for ivl, m in s.bindings():             # definite ones are members; possible ones may be
                r = self.truth(n.cond, {**env, n.var: ivl})
                r = t_and(m, r) if n.kind == "EXISTS" else t_or(t_not(m), r)
                acc = t_and(acc, r) if n.kind == "ALL" else t_or(acc, r)
                if (acc is False and n.kind == "ALL") or (acc is True and n.kind == "EXISTS"):
                    break
            return acc
        if not isinstance(s, list):
            raise EvalErr(f"{show(n)}: {n.kind} over {type(s).__name__} is not supported")
        acc = n.kind == "ALL"
        for x in s:
            r = self.truth(n.cond, {**env, n.var: x})
            if hasattr(s, "member"):      # a possible member counts only as possible
                m = s.member(x)
                r = t_and(m, r) if n.kind == "EXISTS" else t_or(t_not(m), r)
            acc = t_and(acc, r) if n.kind == "ALL" else t_or(acc, r)
            if (acc is False and n.kind == "ALL") or (acc is True and n.kind == "EXISTS"):
                break
        return acc

    def e_Absent(self, n: Absent, env):
        """NOT EXISTS x : type(test) BETWEEN a AND b (D-050). The window is by the clock and
        includes both ends (1.7 rule 2); events bound to the pattern's own steps are skipped."""
        a, b = self.ctx.inst_of(self.ev(n.frm, env)), self.ctx.inst_of(self.ev(n.to, env))
        if a is None or b is None or a is UNKNOWN or b is UNKNOWN:
            return UNKNOWN if UNKNOWN in (a, b) else False
        if a.period != b.period:
            return True
        own = {id(v) for v in env.values() if isinstance(v, Event)}
        own |= {id(x) for v in env.values() if isinstance(v, list) for x in v if isinstance(x, Event)}
        lo = bisect.bisect_left(self.ctx.clock, (a.period, a.t))
        hi = bisect.bisect_right(self.ctx.clock, (b.period, b.t))
        found = False
        for e in self.ctx.ev[lo:hi]:
            if id(e) in own:
                continue
            r = self.event_test(n.type, e, n.test, env, n.var)
            found = t_or(found, r)
            if found is True:
                break
        return t_not(found)

    # calls
    def e_Call(self, n: Call, env):
        f = n.fn
        if f in TRACKING_ONLY:
            if self.ctx.tr is None:
                if f == "position":
                    return UNKNOWN                       # D-061: unknown on 360 data
                raise NeedsTracking(f"{f}() needs 25 Hz tracking")
            return self.tracking_call(f, n, env)
        if f == "count":
            return self.count_arg(n.args[0], env)
        if f in ("lowest_line", "highest_line"):          # D-062
            k = int(self.ev(n.args[0], env).v)
            gap = self.ev(n.args[1], env).v
            minn = int(self.ev(n.args[2], env).v)
            return self.aggregate(f, k, n.args[3], env, (gap, minn))
        if f in ("max", "min", "mean", "sum", "lowest", "highest"):
            k = None
            args = n.args
            if f in ("lowest", "highest"):
                kq = self.ev(args[0], env)
                k = int(kq.v)
                args = args[1:]
            return self.aggregate(f, k, args[0], env)
        if f in self.ctx.defs:
            return self.call_def(self.ctx.defs[f], [self.ev(a, env) for a in n.args], env)
        args = [self.ev(a, env) for a in n.args]
        if f == "players":
            return self.ctx.player_set(args[0], self.ctx.inst_of(args[1]))
        if f == "gameclock":
            return self.ctx.inst_of(args[0])
        if f == "distance":
            a, b = (self.as_location(x, env) for x in args)
            if a is None or b is None:
                return None
            if a is UNKNOWN or b is UNKNOWN:
                return UNKNOWN
            return Q(math.dist(a, b), "m")
        if f == "abs":
            return self.e_Abs(Abs(n.args[0]), env)
        if f == "angle_from_straight_back":
            return self.angle_back(args[0])
        if f in ("possession", "same_possession", "change_of_holder", "controlling", "next", "prev"):
            es = args
            if any(e is None for e in es):
                return None if f in ("possession", "next", "prev") else False
            idx = [self.ctx.idx[e.id] for e in es]
            if f == "possession":
                k = self.ctx.poss_of[idx[0]]
                return None if k is None else self.ctx.poss[k]
            if f == "same_possession":
                a, b = (self.ctx.poss_of[i] for i in idx)
                return a is not None and a == b
            if f == "change_of_holder":
                return self.ctx.change_of_holder(es[0])
            if f == "controlling":
                return is_controlling(es[0])
            j = idx[0] + (1 if f == "next" else -1)
            if 0 <= j < len(self.ctx.ev) and self.ctx.ev[j].period == es[0].period:
                return self.ctx.ev[j]
            return None
        if f == "keeper":
            p, t = args[0], self.ctx.inst_of(args[1])
            if p is None:
                return None
            key = t.key
            for role in (US, OPP):
                on = self.ctx.m.players(role, key)
                if p in on:
                    return on[p]
            return UNKNOWN
        if f == "ball":
            t = self.ctx.inst_of(args[0])
            if t is None or t is UNKNOWN:
                return t
            if self.ctx.tr is not None:
                fi = self.ctx.frame_index(t)
                return self.ctx.tframe(*fi).ball if fi else None
            fr = self.ctx.m.frames360.get(t.ev.id) if t.ev is not None else None
            return fr.ball if fr is not None else UNKNOWN
        if f == "score":
            role, t = args[0], self.ctx.inst_of(args[1])
            goals = sum(1 for e in self.ctx.ev if e.key <= t.key and (
                (e.type == "shot" and e.outcome == "succeeded" and e.team == role) or
                (e.type == "own_goal_for" and e.team == role)))
            return Q(goals, "")
        if f == "opposite":
            z = args[0]
            other = {"Left": "Right", "Right": "Left"}.get(z.name.split("@")[0])
            if other is None:
                raise EvalErr(f"opposite() of {z.name}")
            return zone(other, OPP if z.name.endswith("@OPP") else US)
        raise EvalErr(f"unknown function {f}")

    def call_def(self, d: Define, args, env):
        if d.state and self.ctx.tr is None:
            raise NeedsTracking(f"STATE {d.name} needs 25 Hz tracking")
        key = (d.name,) + tuple(memo_key(a) for a in args)
        if d.state:
            if key not in self.memo:
                self.memo[key] = self.state(d, args)
            return self.memo[key]
        if key not in self.memo:
            self.memo[key] = self.ev(d.body, dict(zip(d.params, args)))   # definitions see only their inputs
        return self.memo[key]

    # ---- tracking (1.5, 1.10, 2.5, 4.5) ----
    def now(self, env):
        """The instant a frame function reads: `t` in a STATE body, else the current event's."""
        t = env.get("t")
        if isinstance(t, Inst):
            return t
        me = env.get("__self__")
        if isinstance(me, Event):
            return Inst(me.period, me.t, me)
        raise EvalErr("a frame function here needs an instant (use it inside a STATE or name t)")

    def pid(self, v):
        return v.player if isinstance(v, PlayerPos) else v

    def as_location(self, v, env):
        """D-060: a player stands for its position at the frame."""
        if isinstance(v, PlayerPos):
            return v.loc
        if isinstance(v, str) and not isinstance(v, Zone):
            if self.ctx.tr is None:
                return UNKNOWN                            # 360 frames do not identify players (1.3)
            fi = self.ctx.frame_index(v.at if isinstance(v, Pl) and v.at is not None else self.now(env))
            return self.ctx.pos(v, *fi) if fi else None
        return v

    def tracking_call(self, f, n: Call, env):
        args = [self.ev(a, env) for a in n.args]
        if any(a is UNKNOWN for a in args):
            return UNKNOWN
        if f == "has_ball":
            inst = self.now(env)
            poss = self.ctx.poss_at(inst.period, inst.t)
            return poss is not None and poss.team == args[0]
        if f == "carrier":
            fi = self.ctx.frame_index(self.ctx.inst_of(args[0]))
            return self.ctx.carrier(*fi) if fi else None
        if f == "position":
            p, inst = self.pid(args[0]), self.ctx.inst_of(args[1])
            fi = self.ctx.frame_index(inst)
            return None if p is None or fi is None else self.ctx.pos(p, *fi)
        fi = self.ctx.frame_index(self.now(env))
        if fi is None:
            return None
        if f in ("speed", "velocity"):
            p = self.pid(args[0])
            if p is None:
                return None
            v = self.ctx.velocity(p, *fi)
            if v is None or v is UNKNOWN:
                return v
            return Q(math.hypot(v.x, v.y), "m/s") if f == "speed" else v
        if f == "closing_speed":                          # how fast the distance shrinks
            a, b = (self.pid(x) for x in args)
            if a is None or b is None:
                return None
            period, i = fi
            j = max(0, i - DIFF_FRAMES)
            pa, pb = self.ctx.pos(a, period, j), self.ctx.pos(b, period, j)
            qa, qb = self.ctx.pos(a, period, i), self.ctx.pos(b, period, i)
            if None in (pa, pb, qa, qb):
                return None
            if UNKNOWN in (pa, pb, qa, qb) or i == j:
                return UNKNOWN
            dt = (i - j) / self.ctx.tr.periods[period].hz
            return Q((math.dist(pa, pb) - math.dist(qa, qb)) / dt, "m/s")
        raise EvalErr(f"unknown function {f}")

    def state(self, d: Define, args) -> StateIntervals:
        """4.5: evaluate the body frame by frame, then runs -> BRIDGE -> FOR."""
        items = []
        base = dict(zip(d.params, args))
        for period, tp in sorted(self.ctx.tr.periods.items()):
            hz = tp.hz
            vals = []
            for i in range(tp.size):
                vals.append(self.truth(d.body, {**base, "t": Inst(period, tp.t(i))}))
            pos_runs = runs(vals, lambda v: v is not False)
            def_runs = runs(vals, lambda v: v is True)
            g = self.ev(d.bridge, {}).v if d.bridge is not None else None
            if g is not None:                     # join across gaps of false frames only (D-059)
                pos_runs = bridge(pos_runs, vals, g, hz)
                def_runs = bridge(def_runs, vals, g, hz)
            dmin = self.ev(d.min_len, {}).v if d.min_len is not None else 0.0
            ok = lambda r: (r[1] - r[0] + 1) / hz >= dmin - 1e-9
            pos_runs = [r for r in pos_runs if ok(r)]
            def_runs = [r for r in def_runs if ok(r)]
            k = 0
            for a, b in pos_runs:
                inside_ = []
                while k < len(def_runs) and def_runs[k][0] <= b:
                    if def_runs[k][0] >= a:
                        inside_.append(Ivl(period, tp.t(def_runs[k][0]), tp.t(def_runs[k][1]) + 1 / hz))
                    k += 1
                items.append((Ivl(period, tp.t(a), tp.t(b) + 1 / hz), inside_))
            self.memo.clear() if len(self.memo) > 400000 else None
        return StateIntervals(items)

    def angle_back(self, e: Event):
        if e.location is None or e.end_location is None:
            return None
        dx, dy = e.end_location[0] - e.location[0], e.end_location[1] - e.location[1]
        if dx == 0 and dy == 0:
            return None
        back = -1.0 if e.team == US else 1.0        # toward the passer's own goal (1.6)
        cos = (dx * back) / math.hypot(dx, dy)
        return Q(math.degrees(math.acos(max(-1.0, min(1.0, cos)))), "deg")

    def event_test(self, typ: str, e: Event, test, env, var=None):
        """Does event e fit `typ(test)`? Returns a truth value."""
        if typ in self.ctx.defs:
            d = self.ctx.defs[typ]
            r = as_truth(self.call_def(d, [e], env))
        elif typ == "controlling":
            r = is_controlling(e)
        elif norm(typ) == "event":
            r = True
        else:
            r = norm(e.type) == norm(typ)
        if r is False or test is None:
            return r
        senv = {**env, "__self__": e}
        if var:
            senv[var] = e
        return t_and(r, self.truth(test, senv))

    # ---- player sets (1.11, D-027) ----
    def set_of(self, n, env):
        if isinstance(n, Filter):
            s = self.set_of(n.set, env)
            if isinstance(s, PS):
                return PS(**{**s.__dict__, "conds": s.conds + [(n.cond, env)]})
            _, items, conds = s
            return ("list", items, conds + [(n.cond, env)])
        s = self.ev(n, env)
        if isinstance(s, list):
            return ("list", s, [])
        if isinstance(s, PS):
            return s
        if s is None or s is UNKNOWN:
            return s
        raise EvalErr(f"{show(n)} is not a set")

    def member(self, s: PS, p: PlayerPos):
        r = True
        for cond, cenv in s.conds:
            e2 = {**cenv, "__self__": p, "__frame__": s.frame}
            if "__var__" in cenv:
                e2[cenv["__var__"]] = p
            r = t_and(r, self.truth(cond, e2))
            if r is False:
                break
        return r

    @staticmethod
    def pos_free(s: PS) -> bool:
        """True if no filter looks at a player's position (membership is the same at every point)."""
        for c, cenv in s.conds:
            if names_in(c) & (POS_NAMES | ({cenv["__var__"]} if "__var__" in cenv else set())):
                return False
        return True

    def probe(self, s: PS, keeper: bool):
        """Membership of an unseen player of this set with its position unknown."""
        return self.member(s, PlayerPos(s.role, UNKNOWN, None, False, keeper))

    def unseen_classes(self, s: PS, one_point=False):
        """Yield (count, [sample PlayerPos]) for unseen outfield players and an unseen keeper."""
        pts = self.ctx.samples(s.frame)
        if one_point:
            pts = pts[:1]
        for n, kp in ((s.unseen_outfield, False), (s.unseen_keeper, True)):
            if n:
                yield n, (PlayerPos(s.role, p, None, False, kp) for p in pts), kp

    def count(self, s: PS):
        """Cached: the same count for the same event comes up again for every list that contains it."""
        try:
            fk = (s.frame.period, s.frame.t) if s.frame is not None and s.frame.kind == "tracking" else id(s.frame)
            key = (fk, s.role, s.unseen_outfield, s.unseen_keeper, tuple(
                (id(c), tuple((v, stable_key(cenv[v])) for v in sorted(names_in(c)) if v in cenv))
                for c, cenv in s.conds))
            hash(key)
        except TypeError:
            return self._count(s)
        c = self._counts
        if key not in c:
            c[key] = self._count(s)
        return c[key]

    def _count(self, s: PS):
        lo = hi = 0
        for p in s.listed:
            r = self.member(s, p)
            lo += r is True
            hi += r is not False
        pos_free = self.pos_free(s)
        for n, samples, kp in self.unseen_classes(s, one_point=pos_free):
            # first with the position unknown: the logic is monotone (2.3), so a definite
            # answer here holds at every position and the scan below is not needed
            probe = self.probe(s, kp)
            if probe is not UNKNOWN:
                hi += n if probe is not False else 0
                lo += n if probe is True else 0
                continue
            can_in, can_out = False, False
            for p in samples:
                r = self.member(s, p)
                can_in |= r is not False
                can_out |= r is not True
                if can_in and can_out:
                    break
            hi += n if can_in else 0
            lo += n if not can_out else 0
        return Q(lo, "") if lo == hi else Rng(lo, hi, "")

    def count_arg(self, n, env):
        s = self.set_of(n, env)
        if s is None or s is UNKNOWN:
            return s
        if isinstance(s, PS):
            return self.count(s)
        _, items, conds = s
        lo = hi = 0
        for x in items:
            r = items.member(x) if hasattr(items, "maybe") else True
            for c, cenv in conds:
                r = t_and(r, self.truth(c, {**cenv, "__self__": x}))
            lo += r is True
            hi += r is not False
        return Q(lo, "") if lo == hi else Rng(lo, hi, "")

    def aggregate(self, f, k, of: Of, env, line_opts=None):
        s = self.set_of(of.set, env)
        if s is None or s is UNKNOWN:
            return s
        unit = None

        def val(x, frame=None):
            nonlocal unit
            v = self.ev(of.measure, {**env, "__self__": x, "__frame__": frame})
            if isinstance(v, Q):
                unit = v.unit
                return v.v
            return v       # None or UNKNOWN

        sure, maybe = [], []                    # listed members: definite, possible
        classes = []                            # unseen: (n_must, n_can, vmin, vmax)
        unknown_value = False
        if isinstance(s, PS):
            for p in s.listed:
                r = self.member(s, p)
                if r is False:
                    continue
                v = val(p, s.frame)
                if v is None:
                    continue
                if v is UNKNOWN:
                    unknown_value = True
                    continue
                (sure if r is True else maybe).append(v)
            fast = self.pos_free(s) and isinstance(of.measure, Name) and of.measure.id in ("x", "y")
            axis = isinstance(of.measure, Name) and of.measure.id in ("x", "y")
            for n, samples, kp in self.unseen_classes(s, one_point=fast):
                probe = self.probe(s, kp)
                if probe is False:         # not a member wherever it stands (see _count)
                    continue
                if axis and not fast:      # no grid: a hidden player may or may not count, anywhere
                    a, b = self.ctx.sample_bounds(s.frame, of.measure.id)
                    unit = "m"
                    classes.append((0, n, a, b))
                    continue
                if fast:   # same membership everywhere; the measure's extremes are the sample bounds
                    p0 = next(iter(samples), None)
                    if p0 is None:
                        continue
                    r = self.member(s, p0)
                    if r is not False:
                        a, b = self.ctx.sample_bounds(s.frame, of.measure.id)
                        unit = "m"
                        classes.append((n if r is True else 0, n, a, b))
                    continue
                vals, must = [], True
                for p in samples:
                    r = self.member(s, p)
                    if r is not True:
                        must = False
                    if r is not False:
                        v = val(p, s.frame)
                        if isinstance(v, (int, float)):
                            vals.append(v)
                if vals:
                    classes.append((n if must else 0, n, min(vals), max(vals)))
        else:
            _, items, conds = s
            for x in items:
                r = items.member(x) if hasattr(items, "maybe") else True
                for c, cenv in conds:
                    r = t_and(r, self.truth(c, {**cenv, "__self__": x}))
                if r is False:
                    continue
                v = val(x)
                if isinstance(v, (int, float)):
                    (sure if r is True else maybe).append(v)
        if unknown_value:
            return UNKNOWN

        def stat(vals):
            if f == "sum" and not vals:
                return 0            # D-063: an empty total is 0
            if not vals or (k is not None and len(vals) < k):
                return None
            if f == "max":
                return max(vals)
            if f == "min":
                return min(vals)
            if f == "mean":
                return sum(vals) / len(vals)
            if f == "sum":
                return sum(vals)
            if f in ("lowest_line", "highest_line"):
                gap, minn = line_opts
                vs = sorted(vals)
                lines, cur = [], [vs[0]]
                for a, b in zip(vs, vs[1:]):          # chain values whose gaps are under `gap`
                    if b - a < gap:
                        cur.append(b)
                    else:
                        lines.append(cur)
                        cur = [b]
                lines.append(cur)
                means = [sum(c) / len(c) for c in lines if len(c) >= minn]
                if len(means) < k:
                    return None
                return means[k - 1] if f == "lowest_line" else means[-k]
            vs = sorted(vals)
            return vs[k - 1] if f == "lowest" else vs[-k]

        outs = []
        options = [[]]                          # unseen placements: list of extra values
        lines = f in ("lowest_line", "highest_line")
        for n_must, n_can, vmin, vmax in classes:
            if not lines:   # max, min, mean, sum, k-th: monotone, so the two ends give the range
                options = [o + [v] * kk for o in options for kk in {n_must, n_can} for v in (vmin, vmax)]
                continue
            # lines are not monotone: an unseen player in the middle can join two lines (D-062).
            # Try every 1 m (STEP) across the range, all together or spread evenly.
            grid = [vmin + j * STEP for j in range(int((vmax - vmin) / STEP) + 1)] + [vmax]
            opts = []
            for kk in {n_must, n_can}:
                opts += [[v] * kk for v in grid]
                if kk > 1:
                    opts.append([vmin + (vmax - vmin) * j / (kk - 1) for j in range(kk)])
            options = [o + c for o in options for c in opts]
            if len(options) > 20000:            # too many: fall back to the widest sound range
                vals_all = sure + maybe + [vmin, vmax]
                return Rng(min(vals_all), max(vals_all), unit if unit is not None else "m", True)
        for extra in options:
            for inc in ([sure, sure + maybe] if maybe else [sure]):
                outs.append(stat(inc + extra))
        vals = [o for o in outs if o is not None]
        if not vals:
            return None
        lo, hi = min(vals), max(vals)
        mn = len(vals) < len(outs)
        u = unit if unit is not None else "m"
        return Q(lo, u) if lo == hi and not mn else Rng(lo, hi, u, mn)


def runs(vals, pred) -> List[Tuple[int, int]]:
    """Maximal runs of frames (first, last) where pred holds."""
    out, start = [], None
    for i, v in enumerate(vals):
        if pred(v):
            if start is None:
                start = i
        elif start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(vals) - 1))
    return out


def bridge(rs, vals, gap_s, hz):
    """Join neighbouring runs when the frames between them are all false and the gap is at most gap_s."""
    out = []
    for r in rs:
        if out:
            a, b = out[-1]
            gap = range(b + 1, r[0])
            if (r[0] - b - 1) / hz <= gap_s + 1e-9 and all(vals[j] is False for j in gap):
                out[-1] = (a, r[1])
                continue
        out.append(r)
    return out


def memo_key(a):
    if isinstance(a, Event):
        return ("E", id(a))
    if isinstance(a, Inst):
        return ("I", a.period, a.t, id(a.ev))
    if isinstance(a, (str, Q, Rng, int, float)) or a is None or a is UNKNOWN:
        return a
    if isinstance(a, tuple):
        return a
    if isinstance(a, Zone):
        return ("Z", a.name)
    if isinstance(a, Ivl):
        return ("V", a.period, a.start, a.end)
    if isinstance(a, PlayerPos):
        return ("P", a.player, a.loc if a.loc is not UNKNOWN else None)
    return ("O", id(a))


def stable_key(a):
    """Like memo_key, but never the address of a short-lived object (it can be reused)."""
    if isinstance(a, list):
        return ("L",) + tuple(stable_key(x) for x in a)
    k = memo_key(a)
    if isinstance(k, tuple) and k[:1] == ("O",):
        raise TypeError("not cacheable")        # count() then computes without the cache
    return k


def mul_unit(op, u1, u2):
    if op == "*":
        if not u1 or not u2:
            return u1 or u2
        return "m" if {u1, u2} == {"m/s", "s"} else u1
    if u1 == u2:
        return ""
    if not u2:
        return u1
    return "m/s" if (u1, u2) == ("m", "s") else u1


def compare(op, a, b, ctx):
    if isinstance(a, Event) and op in ("<", "<=", ">", ">="):
        a = ctx.inst_of(a)
    if isinstance(b, Event) and op in ("<", "<=", ">", ">="):
        b = ctx.inst_of(b)
    if a is UNKNOWN or b is UNKNOWN:
        return UNKNOWN
    if a is None or b is None:
        return False                            # D-022
    if isinstance(a, Inst) and isinstance(b, Inst):
        x, y = (a.period, a.t), (b.period, b.t)
        return {"=": x == y, "!=": x != y, "<": x < y, "<=": x <= y, ">": x > y, ">=": x >= y}[op]
    if isinstance(a, (Q, Rng)) and isinstance(b, (Q, Rng)):
        lo1, hi1, _, mn1 = Evaluator.bounds(a)
        lo2, hi2, _, mn2 = Evaluator.bounds(b)
        f = {"=": lambda x, y: x == y, "!=": lambda x, y: x != y, "<": lambda x, y: x < y,
             "<=": lambda x, y: x <= y, ">": lambda x, y: x > y, ">=": lambda x, y: x >= y}[op]
        if op in ("=", "!="):
            if lo1 == hi1 and lo2 == hi2:
                r = f(lo1, lo2)
            elif hi1 < lo2 or hi2 < lo1:
                r = op == "!="
            else:
                r = UNKNOWN
        else:
            r = from_set([f(x, y) for x in (lo1, hi1) for y in (lo2, hi2)])
        if (mn1 or mn2) and r is True:
            r = UNKNOWN                         # the set may be empty, so the value may be none
        return r
    if isinstance(a, str) and isinstance(b, str):
        return (norm(a) == norm(b)) == (op == "=") if op in ("=", "!=") else False
    if isinstance(a, Event) and isinstance(b, Event):
        return (a is b) == (op == "=")
    if op in ("=", "!="):
        return (a == b) == (op == "=")
    raise EvalErr(f"cannot compare {a!r} {op} {b!r}")


# ---------------- patterns ----------------

@dataclass
class MatchResult:
    pattern: str
    us: str
    truth: Any
    bindings: Dict[str, Any]
    clip: Optional[Tuple[int, float, float]]
    side: Optional[str] = None

    @property
    def events(self) -> List[Event]:
        out = []
        for v in self.bindings.values():
            out += v if isinstance(v, list) else [v] if isinstance(v, Event) else []
        return out

    def anchors(self):
        """(key, id) of everything bound that has a time: events, intervals, possessions."""
        out = [(e.key, e.id) for e in self.events]
        for n, v in self.bindings.items():
            if isinstance(v, Ivl):
                out += [(v.start_key, ("start", n, v)), (v.end_key, ("end", n, v))]
            elif isinstance(v, Poss):
                out += [(v.start.key, ("start", n, v.first)), (v.end.key, ("end", n, v.first))]
        return out

    @property
    def start(self):
        return min(k for k, _ in self.anchors())

    @property
    def end_key(self):
        return max(self.anchors())


def conjuncts(n) -> List[Any]:
    if n is None:
        return []
    if isinstance(n, And):
        return conjuncts(n.left) + conjuncts(n.right)
    return [n]


def names_in(n, acc=None) -> set:
    acc = set() if acc is None else acc
    if isinstance(n, Name):
        acc.add(n.id)
    elif isinstance(n, list):
        for x in n:
            names_in(x, acc)
    elif hasattr(n, "__dataclass_fields__"):
        for k in n.__dataclass_fields__:
            names_in(getattr(n, k), acc)
    return acc


class Matched(list):
    """The events of a repeated step; `maybe` holds those whose test is unknown (4.2)."""
    def __init__(self, items=()):
        super().__init__(items)
        self.maybe = set()

    def member(self, x):
        return UNKNOWN if id(x) in self.maybe else True


def reads_uncertain_end(node, env) -> bool:
    """True if `node` reads .first or .last of a list whose first or last event is only possibly in it."""
    if isinstance(node, list):
        return any(reads_uncertain_end(x, env) for x in node)
    if not hasattr(node, "__dataclass_fields__"):
        return False
    if isinstance(node, Attr) and node.name in ("first", "last") and isinstance(node.obj, Name):
        v = env.get(node.obj.id)
        if isinstance(v, Matched) and v and v.member(v[0 if node.name == "first" else -1]) is UNKNOWN:
            return True
    return any(reads_uncertain_end(getattr(node, k), env) for k in node.__dataclass_fields__)


class PatternRun:
    def __init__(self, ctx: Context, pat: Pattern, side=None):
        self.ctx, self.p, self.E = ctx, pat, Evaluator(ctx)
        self.side = side
        self.base_env = {pat.sides[0]: ctx.zone(side)} if pat.sides else {}
        steps = pat.steps
        self.names = [s.name for s in steps]
        # steps that are not events (4.5, D-067): player, possession, state
        self.nonevent: Dict[str, str] = {}
        for s in steps:
            if s.type in ("player", "possession"):
                self.nonevent[s.name] = s.type
            elif s.type in ctx.defs and ctx.defs[s.type].state:
                if ctx.tr is None:
                    raise NeedsTracking(f"step {s.name} : {s.type}(...) needs 25 Hz tracking")
                self.nonevent[s.name] = "state"
            elif s.type not in ctx.defs and norm(s.type) not in {norm(x) for x in EVENT_TYPES}:
                raise EvalErr(f"unknown event type {s.type}")
        stepnames = set(self.names)
        # split each step's test into a part on the event alone and a part naming other steps
        self.cands: Dict[str, List[Tuple[Tuple, int, Any]]] = {}
        self.dep_test: Dict[str, List[Any]] = {}
        for s in steps:
            own, dep = [], []
            for c in conjuncts(s.test):
                (dep if names_in(c) & stepnames - {s.name} else own).append(c)
            self.dep_test[s.name] = dep
            test = None
            for c in own:
                test = c if test is None else And(test, c)
            self.own_test = getattr(self, "own_test", {})
            self.own_test[s.name] = test
            cands = []
            if s.name in self.nonevent:
                self.cands[s.name] = []
                continue
            for i, e in enumerate(ctx.ev):
                r = self.E.event_test(s.type, e, test, self.base_env)
                if r is not False:
                    cands.append((e.key, i, r))
            self.cands[s.name] = cands
        self.ckeys = {k: [c[0] for c in v] for k, v in self.cands.items()}
        # roles of list steps (see docs/interpreter.md, "How a pattern is matched")
        self.default = {s.name: s.after is None and s.before is None and s.name not in self.nonevent
                        for s in steps}
        self.kind: Dict[str, str] = {}
        for i, s in enumerate(steps):
            if s.name in self.nonevent:
                self.kind[s.name] = "nonevent"
                continue
            if not s.repeated:
                self.kind[s.name] = "plain"
                continue
            has_lower = s.after is not None or any(x.name not in self.nonevent for x in steps[:i])
            has_upper = s.before is not None or self.next_default(i) is not None
            self.kind[s.name] = ("first" if not has_lower else "last" if not has_upper else "derived")
            if self.kind[s.name] == "last" and pat.within_possession:
                self.kind[s.name] = "possession"
            if self.kind[s.name] == "first" and not has_upper:
                raise EvalErr(f"{s.name}: a repeated first step needs something to end it (D-069)")
        self.where = [(c, names_in(c) & stepnames) for c in conjuncts(pat.where)]
        self.results: List[MatchResult] = []

    def next_default(self, i):
        for s in self.p.steps[i + 1:]:
            if self.default[s.name]:
                if s.repeated:
                    raise EvalErr(f"{s.name}: a repeated step right after another one is not supported yet")
                return s.name
        return None

    # bounds
    def lower(self, i, b):
        """Exclusive lower key for step i, or None if not known yet."""
        s = self.p.steps[i]
        if s.after is not None:
            if not names_in(s.after) & set(self.names) <= set(b):
                return None
            v = self.ctx.inst_of(self.E.ev(s.after, {**self.base_env, **b}))
            return None if v is None or v is UNKNOWN else v.key
        keys = [e.key for n in self.names[:i] if n in b and n not in self.nonevent
                for e in (b[n] if isinstance(b[n], list) else [b[n]])]
        return max(keys) if keys else None

    def upper(self, i, b):
        s = self.p.steps[i]
        if s.before is not None:
            if not names_in(s.before) & set(self.names) <= set(b):
                return None
            v = self.ctx.inst_of(self.E.ev(s.before, {**self.base_env, **b}))
            return None if v is None or v is UNKNOWN else v.key
        nd = self.next_default(i)
        if nd is None or nd not in b:
            return None
        return b[nd].key

    def run(self) -> List[MatchResult]:
        self.bind(0, {}, {}, True, None, None)
        return self.select()

    def ok_period_possession(self, e: Event, period, poss):
        if period is not None and e.period != period:
            return False
        if self.p.within_possession and poss is not None and self.ctx.poss_of[self.ctx.idx[e.id]] != poss:
            return False
        return True

    def bind(self, i, b, firsts, truth, period, poss):
        steps = self.p.steps
        if i == len(steps):
            b2, truth2 = self.materialize(b, firsts, truth, period, poss)
            if b2 is None or len(b2) < len(steps):
                return
            for c, deps in self.where:
                truth2 = t_and(truth2, self.where_truth(c, b2))
                if truth2 is False:
                    return
            for st in steps:     # an AFTER / BEFORE read from an uncertain end of a list
                if reads_uncertain_end([st.after, st.before], b2):
                    truth2 = t_and(truth2, UNKNOWN)
            for st in steps:     # step tests naming later steps (checked now that all are bound)
                if not st.repeated:
                    for c in self.dep_test[st.name]:
                        truth2 = t_and(truth2, self.E.truth(c, {**self.base_env, **b2, "__self__": b2[st.name]}))
                if truth2 is False:
                    return
            if not self.order_ok(b2):
                return
            self.results.append(self.result(b2, truth2))
            return
        s = steps[i]
        kind = self.kind[s.name]
        if kind in ("derived", "possession"):
            self.bind(i + 1, b, firsts, truth, period, poss)
            return
        if kind == "nonevent":
            for v, r in self.nonevent_cands(s, b):
                vp = v.period if isinstance(v, (Ivl, Poss)) else None
                if period is not None and vp is not None and vp != period:
                    continue
                t = t_and(truth, r)
                for c in self.dep_test[s.name]:
                    if names_in(c) & set(self.names) - {s.name} <= set(b):
                        t = t_and(t, self.E.truth(c, {**self.base_env, **b, s.name: v, "__self__": v}))
                if t is False:
                    continue
                nb = {**b, s.name: v}
                np_ = period if period is not None else vp
                b2, t2 = self.materialize(nb, firsts, t, np_, poss)
                if b2 is None:
                    continue
                t2 = self.check_where(b2, t2)
                if t2 is False:
                    continue
                self.bind(i + 1, b2, firsts, t2, np_, poss)
            return
        lo = self.lower(i, b) if kind != "first" else None
        cands = self.cands[s.name]
        start = bisect.bisect_right(self.ckeys[s.name], lo) if lo is not None else 0
        for key, idx, r in cands[start:]:
            e = self.ctx.ev[idx]
            if period is not None and e.period > period:
                break
            if not self.ok_period_possession(e, period, poss):
                continue
            t = t_and(truth, r)
            for c in self.dep_test[s.name]:
                if names_in(c) & set(self.names) - {s.name} <= set(b):
                    t = t_and(t, self.E.truth(c, {**self.base_env, **b, s.name: e, "__self__": e}))
            if t is False:
                continue
            p_poss = poss if poss is not None or not self.p.within_possession else self.ctx.poss_of[idx]
            if kind == "plain":
                nb, nf = {**b, s.name: e}, firsts
            elif kind == "first":
                nb, nf = b, {**firsts, s.name: e}
            else:   # last
                nb, nf = b, {**firsts, s.name + "#last": e}
            b2, t2 = self.materialize(nb, nf, t, e.period, p_poss)
            if b2 is None:
                continue
            t2 = self.check_where(b2, t2)
            if t2 is False:
                continue
            self.bind(i + 1, b2, nf, t2, e.period, p_poss)

    def nonevent_cands(self, s: Step, b):
        """Candidates for a player, possession or state step, with the value of its own test."""
        kind = self.nonevent[s.name]
        env = {**self.base_env, **b}
        test = self.own_test[s.name]
        if kind == "state":
            d = self.ctx.defs[s.type]
            args = [self.E.ev(a, env) for a in s.args]
            yield from self.E.call_def(d, args, env).bindings()
            return
        items = ([Pl(pid, team) for pid, team in sorted(self.ctx.team_of.items(), key=lambda kv: str(kv[0]))]
                 if kind == "player" else self.ctx.poss)
        for v in items:
            r = True if test is None else self.E.truth(test, {**env, "__self__": v})
            if r is not False:
                yield v, r

    def materialize(self, b, firsts, truth, period, poss):
        """Fill in list steps whose bounds are now known; None if one fails its minimum."""
        b = dict(b)
        changed = True
        while changed:
            changed = False
            for i, s in enumerate(self.p.steps):
                if not s.repeated or s.name in b:
                    continue
                kind = self.kind[s.name]
                if kind == "first":
                    if s.name not in firsts:
                        continue
                    lo_key, lo_incl = firsts[s.name].key, True
                else:
                    if kind == "possession" and (poss is None or (
                            s.after is None and not set(self.names[:i]) <= set(b))):
                        continue
                    lo_key, lo_incl = self.lower(i, b), False
                    if lo_key is None and (s.after is not None or i > 0):
                        continue
                if kind == "last":
                    if s.name + "#last" not in firsts:
                        continue
                    hi_key, hi_incl = firsts[s.name + "#last"].key, True
                elif kind == "possession":
                    hi_key, hi_incl = self.ctx.keys[self.ctx.poss[poss].end_idx - 1], True
                else:
                    hi_key, hi_incl = self.upper(i, b), False
                    if hi_key is None:
                        continue
                keys = self.ckeys[s.name]
                a = bisect.bisect_left(keys, lo_key) if lo_incl else bisect.bisect_right(keys, lo_key)
                z = bisect.bisect_right(keys, hi_key) if hi_incl else bisect.bisect_left(keys, hi_key)
                members = Matched()
                for key, idx, r in self.cands[s.name][a:z]:
                    e = self.ctx.ev[idx]
                    if period is not None and e.period != period:
                        return None, False
                    if self.p.within_possession and poss is not None and self.ctx.poss_of[idx] != poss:
                        return None, False
                    for c in self.dep_test[s.name]:
                        r = t_and(r, self.where_truth(c, {**b, "__self__": e}))
                    if r is False:
                        continue
                    members.append(e)
                    if r is UNKNOWN:
                        members.maybe.add(id(e))
                if len(members) < s.min:
                    return None, False
                if len(members) - len(members.maybe) < s.min:
                    truth = t_and(truth, UNKNOWN)
                b[s.name] = members
                changed = True
        return b, truth

    def where_truth(self, c, b):
        env = {**self.base_env, **b}
        return UNKNOWN if reads_uncertain_end(c, env) else self.E.truth(c, env)

    def check_where(self, b, truth):
        have = set(b)
        for c, deps in self.where:
            if deps and deps <= have:
                truth = t_and(truth, self.where_truth(c, b))
                if truth is False:
                    return False
        return truth

    def order_ok(self, b):
        """D-047: a step without AFTER/BEFORE comes after every event of every earlier step."""
        seen_max = None
        for s in self.p.steps:
            if s.name in self.nonevent:
                continue
            evs = b[s.name] if isinstance(b[s.name], list) else [b[s.name]]
            if self.default[s.name] and seen_max is not None and evs and min(e.key for e in evs) <= seen_max:
                return False
            if evs:
                m = max(e.key for e in evs)
                seen_max = m if seen_max is None else max(seen_max, m)
        return True

    def result(self, b, truth) -> MatchResult:
        env = {**self.base_env, **b}
        r = self.p.result
        clip = None
        if r.kind in ("clip", "instant"):
            vals = [self.ctx.inst_of(self.E.ev(a, env)) for a in r.args]
            if r.kind == "instant":
                vals = vals * 2
            if all(isinstance(v, Inst) for v in vals):
                per = vals[0].period
                end = self.ctx.period_end.get(per, vals[1].t)
                clip = (per, max(0.0, vals[0].t), min(end, vals[1].t))
        else:
            span = []
            for n in r.args:
                v = b[n]
                for x in (v if isinstance(v, list) else [v]):
                    if isinstance(x, Event):
                        span += [(x.period, x.t)] * 2
                    elif isinstance(x, Ivl):
                        span += [(x.period, x.start), (x.period, x.end)]
                    elif isinstance(x, Poss):
                        span += [(x.period, x.start.t), (x.period, x.end.t)]
            if span:
                clip = (span[0][0], min(t for _, t in span), max(t for _, t in span))
        return MatchResult(self.p.name, self.ctx.m.us.name, truth, b, clip, self.side)

    def select(self) -> List[MatchResult]:
        """D-033: one match per ending event (true before unknown, then earliest start, then
        lowest seq per step), then one per start event (true first, then earliest ending event)."""
        def rank(m: MatchResult):
            seqs = []
            for n in self.names:
                v = m.bindings[n]
                seqs.append(v[0].seq if isinstance(v, list) and v else v.seq if isinstance(v, Event) else -1)
            return (0 if m.truth is True else 1, m.start, seqs)
        best: Dict[Any, MatchResult] = {}
        for m in self.results:
            k = repr(m.end_key)
            if k not in best or rank(m) < rank(best[k]):
                best[k] = m
        by_start: Dict[Tuple, MatchResult] = {}
        for m in best.values():
            k = m.start
            old = by_start.get(k)
            if old is None or (m.truth is not True, m.end_key[0]) < (old.truth is not True, old.end_key[0]):
                by_start[k] = m
        return sorted(by_start.values(), key=lambda m: m.start)


def run_pattern(m: Match, prog: Program, pat: Pattern) -> List[MatchResult]:
    ctx = Context(m, prog)
    out = []
    for side in (pat.sides[1] if pat.sides else [None]):
        out += PatternRun(ctx, pat, side).run()
    return out
