"""Load one IDSSE (DFL) match (events + 25 Hz tracking) into the shared model.

Follows docs/semantics.md: canonical coordinates (1.6, direction from `KickOff`
`TeamLeft`), game clock from each period's kick-off (1.7), events sorted by time then
`EventId` (1.7), starters and keepers from match info (D-014, D-017).

The 418 MB positions file takes about a minute to parse, so the columns are cached
next to it (`cache_<id>.pkl`, git-ignored with the rest of `data/`).

Usage:
    m = load_match("data/idsse", "J03WMX", us="home")
    python3 -m pitchql.load_idsse data/idsse J03WMX      # summary + checks
"""
from __future__ import annotations

import pickle
import sys
import xml.etree.ElementTree as ET
from array import array
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .model import (OPP, UNKNOWN, US, Event, LineupChange, Match, Period, Team,
                    TrackPeriod, Tracking)

HZ = 25.0
NAN = float("nan")
SECTION = {"firstHalf": 1, "secondHalf": 2, "firstHalfExtra": 3, "secondHalfExtra": 4}
RESTART = {"KickOff": "kick_off", "ThrowIn": "throw_in", "FreeKick": "free_kick",
           "GoalKick": "goal_kick", "CornerKick": "corner", "Penalty": "penalty"}
SUCCEEDED = {"successfullyCompleted", "successful"}
CACHE_VERSION = 1


def _time(s: str) -> float:
    return datetime.fromisoformat(s).timestamp()


def _snake(name: str) -> str:
    out = "".join("_" + c.lower() if c.isupper() else c for c in name)
    return out.lstrip("_")


# ---------- tracking ----------

def _parse_positions(path: Path) -> Dict[str, Any]:
    """Raw columns per period: frame numbers, first frame time, ball and player arrays."""
    sets: Dict[Tuple[int, str], Dict[str, Any]] = {}
    cur = None
    for ev, el in ET.iterparse(str(path), events=("start", "end")):
        if ev == "start":
            if el.tag == "FrameSet":
                p = SECTION[el.get("GameSection")]
                cur = {"period": p, "team": el.get("TeamId"), "person": el.get("PersonId"),
                       "n": array("l"), "x": array("d"), "y": array("d"), "t0": None}
                sets[p, el.get("PersonId")] = cur
            continue
        if el.tag == "Frame":
            cur["n"].append(int(el.get("N")))
            cur["x"].append(float(el.get("X")))
            cur["y"].append(float(el.get("Y")))
            if cur["t0"] is None:
                cur["t0"] = _time(el.get("T"))
            el.clear()
        elif el.tag == "FrameSet":
            el.clear()
    periods: Dict[int, Any] = {}
    for (p, person), fs in sets.items():
        if fs["team"] == "BALL":
            periods[p] = {"n0": fs["n"][0], "size": fs["n"][-1] - fs["n"][0] + 1,
                          "t0": fs["t0"] - (0 / HZ), "ball": fs, "players": {}}
    for (p, person), fs in sets.items():
        if fs["team"] in ("BALL", "referee"):
            continue
        periods[p]["players"][person] = fs
    out = {}
    for p, d in periods.items():
        n0, size = d["n0"], d["size"]

        def grid(fs):
            xs, ys = array("d", [NAN]) * size, array("d", [NAN]) * size
            for n, x, y in zip(fs["n"], fs["x"], fs["y"]):
                i = n - n0
                if 0 <= i < size:
                    xs[i], ys[i] = x, y
            return xs, ys

        bx, by = grid(d["ball"])
        out[p] = {"t0_wall": d["t0"], "ball": (bx, by),
                  "players": {pid: (fs["team"], *grid(fs)) for pid, fs in d["players"].items()}}
    return out


def _positions(data_dir: Path, mid: str) -> Dict[str, Any]:
    cache = data_dir / f"cache_{mid}.pkl"
    if cache.exists():
        with open(cache, "rb") as f:
            got = pickle.load(f)
        if got.get("version") == CACHE_VERSION:
            return got["periods"]
    periods = _parse_positions(data_dir / f"positions_{mid}.xml")
    with open(cache, "wb") as f:
        pickle.dump({"version": CACHE_VERSION, "periods": periods}, f, protocol=pickle.HIGHEST_PROTOCOL)
    return periods


# ---------- match ----------

