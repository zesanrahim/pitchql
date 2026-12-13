"""P27 line break in pandas. Run on toy data only.
events: event_id, team, type, x, end_x.   players: event_id, team, x, keeper (the 360 frame of each event).
Unseen players are absent, so a line that needs them is simply missing (PitchQL: unknown).
"""
import pandas as pd

def lines(xs, gap=5.0, minn=2):
    xs = sorted(xs)
    out, cur = [], [xs[0]] if xs else []
    for a, b in zip(xs, xs[1:]):
        if b - a < gap:
            cur.append(b)
        else:
            out.append(cur); cur = [b]
    if cur:
        out.append(cur)
    return [sum(c) / len(c) for c in out if len(c) >= minn]

def p27(events: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    opp = players[(players.team == "OPP") & ~players.keeper]
    out = []
    for _, e in events[(events.team == "US") & events.type.isin(["pass", "cross", "carry"])].iterrows():
        ls = lines(list(opp[opp.event_id == e.event_id].x))[:4]            # up to 4 lines, from our goal
        if any(e.x < l < e.end_x for l in ls):
            out.append(dict(event_id=e.event_id))
    return pd.DataFrame(out)
# Problems: the clustering is a helper function written here, not part of any query; no unknown.
