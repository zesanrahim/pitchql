"""P28 come and go: how close does any backward run come to a forward run? (docs/handcheck_tracking.md)

  PYTHONPATH=scripts python3 scripts/p28_gaps.py      (needs data/metrica and numpy; numpy is only for this script)

Lists the smallest gap between the end of a `moving_away` run (3 m/s, backward, 1 s) and the start of the next
`forward_run` (5.5 m/s within 45 degrees of forward, 1 s, bridge 0.2 s) for every outfield player in both periods.
P28 asks for at most 0.5 s. Then it counts the answers the rest of the query would give at a 1 s and a 2 s limit.
"""
import sys
sys.argv = sys.argv[:1]
import numpy as np
import handcheck_more as m
h=m.h
D=5
def runs(mask, bridge=0, minlen=25):
    idx=np.flatnonzero(np.diff(np.concatenate(([0],mask.astype(int),[0]))))
    s,e=idx[0::2],idx[1::2]
    out=[]
    for a,b in zip(s,e):
        if out and a-out[-1][1]<=bridge: out[-1][1]=b
        else: out.append([a,b])
    return [(a,b) for a,b in out if b-a>=minlen]
rows=[]
for side in m.SIDES:
    for per in (1,2):
        g=m.sign(side,per)
        for pid,t in h.TEAM[side][per]['xy'].items():
            if pid==h.KEEPER[side]: continue
            xs=np.array(t.xs)*g; ys=np.array(t.ys)*g
            vx=np.full(len(xs),np.nan); vy=vx.copy()
            vx[D:]=(xs[D:]-xs[:-D])*25/D; vy[D:]=(ys[D:]-ys[:-D])*25/D
            sp=np.hypot(vx,vy)
            with np.errstate(invalid='ignore'):
                away=runs((sp>=3)&(vx<0))
                fwd=runs((sp>=5.5)&(vx>=sp*0.7071),bridge=5)
            for a0,a1 in away:
                later=[f0-a1 for f0,f1 in fwd if f0>=a1]
                if later: rows.append((min(later)/25,side,per,pid,a1/25+h.T0[per]))
rows.sort()
print('backward runs followed by a later forward run:',len(rows))
print('smallest gaps (s):',[round(r[0],2) for r in rows[:10]])
import statistics
print('median gap (s):',round(statistics.median(r[0] for r in rows),1))
print('gaps <= 1 s:',sum(1 for r in rows if r[0]<=1.0),' <= 2 s:',sum(1 for r in rows if r[0]<=2.0))

# how many of the near misses would match if only the gap limit were relaxed?
rec={s:m.receipts(s) for s in m.SIDES}
def forward_runs(side,per,pid):
    g=m.sign(side,per); t=h.TEAM[side][per]['xy'][pid]
    xs=np.array(t.xs)*g; ys=np.array(t.ys)*g
    vx=np.full(len(xs),np.nan); vy=vx.copy()
    vx[D:]=(xs[D:]-xs[:-D])*25/D; vy[D:]=(ys[D:]-ys[:-D])*25/D
    sp=np.hypot(vx,vy)
    with np.errstate(invalid='ignore'):
        return runs((sp>=5.5)&(vx>=sp*0.7071),bridge=5)
for lim in (1.0,2.0):
    n=0
    for gap,side,per,pid,a1t in rows:
        if gap>lim: continue
        a1=round((a1t-h.T0[per])*25)
        for f0,f1 in forward_runs(side,per,pid):
            if f0>=a1 and (f0-a1)/25<=lim:
                for p_,pr,rt,x,y in rec[side]:
                    if p_==pid and pr==per and f0/25+h.T0[per]<=rt+0.04 and rt<=f1/25+h.T0[per]+1 and x>m.final_line(side,per,m.fr(per,rt)):
                        n+=1
    print('gap limit',lim,'s instead of 0.5 s: answers',n)
