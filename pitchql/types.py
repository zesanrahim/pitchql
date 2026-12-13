"""Static checks (docs/semantics.md section 2). A query that fails here is not run.

Types are plain strings. "Any" is used where the draft type system does not fix a type
yet (definition parameters); it matches everything, so the checker never rejects a
query for a reason section 2 does not state.
"""
from __future__ import annotations

from typing import Dict, List

from .syntax import (Abs, Absent, And, Attr, Bin, Call, Cmp, Define, Filter, In, Name, Not,
                     Num, Of, Or, Pattern, Program, Quant, SetLit, ZoneRef, show)

UNIT_TYPE = {"": "Number", "m": "Distance", "s": "Duration", "m/s": "Speed", "deg": "Angle"}
MEASURES = {"Number", "Distance", "Duration", "Speed", "Angle"}
EVENT_FIELDS = {"location": "Location", "end_location": "Location", "t": "Instant", "team": "Role",
                "type": "Symbol", "restart": "Symbol", "outcome": "Symbol", "subtype": "Symbol",
                "player": "Player", "recipient": "Player", "period": "Number"}
PLAYERPOS_FIELDS = {"x": "Distance", "y": "Distance", "loc": "Location", "keeper": "Truth",
                    "actor": "Truth", "team": "Role", "ball": "Location"}
ATTRS = {
    "Location": {"x": "Distance", "y": "Distance"},
    "Velocity": {"x": "Speed", "y": "Speed"},
    "Possession": {"team": "Role", "start": "Instant", "end": "Instant", "first": "Event", "last": "Event"},
    "Interval": {"start": "Instant", "end": "Instant"},
    "Instant": {"period": "Number", "clock": "Duration"},   # proposed, see docs/interpreter.md
    "List": {"first": "Event", "last": "Event"},
    "Player": {"team": "Role"},
    "PlayerPos": PLAYERPOS_FIELDS,
    "Event": EVENT_FIELDS,
}
ZONES = {"DefThird", "MidThird", "AttThird", "OwnHalf", "OppHalf", "Left", "Centre", "Right",
         "LeftBuildupThird", "RightBuildupThird", "Pitch"}
# builtin -> (argument types, result). "Measure" = any measure, returned as given.
BUILTINS = {
    "players": (["Role", "Instant"], "PlayerSet"),
    "gameclock": (["Instant"], "Instant"),
    "distance": (["Location", "Location"], "Distance"),
    "speed": (["Player"], "Speed"),
    "velocity": (["Player"], "Velocity"),
    "angle_from_straight_back": (["Event"], "Angle"),
    "possession": (["Event"], "Possession"),
    "same_possession": (["Event", "Event"], "Truth"),
    "change_of_holder": (["Event"], "Truth"),
    "controlling": (["Event"], "Truth"),
    "carrier": (["Instant"], "Player"),
    "has_ball": (["Any"], "Truth"),
    "keeper": (["Player", "Instant"], "Truth"),
    "next": (["Event"], "Event"),
    "prev": (["Event"], "Event"),
    "ball": (["Instant"], "Location"),
    "score": (["Role", "Instant"], "Number"),
    "closing_speed": (["Player", "Player"], "Speed"),
    "position": (["Player", "Instant"], "Location"),     # D-061
    "opposite": (["Zone"], "Zone"),
}
# event types a step may name: the shared vocabulary (D-019) plus the other StatsBomb types
EVENT_TYPES = {"event", "pass", "shot", "duel", "recovery", "interception", "foul", "foul_won",
               "pressure", "carry", "receipt", "dribble", "miscontrol", "substitution", "goalkeeper",
               "clearance", "block", "dispossessed", "dribbled_past", "fifty_fifty", "shield", "error",
               "offside", "own_goal_for", "own_goal_against", "injury_stoppage", "half_start",
               "half_end", "player_on", "player_off", "tactical_shift", "starting_xi", "bad_behaviour",
               "referee_ball_drop", "camera_on", "camera_off", "controlling"}
TRACKING_ONLY = {"speed", "velocity", "carrier", "has_ball", "closing_speed", "position"}


class TypeErr(Exception):
    pass


def norm(s: str) -> str:
    return s.lower().replace("_", "")


