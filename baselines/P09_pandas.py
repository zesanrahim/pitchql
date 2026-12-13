"""P09 2-2 box rest-defence in pandas. Run on toy data only.
players: one row per player per 360 frame: event_id, team ('US'|'OPP'), x, keeper (bool), ball_x.
Only the players the frame lists are here; unseen players do not exist for this code, so
the answer can only be true or false, never unknown (PitchQL gives unknown).
"""
import pandas as pd

def box_2_2(players: pd.DataFrame) -> pd.Series:
    res = {}
    behind = players[(players.team == "US") & ~players.keeper & (players.x < players.ball_x)]
    for eid, g in behind.groupby("event_id"):
        xs = sorted(g.x)
        if len(xs) < 4:
            res[eid] = False
            continue
        v1, v2, v3, v4 = xs[:4]
        stagger = (v3 + v4) / 2 - (v1 + v2) / 2
        res[eid] = (v2 - v1 <= 4) and (v4 - v3 <= 4) and (5 <= stagger <= 15)
    return pd.Series(res)
# Problems: no unknown (unseen players are simply absent); controlling-event filtering and
# "one match per shape" are separate code; every threshold is a literal in the function.