def load_match(data_dir, mid: str = "J03WMX", us: Any = "home", tracking: bool = True) -> Match:
    data_dir = Path(data_dir)
    info = ET.parse(data_dir / f"matchinfo_{mid}.xml").getroot().find("MatchInformation")
    g = info.find("General")
    env = info.find("Environment")
    L, W = float(env.get("PitchX", 105)), float(env.get("PitchY", 68))
    teams, side_of, keepers, starters_raw = {}, {}, set(), {"home": [], "away": []}
    for t in info.find("Teams"):
        side = "home" if t.get("Role") == "home" else "away"
        side_of[t.get("TeamId")] = side
        teams[side] = Team(t.get("TeamId"), t.get("TeamName"), side)
        for pl in t.find("Players"):
            kp = pl.get("PlayingPosition") == "TW"
            if kp:
                keepers.add(pl.get("PersonId"))
            if pl.get("Starting") == "true":
                starters_raw[side].append((pl.get("PersonId"), kp))
    us_side = us if us in ("home", "away") else side_of.get(us)
    if us_side is None:
        raise ValueError(f"us must be home, away or a team id, not {us!r}")

    raw = [e for e in ET.parse(data_dir / f"events_{mid}.xml").getroot().iter("Event")]
    # period starts (1.7) and direction (1.6): the KickOff that carries a GameSection
    kick, attacks_plus = {}, {}
    for e in raw:
        k = e[0] if len(e) else None
        if k is not None and k.tag == "KickOff" and k.get("GameSection"):
            p = SECTION[k.get("GameSection")]
            kick[p] = _time(e.get("EventTime"))
            attacks_plus[p] = side_of[k.get("TeamLeft")] == us_side   # TeamLeft attacks +x
    for e in raw:      # substitutes who come on as keeper
        k = e[0] if len(e) else None
        if k is not None and k.tag == "Substitution" and k.get("PlayingPosition") == "TW":
            keepers.add(k.get("PlayerIn"))

    tr = None
    if tracking:
        pos = _positions(data_dir, mid)
        track = {}
        for p, d in pos.items():
            players = {pid: (side_of[team], pid in keepers, xs, ys)
                       for pid, (team, xs, ys) in d["players"].items()}
            track[p] = TrackPeriod(p, d["t0_wall"] - kick[p], HZ, *d["ball"], players)
        tr = Tracking(track, "home", {p: plus == (us_side == "home") for p, plus in attacks_plus.items()})
        if us_side != "home":
            tr = tr.rebind(us_side)

    sign = {p: (1.0 if plus else -1.0) for p, plus in attacks_plus.items()}
    events, changes = _events(raw, kick, sign, side_of, us_side, L, W)
    role = {"home": US if us_side == "home" else OPP, "away": US if us_side == "away" else OPP}
    starters = {role[s]: v for s, v in starters_raw.items()}
    periods = []
    for p in sorted(kick):
        ends = [e.t for e in events if e.period == p]
        end = tr.periods[p].t(tr.periods[p].size - 1) if tr else max(ends)
        periods.append(Period(p, 0.0, end))
    return Match(g.get("MatchId"), "idsse", teams["home"], teams["away"], teams[us_side],
                 periods, events, {}, starters, changes,
                 meta={"title": g.get("MatchTitle"), "result": g.get("Result"),
                       "attacks_plus": attacks_plus},
                 tracking=tr, pitch=(L, W))