def fits(have: str, want: str) -> bool:
    if "Any" in (have, want) or have == want:
        return True
    if want == "Instant" and have == "Event":       # an event stands for its instant
        return True
    if want == "Player" and have == "PlayerPos":
        return True
    if want == "Location" and have in ("Player", "PlayerPos"):   # a player stands for its position at the frame (P05)
        return True
    return False


class Checker:
    def __init__(self, prog: Program):
        self.defs: Dict[str, Define] = {}
        for d in prog.defines:
            if d.name in self.defs:
                raise TypeErr(f"line {d.line}: {d.name} is defined twice")
            self.defs[d.name] = d
        self.errors: List[str] = []
        self.zones = set()
        for z in prog.zones:
            if z.name in ZONES or z.name in self.zones or z.name in self.defs:
                self.err(z, f"zone {z.name}: that name is already used")
            self.zones.add(z.name)
            self.zone_cond(z.cond)
        self._def_types: Dict[str, str] = {}
        self._visiting: List[str] = []

    def err(self, node, msg):
        self.errors.append(f"line {getattr(node, 'line', 0)}: {msg}")
        return "Any"

    # --- zones (D-068) ---
    def zone_cond(self, n):
        """Only <= and >= joined by AND / OR, so the zone is closed (1.9)."""
        if isinstance(n, (And, Or)):
            self.zone_cond(n.left)
            self.zone_cond(n.right)
        elif isinstance(n, Cmp) and n.op in ("<=", ">="):
            for side in (n.left, n.right):
                if self.zone_value(side) != "Distance":
                    self.err(n, f"`{show(n)}`: a zone compares distances")
        else:
            self.err(n, f"`{show(n)}`: a zone uses only <=, >=, AND and OR")

    def zone_value(self, n):
        if isinstance(n, Num):
            return UNIT_TYPE[n.unit]
        if isinstance(n, Name) and n.id in ("x", "y"):
            return "Distance"
        if isinstance(n, Abs):
            return self.zone_value(n.expr)
        if isinstance(n, Call) and n.fn == "abs" and len(n.args) == 1:
            return self.zone_value(n.args[0])
        if isinstance(n, Bin):
            types = (self.zone_value(n.left), self.zone_value(n.right))
            if n.op in ("+", "-") and types[0] == types[1]:
                return types[0]
            if n.op == "*" and "Number" in types:
                return types[0] if types[1] == "Number" else types[1]
            if n.op == "/" and types[1] == "Number":
                return types[0]
        return self.err(n, f"`{show(n)}`: a zone can only use x, y and literal values")

    # --- definitions ---
    def def_type(self, name: str) -> str:
        if name in self._def_types:
            return self._def_types[name]
        if name in self._visiting:
            raise TypeErr(f"{name} uses itself (D-037)")
        d = self.defs[name]
        self._visiting.append(name)
        env = {p: "Any" for p in d.params}
        if d.state:
            env.setdefault("t", "Instant")   # in a STATE, t is the frame's instant (proposed)
            self.truth(d.body, env)
            self.expect(d.min_len, env, "Duration")
            if d.bridge is not None:
                self.expect(d.bridge, env, "Duration")
            t = "IntervalList"
        else:
            t = self.type(d.body, env)
        self._visiting.pop()
        self._def_types[name] = t
        return t

    def is_event_test(self, name: str) -> bool:
        d = self.defs.get(name)
        return d is not None and not d.state and len(d.params) == 1 and self.def_type(name) in ("Truth", "Any")

    # --- patterns ---
    def pattern(self, p: Pattern):
        env: Dict[str, str] = {}
        if p.sides:
            env[p.sides[0]] = "Zone"
        for st in p.steps:
            if st.name in env:
                self.err(st, f"step name {st.name} is used twice")
            kind = self.step_kind(st)
            if kind != "Event" and (st.after is not None or st.before is not None):
                self.err(st, f"{st.name}: AFTER and BEFORE are for event steps only (D-067)")
            if kind != "Interval" and st.args:
                self.err(st, f"{st.name}: `{show(st.args[0])}` is not a test; only a state step takes arguments")
            senv = dict(env)
            if kind == "Event":
                senv["__self__"] = "Event"
            elif kind == "Player":
                senv["__self__"] = "PlayerPos"
            elif kind == "Possession":
                senv["__self__"] = "Possession"
            for a in st.args:
                self.type(a, env)
            if st.test is not None:
                self.truth(st.test, senv)
            env[st.name] = "List" if st.repeated else kind
        first = p.steps[0]      # a repeated first step needs something to end it (4.2)
        if first.repeated and first.after is None and first.before is None and \
                not any(x.after is None and x.before is None for x in p.steps[1:]):
            self.err(first, f"{first.name}: nothing ends this repeated step; give it BEFORE, "
                            "or follow it with a step that has no AFTER or BEFORE")
        for st in p.steps:   # AFTER / BEFORE may name later steps (P01: BEFORE bp)
            for b in (st.after, st.before):
                if b is not None:
                    self.expect(b, env, "Instant")
        if p.where is not None:
            self.truth(p.where, env)
        if p.result.kind in ("clip", "instant"):
            for a in p.result.args:
                self.expect(a, env, "Instant")
        else:
            for n in p.result.args:
                if n not in env:
                    self.err(p, f"RETURN names {n}, which is not a step")

    def step_kind(self, st) -> str:
        if st.type == "player":
            return "Player"
        if st.type == "possession":
            return "Possession"
        d = self.defs.get(st.type)
        if d is not None and d.state:
            if st.repeated:
                self.err(st, f"{st.name}: a state step cannot repeat")
            return "Interval"
        if d is not None and not self.is_event_test(st.type):
            self.err(st, f"{st.type} is not an event test (it gives {self.def_type(st.type)})")
        if d is None and norm(st.type) not in {norm(x) for x in EVENT_TYPES}:
            self.err(st, f"{st.name}: unknown event type {st.type}")
        return "Event"

    # --- expressions ---
    def truth(self, n, env):
        t = self.type(n, env)
        if not fits(t, "Truth"):
            self.err(n, f"`{show(n)}` is a {t}, not a condition")

    def expect(self, n, env, want):
        t = self.type(n, env)
        if not fits(t, want):
            self.err(n, f"`{show(n)}` is a {t}, expected a {want}")
        return t

    def type(self, n, env) -> str:
        if isinstance(n, Num):
            return UNIT_TYPE[n.unit]
        if isinstance(n, Name):
            return self.name(n, env)
        if isinstance(n, ZoneRef):
            if n.name not in ZONES | self.zones:
                return self.err(n, f"`{show(n)}`: unknown zone {n.name}")
            if n.role not in ("US", "OPP"):
                return self.err(n, f"`{show(n)}`: a zone's view is US or OPP")
            return "Zone"
        if isinstance(n, Attr):
            return self.attr(n, env)
        if isinstance(n, Call):
            return self.call(n, env)
        if isinstance(n, SetLit):
            for a in n.items:
                self.type(a, env)
            return "Set"
        if isinstance(n, Bin):
            return self.binop(n, env)
        if isinstance(n, Abs):
            t = self.type(n.expr, env)
            if t not in MEASURES | {"Any"}:
                self.err(n, f"|...| needs a measure, got {t}")
            return t
        if isinstance(n, Cmp):
            l, r = self.type(n.left, env), self.type(n.right, env)
            if n.op in ("<", "<=", ">", ">="):
                if not (l in MEASURES | {"Instant", "Any"} and r in MEASURES | {"Instant", "Any"}):
                    self.err(n, f"`{show(n)}`: cannot order a {l} and a {r}")
                elif "Any" not in (l, r) and l != r:
                    hint = " (a number needs its unit, D-035)" if "Number" in (l, r) else ""
                    self.err(n, f"`{show(n)}`: compares a {l} with a {r}{hint}")
            elif "Any" not in (l, r) and l != r and not ({l, r} <= {"Symbol", "Role"}) \
                    and not ({l, r} <= {"Player", "PlayerPos"}) and not ({l, r} <= {"Event", "Instant"}):
                self.err(n, f"`{show(n)}`: compares a {l} with a {r}")
            return "Truth"
        if isinstance(n, In):
            l, r = self.type(n.left, env), self.type(n.right, env)
            if r == "Zone" and not fits(l, "Location"):
                self.err(n, f"`{show(n)}`: only a location can be IN a zone, got {l}")
            elif r == "Interval" and not fits(l, "Instant"):
                self.err(n, f"`{show(n)}`: only an instant can be IN an interval")
            elif r not in ("Zone", "Set", "Interval", "Any"):
                self.err(n, f"`{show(n)}`: right side of IN must be a zone, interval or {{...}}, got {r}")
            return "Truth"
        if isinstance(n, (And, Or)):
            self.truth(n.left, env)
            self.truth(n.right, env)
            return "Truth"
        if isinstance(n, Not):
            self.truth(n.expr, env)
            return "Truth"
        if isinstance(n, Quant):
            st = self.type(n.set, env)
            elem = {"List": "Event", "PlayerSet": "PlayerPos", "IntervalList": "Interval"}.get(st)
            if elem is None and st != "Any":
                return self.err(n, f"{n.kind} needs a list or player set, got {st}")
            self.truth(n.cond, {**env, n.var: elem or "Any"})
            return "Truth"
        if isinstance(n, Absent):
            self.expect(n.frm, env, "Instant")
            self.expect(n.to, env, "Instant")
            if n.test is not None:
                self.truth(n.test, {**env, "__self__": "Event", n.var: "Event"})
            return "Truth"
        if isinstance(n, (Filter, Of)):
            return self.err(n, f"`{show(n)}` can only be an argument of count, max, min, mean, sum, lowest, highest")
        return self.err(n, f"cannot type `{show(n)}`")

    def name(self, n: Name, env) -> str:
        if n.id in env:
            return env[n.id]
        me = env.get("__self__")
        if me == "Event" and n.id in EVENT_FIELDS:
            return EVENT_FIELDS[n.id]
        if me == "Event" and n.id == "angle_from_straight_back":
            return "Angle"
        if me in ("PlayerPos",) and n.id in PLAYERPOS_FIELDS:
            return PLAYERPOS_FIELDS[n.id]
        if me == "Possession" and n.id in ATTRS["Possession"]:
            return ATTRS["Possession"][n.id]
        if n.id in ("US", "OPP"):
            return "Role"
        if n.id in ZONES or n.id in self.zones:
            return "Zone"
        if n.id in self.defs:
            d = self.defs[n.id]
            if d.params:
                return self.err(n, f"{n.id} needs {len(d.params)} argument(s)")
            return self.def_type(n.id)
        return "Symbol"   # enumeration values: open_play, succeeded, Pressure, ...

    def attr(self, n: Attr, env) -> str:
        t = self.type(n.obj, env)
        if t == "Any":
            return "Any"
        if t == "List" and n.name not in ATTRS["List"]:
            return self.err(n, f"`{show(n)}`: {show(n.obj)} is a list (a repeated step); write "
                               f"{show(n.obj)}.first, {show(n.obj)}.last, EXISTS or ALL (2.4)")
        if t == "Event" and n.name in ("first", "last", "start", "end"):
            return self.err(n, f"`{show(n)}`: {show(n.obj)} is one event, not a list")
        table = ATTRS.get(t)
        if table is None or n.name not in table:
            return self.err(n, f"`{show(n)}`: a {t} has no part {n.name!r}")
        return table[n.name]

    def call(self, n: Call, env) -> str:
        f = n.fn
        if f == "count":
            if len(n.args) != 1:
                return self.err(n, "count takes one argument")
            self.set_type(n.args[0], env)
            return "Number"
        if f in ("lowest_line", "highest_line"):          # D-062
            if len(n.args) != 4 or not isinstance(n.args[3], Of):
                return self.err(n, f"{f}(n, gap, min, measure OF set)")
            self.expect(n.args[0], env, "Number")
            self.expect(n.args[1], env, "Distance")
            self.expect(n.args[2], env, "Number")
            elem = self.set_type(n.args[3].set, env)
            m = self.type(n.args[3].measure, {**env, "__self__": elem})
            if m != "Distance" and m != "Any":
                self.err(n, f"{f} of a {m}: needs a coordinate (Distance)")
            return "Distance"
        if f in ("max", "min", "mean", "sum", "lowest", "highest"):
            args = n.args
            if f in ("lowest", "highest"):
                if len(args) != 2:
                    return self.err(n, f"{f}(n, measure OF set)")
                self.expect(args[0], env, "Number")
                args = args[1:]
            if len(args) != 1 or not isinstance(args[0], Of):
                return self.err(n, f"{f} needs `measure OF set`")
            elem = self.set_type(args[0].set, env)
            m = self.type(args[0].measure, {**env, "__self__": elem})
            if m not in MEASURES | {"Any"}:
                self.err(n, f"{f} of a {m}: needs a measure")
            return m
        if f == "abs":
            t = self.type(n.args[0], env) if n.args else "Any"
            return t
        if f in BUILTINS:
            want, out = BUILTINS[f]
            if len(n.args) != len(want):
                return self.err(n, f"{f} takes {len(want)} argument(s), got {len(n.args)}")
            for a, w in zip(n.args, want):
                self.expect(a, env, w)
            return out
        if f in self.defs:
            d = self.defs[f]
            if len(n.args) != len(d.params):
                return self.err(n, f"{f} takes {len(d.params)} argument(s), got {len(n.args)}")
            for a in n.args:
                self.type(a, env)
            return self.def_type(f)
        return self.err(n, f"unknown function {f}")

    def set_type(self, n, env) -> str:
        """Type a set argument; returns its element type for filters."""
        if isinstance(n, Filter):
            elem = self.set_type(n.set, env)
            self.truth(n.cond, {**env, "__self__": elem})
            return elem
        t = self.type(n, env)
        if t == "PlayerSet":
            return "PlayerPos"
        if t == "List":
            return "Event"
        if t == "Any":
            return "Any"
        self.err(n, f"`{show(n)}` is a {t}, expected a player set or a list")
        return "Any"

    def binop(self, n: Bin, env) -> str:
        l, r = self.type(n.left, env), self.type(n.right, env)
        if "Any" in (l, r):
            return r if l == "Any" else l
        if l == "Event":
            l = "Instant"
        if r == "Event":
            r = "Instant"
        if n.op in ("+", "-"):
            if l == r == "Instant" and n.op == "-":
                return "Duration"
            if l == "Instant" and r == "Duration":
                return "Instant"
            if l == r and l in MEASURES:
                return l
            hint = " (a number needs its unit, D-035)" if "Number" in (l, r) else ""
            return self.err(n, f"`{show(n)}`: cannot {'add' if n.op == '+' else 'subtract'} a {r} "
                               f"{'to' if n.op == '+' else 'from'} a {l}{hint}")
        if n.op == "*":
            if l == "Number" and r in MEASURES:
                return r
            if r == "Number" and l in MEASURES:
                return l
            if {l, r} == {"Speed", "Duration"}:
                return "Distance"
            return self.err(n, f"`{show(n)}`: cannot multiply a {l} by a {r}")
        if n.op == "/":
            if l == r and l in MEASURES:
                return "Number"
            if r == "Number" and l in MEASURES:
                return l
            if (l, r) == ("Distance", "Duration"):
                return "Speed"
            return self.err(n, f"`{show(n)}`: cannot divide a {l} by a {r}")
        return self.err(n, f"unknown operator {n.op}")


