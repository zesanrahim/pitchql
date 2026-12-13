"""Shared data model (docs/semantics.md section 1). Every source loader fills these.

Coordinates are canonical (1.6): metres, origin at the centre spot, +x toward the
goal US attacks, +y is US's attacking left. Time is the game clock (1.7).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

Point = Tuple[float, float]
US, OPP = "US", "OPP"

HALF_X, HALF_Y = 52.5, 34.0
PITCH: List[Point] = [(-HALF_X, -HALF_Y), (HALF_X, -HALF_Y), (HALF_X, HALF_Y), (-HALF_X, HALF_Y)]


class _Unknown:
    """A value the source should have but does not (D-022). Conditions on it are unknown."""
    _inst = None

    def __new__(cls):
        if cls._inst is None:
            cls._inst = super().__new__(cls)
        return cls._inst

    def __repr__(self):
        return "UNKNOWN"

    def __bool__(self):
        raise TypeError("UNKNOWN has no truth value; check `is UNKNOWN` first")


UNKNOWN = _Unknown()


@dataclass
class Team:
    id: Any
    name: Optional[str]
    side: str  # "home" | "away"


@dataclass
class Period:
    n: int
    start: float  # game-clock seconds (always 0.0 for StatsBomb)
    end: float


@dataclass
class Event:
    """1.4 / D-020. `team` is a role, fixed by the run's US binding (D-003)."""
    id: str
    type: str                     # shared vocabulary (D-019), e.g. "pass", "pressure"
    team: str                     # US | OPP
    player: Any                   # player id, or None
    period: int
    t: float                      # seconds since the start of the period (1.7)
    seq: int                      # tie-break inside equal t (1.7)
    location: Any = None          # Point | None (does not apply) | UNKNOWN
    end_location: Any = None
    outcome: Optional[str] = None  # "succeeded" | "failed" | None (not applicable)
    recipient: Any = None
    restart: Optional[str] = None  # "open_play" | corner | free_kick | throw_in | goal_kick | kick_off | penalty
    subtype: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)  # source-specific; never used by the language

    @property
    def key(self) -> Tuple[int, float, int]:
        """Total order for sequencing (1.7)."""
        return (self.period, self.t, self.seq)


@dataclass
class PlayerPos:
    team: str                     # US | OPP
    loc: Any                      # Point | UNKNOWN
    player: Any = None            # None in 360 frames, except the actor
    actor: bool = False
    keeper: bool = False


@dataclass
class Frame:
    """1.5 / D-023. `seen` is a polygon; [] means nothing seen (every position condition unknown)."""
    kind: str                     # "freeze" | "tracking"
    period: int
    t: float
    ball: Any                     # Point | UNKNOWN
    seen: List[Point]
    players: List[PlayerPos]
    note: Optional[str] = None    # why a frame was blanked, if it was


@dataclass
class LineupChange:
    """Who is on the pitch changes at its place in the event order (D-016)."""
    key: Tuple[int, float, int]
    team: str
    off: Any = None
    on: Any = None
    on_keeper: bool = False


@dataclass
class Match:
    id: Any
    source: str
    home: Team
    away: Team
    us: Team                      # the run's binding (D-003)
    periods: List[Period]
    events: List[Event]
    frames360: Dict[str, Frame]   # event id -> frame
    starters: Dict[str, List[Tuple[Any, bool]]]   # role -> [(player id, is keeper)]
    lineup_changes: List[LineupChange]
    meta: Dict[str, Any] = field(default_factory=dict)
    tracking: Optional["Tracking"] = None          # IDSSE or Metrica, 25 Hz (1.5)
    pitch: Tuple[float, float] = (105.0, 68.0)     # length, width in metres (1.6, D-040)

    def players(self, role: str, key: Tuple[int, float, int]) -> Dict[Any, bool]:
        """players(R, t) (1.3): {player id: is keeper} on the pitch for an event at `key`.
        A change applies from the next event in the order (D-016), so changes at `key`
        itself are excluded."""
        on = dict(self.starters[role])
        for c in self.lineup_changes:
            if c.key >= key:
                break
            if c.team != role:
                continue
            if c.off is not None:
                on.pop(c.off, None)
            if c.on is not None:
                on[c.on] = c.on_keeper
        return on


