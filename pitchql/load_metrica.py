"""Load one Metrica sample game (events + 25 Hz tracking) into the shared model.

Follows docs/semantics.md: canonical coordinates (1.6), game clock and total order
(1.7), on the pitch from first to last tracked frame (1.3), keeper inferred (D-014).

Usage:
    m = load_match("data/metrica", 1, us="home")
    python3 -m pitchql.load_metrica data/metrica 1      # summary + checks
"""
from __future__ import annotations

import csv
import sys
from array import array
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .model import (OPP, UNKNOWN, US, Event, LineupChange, Match, Period, Team,
                    TrackPeriod, Tracking)

L, W = 105.0, 68.0     # assumed pitch size (README); a known error source for metre thresholds (1.6)
HZ = 25.0
NAN = float("nan")

# Metrica type -> shared vocabulary (D-019). BALL LOST and BALL OUT are handled in _event.
TYPE_MAP = {"PASS": "pass", "SHOT": "shot", "RECOVERY": "recovery", "CHALLENGE": "duel",
            "FAULT RECEIVED": "foul_won", "CARD": "card"}
RESTART = {"KICK OFF": "kick_off", "FREE KICK": "free_kick", "THROW IN": "throw_in",
           "CORNER KICK": "corner", "GOAL KICK": "goal_kick", "PENALTY": "penalty"}


def _f(s: str) -> float:
    try:
        return float(s)
    except ValueError:
        return NAN


def _centre(x: float, y: float) -> Tuple[float, float]:
    """Normalised (0,0 top left) -> centred metres, +y = left when attacking +x (1.6)."""
    return (x - 0.5) * L, (0.5 - y) * W


def _read_tracking(path: Path):
    """-> side's player ids, keeper guess input, and per-period columns."""
    with open(path, newline="") as f:
        rows = csv.reader(f)
        next(rows)
        next(rows)
        head = next(rows)
        ids = [h for h in head[3:] if h]                 # Player11, Player1, ..., Ball
        data: Dict[int, Dict[str, Any]] = {}
        for r in rows:
            p = int(r[0])
            d = data.get(p)
            if d is None:
                d = data[p] = {"time0": float(r[2]), "frame0": int(r[1]),
                               "cols": {k: (array("d"), array("d")) for k in ids}}
            for j, k in enumerate(ids):
                x, y = _f(r[3 + 2 * j]), _f(r[4 + 2 * j])
                if x == x and y == y:
                    x, y = _centre(x, y)
                xs, ys = d["cols"][k]
                xs.append(x)
                ys.append(y)
    return ids, data


def _mean(v) -> float:
    vals = [a for a in v if a == a]
    return sum(vals) / len(vals) if vals else NAN