def _events(raw, kick, sign, side_of, us_side, L, W):
    starts = sorted(kick.items(), key=lambda kv: kv[1])

    def period_of(wall):
        p = starts[0][0]
        for n, t0 in starts:
            if wall >= t0 - 1.0:
                p = n
        return p

    rows = []
    for e in raw:
        if not len(e) or e[0].tag == "Delete":     # Deletes are already applied in this file (no ids match)
            continue
        wall = _time(e.get("EventTime"))
        rows.append((wall, int(e.get("EventId")), e))
    rows.sort(key=lambda r: (r[0], r[1]))          # 1.7: file order is not time order

    events: List[Event] = []
    changes: List[LineupChange] = []

    def add(name, team_id, player, p, t, loc, **kw):
        role = US if side_of.get(team_id) == us_side else OPP
        events.append(Event(id=f"i{len(events)}", type=name, team=role, player=player,
                            period=p, t=t, seq=len(events), location=loc, **kw))
        return events[-1]

    for wall, eid, e in rows:
        p = period_of(wall)
        t = wall - kick[p]
        s = sign[p]
        x, y = e.get("X-Position"), e.get("Y-Position")
        loc = (s * (float(x) - L / 2), s * (float(y) - W / 2)) if x is not None and y is not None else UNKNOWN
        top = e[0]
        restart, node = "open_play", top
        if top.tag in RESTART:
            restart = RESTART[top.tag]
            node = top[0] if len(top) else top
        extra = {"idsse.id": eid, "idsse.tag": top.tag}
        if node.tag == "Play":
            kind = node[0].tag if len(node) else "Pass"
            ok = node.get("Evaluation") in SUCCEEDED
            add("pass", node.get("Team"), node.get("Player"), p, t, loc, end_location=UNKNOWN,
                outcome="succeeded" if ok else "failed",
                recipient=node.get("Recipient") if ok else None, restart=restart,
                subtype="cross" if kind == "Cross" else None, extra=extra)
        elif node.tag == "ShotAtGoal":
            res = node[0].tag if len(node) else None
            add("shot", node.get("Team"), node.get("Player"), p, t, loc, end_location=UNKNOWN,
                outcome="succeeded" if res == "SuccessfulShot" else "failed", restart=restart,
                subtype=_snake(res) if res else None, extra=extra)
        elif node.tag == "TacklingGame":
            tackle = (node.get("Type") == "ground" and node.get("WinnerRole") == "withoutBallControl"
                      and node.get("LoserRole") == "withBallControl")
            sub = "tackle" if tackle else "aerial" if node.get("Type") == "air" else "ground"
            for who, out in (("Winner", "succeeded"), ("Loser", "failed")):
                if node.get(who):
                    add("duel", node.get(who + "Team"), node.get(who), p, t, loc, outcome=out,
                        restart="open_play", subtype=sub, extra=dict(extra, result=node.get("WinnerResult")))
        elif node.tag == "BallClaiming":
            add("recovery", node.get("Team"), node.get("Player"), p, t, loc, outcome="succeeded",
                restart="open_play",
                subtype="interception" if node.get("Type") == "InterceptedBall" else None, extra=extra)
        elif node.tag == "Foul":
            add("foul", node.get("TeamFouler"), node.get("Fouler"), p, t, loc, restart="open_play", extra=extra)
            add("foul_won", node.get("TeamFouled"), node.get("Fouled"), p, t, loc, restart="open_play", extra=extra)
        elif node.tag == "Substitution":
            ev = add("substitution", node.get("Team"), node.get("PlayerOut"), p, t, loc,
                     restart="open_play", extra=dict(extra, player_in=node.get("PlayerIn")))
            role = US if side_of.get(node.get("Team")) == us_side else OPP
            changes.append(LineupChange(ev.key, role, off=node.get("PlayerOut"), on=node.get("PlayerIn"),
                                        on_keeper=node.get("PlayingPosition") == "TW"))
        elif node.tag == "Caution":
            add("card", node.get("Team"), node.get("Player"), p, t, loc, restart="open_play",
                subtype=node.get("CardColor"), extra=extra)
        else:
            add(_snake(node.tag), node.get("Team"), node.get("Player"), p, t, loc,
                restart="open_play", extra=extra)
    return events, changes


def _summary(data_dir: str, mid: str) -> None:
    import collections
    import time
    t0 = time.time()
    m = load_match(data_dir, mid)
    print(f"{m.id} {m.meta['title']} {m.meta['result']}: loaded in {time.time() - t0:.1f} s; "
          f"{len(m.events)} events, {m.tracking.count()} frames, pitch {m.pitch}")
    for p in m.periods:
        tp = m.tracking.periods[p.n]
        print(f"  period {p.n}: {tp.size} frames, t {tp.t(0):.2f} to {tp.t(tp.size - 1):.1f} s, "
              f"US ({m.us.name}) attacks {'+x' if m.meta['attacks_plus'][p.n] else '-x'}")
    print("  starters:", {k: len(v) for k, v in m.starters.items()}, "subs:", len(m.lineup_changes))
    print("  types:", dict(collections.Counter(e.type for e in m.events).most_common()))
    f = m.tracking.frame_at(1, 600.0)
    print(f"  frame at P1 10:00: {len(f.players)} players, ball {f.ball}")


if __name__ == "__main__":
    _summary(sys.argv[1], sys.argv[2])