# ---------- geometry helpers ----------

def inside(poly: List[Point], p: Point) -> bool:
    """Point in polygon (ray casting); boundary counts as inside within 1e-9."""
    if not poly:
        return False
    x, y = p
    n = len(poly)
    hit = False
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if min(y1, y2) <= y <= max(y1, y2) and min(x1, x2) <= x <= max(x1, x2):
            cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
            if abs(cross) < 1e-9:
                return True
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xi:
                hit = not hit
    return hit


# ---------- 25 Hz tracking (1.5, 1.6, 1.7) ----------

class TrackPeriod:
    """One period of tracking, stored as columns so a 90-minute match fits in memory.

    Coordinates are centred metres in the source's absolute direction; `Tracking`
    turns them into canonical coordinates for the run's US binding. NaN = no position.
    """

    def __init__(self, n: int, t0: float, hz: float, ball_x, ball_y,
                 players: Dict[Any, Tuple[str, bool, Any, Any]]):
        self.n = n
        self.t0 = t0              # game-clock t of frame 0 (1.7)
        self.hz = hz
        self.ball_x, self.ball_y = ball_x, ball_y
        self.players = players    # id -> (side "home"/"away", keeper, xs, ys)
        self.size = len(ball_x)
        # on the pitch from first to last frame with a position (1.3); NaN inside = unknown
        self.span: Dict[Any, Tuple[int, int]] = {}
        for pid, (_, _, xs, _) in players.items():
            idx = [i for i, v in enumerate(xs) if v == v]
            if idx:
                self.span[pid] = (idx[0], idx[-1])

    def t(self, i: int) -> float:
        return self.t0 + i / self.hz

    def index_at(self, t: float) -> Optional[int]:
        """The last frame at or before t (1.7), or None before the first frame."""
        i = int(math.floor((t - self.t0) * self.hz + 1e-6))
        if i < 0:
            return None
        return min(i, self.size - 1)


class Tracking:
    """All periods of a tracking source, seen from one US binding (D-003)."""

    def __init__(self, periods: Dict[int, TrackPeriod], us_side: str, us_attacks_plus: Dict[int, bool]):
        self.periods = periods
        self.us_side = us_side
        self.sign = {n: (1.0 if plus else -1.0) for n, plus in us_attacks_plus.items()}

    def rebind(self, us_side: str) -> "Tracking":
        flip = us_side != self.us_side
        return Tracking(self.periods, us_side,
                        {n: (s > 0) != flip for n, s in self.sign.items()})

    def frame(self, period: int, i: int) -> Frame:
        tp = self.periods[period]
        s = self.sign[period]
        bx, by = tp.ball_x[i], tp.ball_y[i]
        ball = (s * bx, s * by) if bx == bx and by == by else UNKNOWN
        players = []
        for pid, (side, keeper, xs, ys) in tp.players.items():
            span = tp.span.get(pid)
            if span is None or not span[0] <= i <= span[1]:
                continue                      # off the pitch: not listed (1.5)
            x, y = xs[i], ys[i]
            loc = (s * x, s * y) if x == x and y == y else UNKNOWN
            players.append(PlayerPos(US if side == self.us_side else OPP, loc, player=pid,
                                     keeper=keeper))
        return Frame("tracking", period, tp.t(i), ball, list(PITCH), players)

    def frame_at(self, period: int, t: float) -> Optional[Frame]:
        tp = self.periods.get(period)
        i = tp.index_at(t) if tp else None
        return None if i is None else self.frame(period, i)

    def count(self) -> int:
        return sum(tp.size for tp in self.periods.values())