def load_match(data_dir, game: int, us: Any = "home") -> Match:
    data_dir = Path(data_dir)
    base = data_dir / f"Sample_Game_{game}_RawTrackingData"
    sides = {}
    for side, tag in (("home", "Home_Team"), ("away", "Away_Team")):
        sides[side] = _read_tracking(Path(f"{base}_{tag}.csv"))
    us_side = us if us in ("home", "away") else None
    if us_side is None:
        raise ValueError("Metrica teams are anonymised: us must be 'home' or 'away'")
    periods_n = sorted(sides["home"][1])

    # which way each side attacks in each period: by the mean x of its players (1.6, to verify)
    attacks_plus: Dict[Tuple[str, int], bool] = {}
    keeper: Dict[str, Any] = {}
    for side, (ids, data) in sides.items():
        for p in periods_n:
            cols = data[p]["cols"]
            xs = [_mean(cols[k][0]) for k in ids if k != "Ball"]
            attacks_plus[side, p] = _mean(xs) < 0
        # keeper (D-014): the player who stays deepest toward their own goal in period 1
        cols = data[periods_n[0]]["cols"]
        own = -1.0 if attacks_plus[side, periods_n[0]] else 1.0
        keeper[side] = max((k for k in ids if k != "Ball" and _mean(cols[k][0]) == _mean(cols[k][0])),
                           key=lambda k: own * _mean(cols[k][0]))

    track: Dict[int, TrackPeriod] = {}
    period_start: Dict[int, float] = {}
    for p in periods_n:
        hd = sides["home"][1][p]
        period_start[p] = hd["time0"] - 1 / HZ           # Time [s] of the period's first frame is 0.04
        players = {}
        for side, (ids, data) in sides.items():
            for k in ids:
                if k == "Ball":
                    continue
                xs, ys = data[p]["cols"][k]
                players[f"metrica-{k}"] = (side, k == keeper[side], xs, ys)
        bx, by = hd["cols"]["Ball"]
        track[p] = TrackPeriod(p, hd["time0"] - period_start[p], HZ, bx, by, players)
    tracking = Tracking(track, "home", {p: attacks_plus["home", p] for p in periods_n})
    if us_side != "home":
        tracking = tracking.rebind(us_side)

    events = _events(data_dir / f"Sample_Game_{game}_RawEventsData.csv", us_side, tracking,
                     period_start)
    starters, changes = _lineups(tracking, us_side)
    home, away = Team("Home", None, "home"), Team("Away", None, "away")
    periods = [Period(p, 0.0, track[p].t(track[p].size - 1)) for p in periods_n]
    return Match(f"metrica-{game}", "metrica", home, away, home if us_side == "home" else away,
                 periods, events, {}, starters, changes,
                 meta={"keepers": keeper, "attacks_plus": attacks_plus},
                 tracking=tracking, pitch=(L, W))


def _lineups(tr: Tracking, us_side: str):
    """Starters: on the pitch in the first frame of period 1. Changes: first or last frame
    with a position later in the match (1.3). Keyed with seq -1 so the change applies to
    every event at or after that frame's time."""
    first = min(tr.periods)
    tp0 = tr.periods[first]
    starters = {US: [], OPP: []}
    changes = []
    for pid, (side, kp, _, _) in tp0.players.items():
        role = US if side == us_side else OPP
        span = tp0.span.get(pid)
        if span and span[0] == 0:
            starters[role].append((pid, kp))
    on_before = {pid for pid, _ in starters[US] + starters[OPP]}
    for n, tp in sorted(tr.periods.items()):
        on_now = set()
        for pid, (side, kp, _, _) in tp.players.items():
            role = US if side == us_side else OPP
            span = tp.span.get(pid)
            if not span:
                continue
            if span[1] == tp.size - 1:
                on_now.add(pid)
            if span[0] > 0 or pid not in on_before:
                changes.append(LineupChange((n, tp.t(span[0]), -1), role, on=pid, on_keeper=kp))
            if span[1] < tp.size - 1:
                changes.append(LineupChange((n, tp.t(span[1] + 1), -1), role, off=pid))
        on_before = on_now
    changes.sort(key=lambda c: c.key)
    return starters, changes


