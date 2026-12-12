"""Load one StatsBomb open-data match (events + 360 frames) into the shared model.

Follows docs/semantics.md: canonical coordinates (1.6), game clock and total order
(1.7), periods 1-4 only (D-004), lineup changes in event order (D-016), 360 frames
take their event's time and ball position (D-026).

Usage:
    m = load_match("data/statsbomb", 3795506, us="home")
    python3 -m pitchql.load_statsbomb data/statsbomb 3795506      # summary + checks
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .model import (OPP, UNKNOWN, US, Event, Frame, LineupChange, Match, Period,
                    PlayerPos, Team)

# StatsBomb event type -> shared vocabulary (D-019). Unlisted types become snake_case.
TYPE_MAP = {
    "Pass": "pass", "Shot": "shot", "Duel": "duel", "Ball Recovery": "recovery",
    "Interception": "interception", "Foul Committed": "foul", "Foul Won": "foul_won",
    "Pressure": "pressure", "Carry": "carry", "Ball Receipt*": "receipt",
    "Dribble": "dribble", "Miscontrol": "miscontrol", "Substitution": "substitution",
    "Goal Keeper": "goalkeeper",
}
RESTART = {"Corner": "corner", "Free Kick": "free_kick", "Throw-in": "throw_in",
           "Goal Kick": "goal_kick", "Kick Off": "kick_off", "Penalty": "penalty"}
WON = {"Won", "Success", "Success In Play", "Success Out", "Complete", "Goal"}
LOST = {"Lost", "Lost In Play", "Lost Out", "Incomplete", "Out", "Pass Offside",
        "Unknown", "Injury Clearance", "Aerial Lost"}
RED = {"Red Card", "Second Yellow"}
# goalkeeper outcomes after which the keeper's team has the ball (for 1.8 controlling events)
KEEPER_HOLDS = {"Success", "Claim", "In Play Safe", "Saved Twice", "Collected Twice"}
KEEPER_LOSES = {"In Play Danger", "Touched Out", "No Touch", "Fail", "Clear", "Touched In"}
DETAIL_KEY = {"Goal Keeper": "goalkeeper"}
ACTOR_TOL = 3.0          # StatsBomb units; actor must sit this close to the event location
CLOCK_JUMP = 60.0        # a timestamp this far before the previous one (same period) is a data error


def _read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _ts(s: str) -> float:
    h, m, x = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(x)


def _canon(p, role: str):
    """StatsBomb 120x80 (actor's team attacks +x) -> canonical metres from US's view (1.6)."""
    if p is None:
        return None
    x, y = (p[0] - 60) * 105 / 120, (40 - p[1]) * 68 / 80
    return (x, y) if role == US else (-x, -y)


def _snake(name: str) -> str:
    return name.replace("*", "").strip().lower().replace(" ", "_").replace("-", "_").replace("/", "_")


def _outcome(e: dict, detail: dict) -> Optional[str]:
    tn = e["type"]["name"]
    name = (detail.get("outcome") or {}).get("name")
    if tn in ("Pass", "Ball Receipt*"):
        return "failed" if name else "succeeded"
    if tn == "Shot":
        return "succeeded" if name == "Goal" else "failed" if name else None
    if tn == "Goal Keeper":
        return "succeeded" if name in KEEPER_HOLDS else "failed" if name in KEEPER_LOSES else None
    if tn == "Ball Recovery":
        return "failed" if detail.get("recovery_failure") else "succeeded"
    if tn == "Duel" and (detail.get("type") or {}).get("name") == "Aerial Lost":
        return "failed"
    if name in WON:
        return "succeeded"
    if name in LOST:
        return "failed"
    return None


def _event(e: dict, role: str, t: float) -> Event:
    tn = e["type"]["name"]
    key = DETAIL_KEY.get(tn, _snake(tn))
    detail = e.get(key, {}) if isinstance(e.get(key), dict) else {}
    out = _outcome(e, detail)
    restart, subtype, recipient = "open_play", None, None   # D-020: open play unless a restart
    end = detail.get("end_location")
    if tn == "Pass":
        restart = RESTART.get((detail.get("type") or {}).get("name"), "open_play")
        subtype = "cross" if detail.get("cross") else None
        if out == "succeeded" and detail.get("recipient"):
            recipient = detail["recipient"]["id"]
    elif tn == "Shot":
        restart = RESTART.get((detail.get("type") or {}).get("name"), "open_play")
    elif tn in ("Duel", "Goal Keeper"):
        subtype = _snake((detail.get("type") or {}).get("name", "")) or None
    extra = {"sb_type": tn, "sb_possession": e.get("possession"),
             "sb_possession_team": e.get("possession_team", {}).get("id"),
             "sb_play_pattern": e.get("play_pattern", {}).get("name"),
             "related": e.get("related_events", []), "duration": e.get("duration")}
    for flag in ("under_pressure", "counterpress", "out"):
        if flag in e:
            extra[flag] = e[flag]
    for k in ("technique", "height", "body_part", "type", "outcome"):
        if isinstance(detail.get(k), dict):
            extra[f"{key}.{k}"] = detail[k]["name"]
    for k in ("shot_assist", "goal_assist", "assisted_shot_id", "key_pass_id", "switch",
              "through_ball", "cut_back", "aerial_won", "recovery_failure"):
        if k in detail:
            extra[f"{key}.{k}"] = detail[k]
    if tn == "Pass" and detail.get("recipient"):
        extra["pass.intended_recipient"] = detail["recipient"]["id"]
    loc = e.get("location")
    return Event(
        id=e["id"], type=TYPE_MAP.get(tn, _snake(tn)), team=role,
        player=(e.get("player") or {}).get("id"), period=e["period"], t=t, seq=e["index"],
        location=_canon(loc, role) if loc else None,
        end_location=_canon(end[:2], role) if end else None,
        outcome=out, recipient=recipient, restart=restart, subtype=subtype, extra=extra)


def _frame(raw: dict, ev: Event, raw_ev: dict, role: str) -> Frame:
    other = OPP if role == US else US
    loc = raw_ev.get("location")
    ball = _canon(loc, role) if loc else UNKNOWN
    actors = [p for p in raw["freeze_frame"] if p["actor"]]
    # Some frames are not in the event team's orientation, or flag another player as
    # actor (often the opponent in a paired duel/foul event). Do not guess: blank them,
    # so every position condition on this event is unknown (1.5), never wrong.
    if not loc or len(actors) != 1 or math.dist(actors[0]["location"], loc) > ACTOR_TOL:
        return Frame("freeze", ev.period, ev.t, ball, [], [], note="actor_not_at_event_location")
    va = raw["visible_area"]
    seen = [_canon((va[i], va[i + 1]), role) for i in range(0, len(va) - 1, 2)]
    players = [PlayerPos(team=role if p["teammate"] else other, loc=_canon(p["location"], role),
                         player=ev.player if p["actor"] else None, actor=p["actor"], keeper=p["keeper"])
               for p in raw["freeze_frame"]]
    return Frame("freeze", ev.period, ev.t, ball, seen, players)


def load_match(data_dir, match_id: int, us: Any = "home",
               competition: Optional[int] = None, season: Optional[int] = None) -> Match:
    """`us` is "home", "away" or a team id (D-003)."""
    d = Path(data_dir)
    raw = _read(d / f"events_{match_id}.json")
    fpath = d / f"360_{match_id}.json"
    frames_raw = _read(fpath) if fpath.exists() else []

    info = None
    files = [d / f"matches_{competition}_{season}.json"] if competition else sorted(d.glob("matches_*.json"))
    for f in files:
        info = next((m for m in _read(f) if m["match_id"] == match_id), None)
        if info:
            break
    if info:
        home = Team(info["home_team"]["home_team_id"], info["home_team"]["home_team_name"], "home")
        away = Team(info["away_team"]["away_team_id"], info["away_team"]["away_team_name"], "away")
        meta = {k: info.get(k) for k in ("match_date", "kick_off", "home_score", "away_score")}
        meta.update(competition=info["competition"]["competition_name"], season=info["season"]["season_name"],
                    stadium=(info.get("stadium") or {}).get("name"))
    else:  # no match file: take teams from the Starting XI events, in file order
        xi = [e["team"] for e in raw if e["type"]["name"] == "Starting XI"]
        home, away, meta = Team(xi[0]["id"], xi[0]["name"], "home"), Team(xi[1]["id"], xi[1]["name"], "away"), {}
    us_team = {"home": home, "away": away}.get(us) or (home if home.id == us else away if away.id == us else None)
    if us_team is None:
        raise ValueError(f"us={us!r} is not 'home', 'away' or a team id in this match")
    role_of = lambda team_id: US if team_id == us_team.id else OPP

    events: List[Event] = []
    by_raw: Dict[str, dict] = {}
    starters: Dict[str, list] = {US: [], OPP: []}
    changes: List[LineupChange] = []
    keeper_now: Dict[Any, bool] = {}
    period_end: Dict[int, float] = {}
    fixed = []
    prev = None
    for e in sorted(raw, key=lambda e: e["index"]):
        if e["period"] > 4:                          # D-004: drop the shootout
            continue
        t = _ts(e["timestamp"])
        if prev and prev[0] == e["period"] and t < prev[1] - CLOCK_JUMP:
            fixed.append((e["index"], t, prev[1]))   # 1.7: end-of-period receipts stamped ~0 s
            t = prev[1]
        prev = (e["period"], t)
        role = role_of(e["team"]["id"])
        ev = _event(e, role, t)
        if ev.extra.get("sb_type") == "Ball Receipt*" and fixed and fixed[-1][0] == e["index"]:
            ev.extra["t_raw"] = fixed[-1][1]
        events.append(ev)
        by_raw[ev.id] = e
        tn = e["type"]["name"]
        if tn == "Half End":
            period_end[e["period"]] = max(period_end.get(e["period"], 0.0), t)
        elif tn == "Starting XI":
            for p in e["tactics"]["lineup"]:
                gk = p["position"]["name"] == "Goalkeeper"
                starters[role].append((p["player"]["id"], gk))
                keeper_now[p["player"]["id"]] = gk
        elif tn == "Tactical Shift":
            for p in e["tactics"]["lineup"]:
                gk = p["position"]["name"] == "Goalkeeper"
                if keeper_now.get(p["player"]["id"]) != gk:
                    keeper_now[p["player"]["id"]] = gk
                    changes.append(LineupChange(ev.key, role, on=p["player"]["id"], on_keeper=gk))
        elif tn == "Substitution":
            new = e["substitution"]["replacement"]["id"]
            gk = keeper_now.get(ev.player, False)
            keeper_now[new] = gk
            changes.append(LineupChange(ev.key, role, off=ev.player, on=new, on_keeper=gk))
        elif tn == "Player Off":
            changes.append(LineupChange(ev.key, role, off=ev.player))
        elif tn == "Player On":
            changes.append(LineupChange(ev.key, role, on=ev.player, on_keeper=keeper_now.get(ev.player, False)))
        card = ((e.get("foul_committed") or {}).get("card") or (e.get("bad_behaviour") or {}).get("card") or {}).get("name")
        if card in RED:
            changes.append(LineupChange(ev.key, role, off=ev.player))
    events.sort(key=lambda ev: ev.key)
    changes.sort(key=lambda c: c.key)

    by_id = {ev.id: ev for ev in events}
    frames: Dict[str, Frame] = {}
    for f in frames_raw:
        ev = by_id.get(f["event_uuid"])
        if ev is not None:
            frames[ev.id] = _frame(f, ev, by_raw[ev.id], ev.team)

    periods = [Period(n, 0.0, period_end.get(n, max(ev.t for ev in events if ev.period == n)))
               for n in sorted({ev.period for ev in events})]
    meta.update(timestamp_fixes=fixed, has_360=bool(frames_raw))
    return Match(match_id, "statsbomb", home, away, us_team, periods, events, frames,
                 starters, changes, meta)


def unseen(m: Match, ev: Event, role: str) -> int:
    """How many of `role`'s on-pitch players are not listed in ev's 360 frame (1.11)."""
    f = m.frames360.get(ev.id)
    on = len(m.players(role, ev.key))
    if f is None or not f.seen:
        return on
    return max(0, on - sum(1 for p in f.players if p.team == role))


def _summary(data_dir: str, match_id: int) -> None:
    from collections import Counter
    from .model import inside
    m = load_match(data_dir, match_id, us="home")
    print(f"match {m.id}: {m.home.name} v {m.away.name} (US = {m.us.name})")
    print(f"periods: {[(p.n, round(p.end, 1)) for p in m.periods]}")
    print(f"events: {len(m.events)} (period 5 dropped); timestamp fixes: {m.meta['timestamp_fixes']}")
    print("types:", Counter(e.type for e in m.events).most_common(12))
    blank = sum(1 for f in m.frames360.values() if f.note)
    print(f"360 frames: {len(m.frames360)} for {len(m.events)} events; blanked (actor not at event): {blank}")
    used = [f for f in m.frames360.values() if not f.note]
    outside = sum(1 for f in used for p in f.players if not inside(f.seen, p.loc))
    print(f"listed players outside their visible area: {outside} of {sum(len(f.players) for f in used)}")
    over = sum(1 for e in m.events if e.id in m.frames360 and not m.frames360[e.id].note
               for r in (US, OPP)
               if sum(p.team == r for p in m.frames360[e.id].players) > len(m.players(r, e.key)))
    print(f"frames listing more players of a team than are on the pitch: {over}")
    for r in (US, OPP):
        xs = [e.location[0] for e in m.events if e.type == "pass" and e.team == r and e.location
              and e.player in {p for p, k in m.players(r, e.key).items() if k}]
        print(f"  {r} keeper pass mean x: {sum(xs)/len(xs):.1f} m (expect near -45 for US, +45 for OPP)")
    print("on pitch at end:", {r: len(m.players(r, (9, 0, 0))) for r in (US, OPP)})


if __name__ == "__main__":
    _summary(sys.argv[1], int(sys.argv[2]))
