"""P01 press-trap in pandas. Run on 6 StatsBomb matches by baselines/run_p01.py (agrees with PitchQL).
Input: flat events table with columns period, t, seq, type, team, x, y, back_deg, poss_id, ahead_cnt.
x, y are in the acting team's own view (attacking +x), so the build-up test uses OPP's own left.
"""
import pandas as pd

REGAIN = {"recovery", "interception", "tackle_won"}

def p01(ev: pd.DataFrame) -> pd.DataFrame:
    ev = ev.sort_values(["period", "t", "seq"]).reset_index(drop=True)
    ev["b"] = (ev.type == "pass") & (ev.team == "OPP") & (ev.y > 11.3) & (ev.x < -17.5)
    ev["bp"] = (ev.type == "pass") & (ev.team == "OPP") & (ev.back_deg <= 45)
    ev["p"] = (ev.type == "pressure") & (ev.team == "US")
    ev["r"] = ev.type.isin(REGAIN) & (ev.team == "US") & (ev.x > 0) & (ev.ahead_cnt >= 3)
    out = []
    for per, g in ev.groupby("period"):
        g = g.reset_index(drop=True)
        for ri in g.index[g.r]:
            r = g.loc[ri]
            for bi in reversed(g.index[:ri][g.bp[:ri]]):          # latest back-pass first
                bp = g.loc[bi]
                if r.t - bp.t > 8:
                    break
                bs = g[:bi][g.b[:bi] & (g.poss_id[:bi] == bp.poss_id)]
                if len(bs) < 2:
                    continue
                first = bs.iloc[0]
                if g[:bi][(g.t[:bi] >= first.t) & g.p[:bi]].shape[0] >= 1:
                    out.append(dict(period=per, clip_start=first.t - 2, clip_end=r.t + 5,
                                    b_first=first.t, back_pass=bp.t, regain=r.t))
                    break
    return pd.DataFrame(out)
# Problems: the nested loops are the matcher; unknown (unseen players) is lost in ahead_cnt;
# "ahead_cnt at the regain" had to be precomputed from the 360 frame outside this code.