def _events(path: Path, us_side: str, tr: Tracking, period_start: Dict[int, float]) -> List[Event]:
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    events: List[Event] = []
    pending_restart: Dict[str, Tuple[str, str]] = {}      # team -> (taker, restart)
    for i, r in enumerate(rows):
        typ, sub = r["Type"], r["Subtype"] or ""
        side = "home" if r["Team"] == "Home" else "away"
        role = US if side == us_side else OPP
        p = int(r["Period"])
        t = float(r["Start Time [s]"]) - period_start[p]
        frame = int(r["Start Frame"])
        s = tr.sign[p]

        def loc(x, y):
            x, y = _f(x), _f(y)
            if x != x or y != y:
                return UNKNOWN
            cx, cy = _centre(x, y)
            return (s * cx, s * cy)

        if typ == "SET PIECE":     # the restart belongs to the taker's next event (often a few frames later)
            pending_restart[side] = (r["From"], RESTART.get(sub, sub.lower().replace(" ", "_")))
            continue
        restart = "open_play"
        pr = pending_restart.pop(side, None)
        if pr and pr[0] == r["From"]:
            restart = pr[1]
        subtype, outcome, recipient = None, None, None
        parts = set(sub.split("-")) if sub else set()
        if typ == "PASS":
            name, outcome = "pass", "succeeded"
            recipient = f"metrica-{r['To']}" if r["To"] else None
            subtype = "cross" if "CROSS" in parts else None
            if "CLEARANCE" in parts:
                name = "clearance"
            if "GOAL KICK" in parts:
                restart = "goal_kick"
        elif typ in ("BALL LOST", "BALL OUT"):
            # the touch that lost the ball: a failed pass if it went somewhere, else a miscontrol
            if "CLEARANCE" in parts:
                name, outcome = "clearance", "failed"
            elif r["End X"] not in ("", "NaN") or typ == "BALL OUT" or "CROSS" in sub:
                name, outcome = "pass", "failed"
                subtype = "cross" if "CROSS" in sub else None
            else:
                name, outcome = "miscontrol", None
            if "GOAL KICK" in sub:
                restart = "goal_kick"
        elif typ == "SHOT":
            name = "shot"
            outcome = "succeeded" if "GOAL" in parts else "failed"
        elif typ == "RECOVERY":
            name, outcome = "recovery", "succeeded"
            subtype = "interception" if "INTERCEPTION" in parts else None
        elif typ == "CHALLENGE":
            name = "duel"
            subtype = ("tackle" if "TACKLE" in parts else "aerial" if "AERIAL" in parts
                       else "dribble" if "DRIBBLE" in parts else "ground")
            outcome = "succeeded" if "WON" in parts else "failed" if "LOST" in parts else None
        else:
            name = TYPE_MAP.get(typ, typ.lower().replace(" ", "_"))
        events.append(Event(
            id=f"m{i}", type=name, team=role,
            player=f"metrica-{r['From']}" if r["From"] else None,
            period=p, t=t, seq=i,
            location=loc(r["Start X"], r["Start Y"]),
            end_location=loc(r["End X"], r["End Y"]) if name in ("pass", "clearance", "shot") else None,
            outcome=outcome, recipient=recipient, restart=restart, subtype=subtype,
            extra={"metrica.type": typ, "metrica.subtype": sub,
                   "start_frame": frame, "end_frame": int(r["End Frame"]),
                   "end_t": float(r["End Time [s]"]) - period_start[p]}))
        if name == "pass" and outcome == "succeeded" and recipient:
            # D-019: Metrica has no receipt events, but a completed pass records who received it,
            # when (End Time) and where (End X/Y). seq after every source row at that time.
            end_t = float(r["End Time [s]"]) - period_start[p]
            events.append(Event(
                id=f"m{i}r", type="receipt", team=role, player=recipient, period=p, t=end_t,
                seq=len(rows) + i, location=loc(r["End X"], r["End Y"]), outcome="succeeded",
                restart="open_play", extra={"derived_from": f"m{i}"}))
    events.sort(key=lambda e: e.key)
    return events


def _summary(data_dir: str, game: int) -> None:
    import collections
    import time
    t0 = time.time()
    m = load_match(data_dir, game)
    print(f"{m.id}: loaded in {time.time() - t0:.1f} s; {len(m.events)} events, "
          f"{m.tracking.count()} frames")
    for p in m.periods:
        tp = m.tracking.periods[p.n]
        print(f"  period {p.n}: {tp.size} frames, t {tp.t(0):.2f} to {tp.t(tp.size - 1):.1f} s, "
              f"home attacks {'+x' if m.meta['attacks_plus']['home', p.n] else '-x'}")
    print("  keepers (inferred):", m.meta["keepers"])
    print("  starters:", {k: len(v) for k, v in m.starters.items()},
          "changes:", [(c.key[0], round(c.key[1]), c.team, c.on or c.off) for c in m.lineup_changes])
    print("  types:", dict(collections.Counter(e.type for e in m.events).most_common()))
    print("  restarts:", dict(collections.Counter(e.restart for e in m.events)))
    f = m.tracking.frame_at(1, 600.0)
    print(f"  frame at P1 10:00: {len(f.players)} players, ball {f.ball}")


if __name__ == "__main__":
    _summary(sys.argv[1], int(sys.argv[2]))