def check(prog: Program) -> List[str]:
    """All type errors in the program (empty list = accepted)."""
    c = Checker(prog)
    for d in prog.defines:
        try:
            c.def_type(d.name)
        except TypeErr as e:
            c.errors.append(str(e))
    for p in prog.patterns:
        c.pattern(p)
    return c.errors


def uses_tracking(prog: Program, pattern: Pattern) -> List[str]:
    """Names in the pattern (or the definitions it uses) that need 25 Hz tracking."""
    defs = {d.name: d for d in prog.defines}
    found, seen = set(), set()

    def walk(n):
        if isinstance(n, list):
            for x in n:
                walk(x)
            return
        if isinstance(n, Call):
            if n.fn in TRACKING_ONLY:
                found.add(n.fn)
            if n.fn in defs and n.fn not in seen:
                seen.add(n.fn)
                d = defs[n.fn]
                if d.state:
                    found.add(f"STATE {d.name}")
                walk(d.body)
        if isinstance(n, Name) and n.id in defs and n.id not in seen:
            seen.add(n.id)
            walk(defs[n.id].body)
        if hasattr(n, "__dataclass_fields__"):
            for k in n.__dataclass_fields__:
                v = getattr(n, k)
                if isinstance(v, (list,)) or hasattr(v, "__dataclass_fields__"):
                    walk(v)

    for st in pattern.steps:
        if st.type == "player":
            found.add("player step")
        d = defs.get(st.type)
        if d is not None and d.state:
            found.add(f"STATE {d.name}")
        if d is not None:
            walk(d.body)
        walk([st.test, st.after, st.before] + st.args)
    walk([pattern.where] + pattern.result.args)
    return sorted(found)
