"""P03 counterattack in pandas. Run on toy data only.
Input: flat events table: period, t, seq, type, team, x, y, end_x, end_y, poss_id, turnover (bool, precomputed:
our first controlling event after they held the ball, in open play).
"""
import numpy as np
import pandas as pd

MOVES = {"pass", "carry", "shot"}

def p03(ev: pd.DataFrame) -> pd.DataFrame:
    ev = ev.sort_values(["period", "t", "seq"]).reset_index(drop=True)
    out = []
    for ti in ev.index[(ev.team == "US") & ev.turnover & (ev.x < 35)]:     # not in the attacking third (x >= 35)
        t = ev.loc[ti]
        m = ev[(ev.index > ti) & (ev.poss_id == t.poss_id) & (ev.team == "US") & ev.type.isin(MOVES)]
        if m.empty:
            continue
        gain = (m.end_x - m.x).sum()
        travel = np.hypot(m.end_x - m.x, m.end_y - m.y).sum()
        if travel > 0 and gain / travel >= 0.75 and gain >= 15.75:
            out.append(dict(period=t.period, clip_start=t.t, clip_end=m.t.iloc[-1], gain=gain, direct=gain / travel))
    return pd.DataFrame(out)
# Problems: "turnover" and the possession id (poss_id) are computed before this code runs;
# the attacking third is hard-coded as x >= 35 (105 m pitch, centred).
