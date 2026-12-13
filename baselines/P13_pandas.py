"""P13 set-piece attempt in pandas. Run on toy data only.
Input: flat events table: period, t, seq, type, team, restart, controlling (bool), poss_len (seconds, length of the event's possession).
"""
import pandas as pd

SET = {"corner", "free_kick", "penalty", "throw_in"}

def p13(ev: pd.DataFrame) -> pd.DataFrame:
    ev = ev.sort_values(["period", "t", "seq"]).reset_index(drop=True)
    out = []
    for per, g in ev.groupby("period"):
        g = g.reset_index(drop=True)
        for ri in g.index[(g.team == "US") & g.restart.isin(SET)]:
            r = g.loc[ri]
            for si in g.index[ri + 1:][(g.type[ri + 1:] == "shot") & (g.team[ri + 1:] == "US")]:
                s = g.loc[si]
                if s.t - r.t > 10:
                    break
                mid = g[(g.t >= r.t) & (g.t <= s.t)]
                broken = ((mid.team == "OPP") & mid.controlling & (mid.poss_len >= 3)).any()
                if not broken:
                    out.append(dict(period=per, restart=r.t, shot=s.t, clip_start=r.t, clip_end=s.t + 2))
                break
    return pd.DataFrame(out)
# Problems: the possession length (poss_len) had to be computed outside this code;
# the nested loop is the matcher; a penalty restart that is itself the shot is missed.
