"""P05 low block in pandas. Run on toy data only.
frames: one row per player per frame: period, t, team ('US'|'OPP'), pid, x, y, vx, vy, keeper (bool), carrier (bool: has the ball),
        plus per-frame ball_x and opp_has_ball (bool), repeated on each row of the frame.
events: period, t, team, restart  (to find opponent set pieces).
"""
import numpy as np
import pandas as pd

HZ = 25
def low_block_frames(fr: pd.DataFrame) -> pd.Series:
    """True for each (period, t) frame where our team is in a low block."""
    ok = {}
    for (per, t), g in fr.groupby(["period", "t"]):
        us = g[(g.team == "US") & ~g.keeper]
        if len(us) < 7 or not g.opp_has_ball.iloc[0]:
            ok[(per, t)] = False
            continue
        xs = np.sort(us.x.to_numpy())
        deepest = xs[0]
        cond = deepest <= -32.5 and xs[2] - xs[0] <= 5 and (xs <= deepest + 15).sum() >= 7
        if cond and g.ball_x.iloc[0] > 0:
            c = g[g.carrier]
            if len(c):
                c = c.iloc[0]
                fwd = us[us.x > deepest + 15]
                for _, f in fwd.iterrows():
                    r = np.array([f.x - c.x, f.y - c.y]); d = np.linalg.norm(r)
                    if d <= 5 and d > 0:
                        closing = -float(r @ np.array([f.vx - c.vx, f.vy - c.vy])) / d
                        if closing >= 2:
                            cond = False
                            break
        ok[(per, t)] = bool(cond)
    return pd.Series(ok)

def p05(fr: pd.DataFrame, ev: pd.DataFrame) -> pd.DataFrame:
    ok = low_block_frames(fr).sort_index()
    out = []
    for per, s in ok.groupby(level=0):
        t = s.index.get_level_values(1).to_numpy(); v = s.to_numpy()
        i = 0
        while i < len(v):
            if v[i]:
                j = i
                while j + 1 < len(v) and v[j + 1] and abs(t[j + 1] - t[j] - 1 / HZ) < 1e-6:
                    j += 1
                if t[j] - t[i] + 1 / HZ >= 3:
                    sp = ev[(ev.period == per) & (ev.team == "OPP") & ev.restart.isin(["corner", "free_kick", "penalty"])
                            & (ev.t >= t[i] - 10) & (ev.t <= t[i])]
                    if sp.empty:
                        out.append(dict(period=per, start=t[i], end=t[j] + 1 / HZ))
                i = j + 1
            else:
                i += 1
    return pd.DataFrame(out)
# Problems: every frame-level rule is hand-written; the interval, the minimum length and the gap
# check are all code; closing speed is computed here from velocity columns the data must carry.
