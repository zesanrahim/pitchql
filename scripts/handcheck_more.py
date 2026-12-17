"""Hand check of the other Metrica tracking queries: P05, P15, P18, P21, P26, P28, P29, P30 (docs/handcheck_tracking.md).

  python3 scripts/handcheck_more.py [QUERY ...]      (needs data/metrica; reads the printed answers of `pitchql run`)

Independent of the interpreter, like scripts/handcheck_tracking.py (it imports that script's raw-file reader, not pitchql).
Answers are checked for soundness (the written conditions hold on the raw data, 2-frame margin at interval edges).
Queries with no answers (P21, P28, P29) get a search of the raw data for answers the interpreter missed.
Not re-done here, because they need possession (1.8) or the interpreter's unknown rules: `has_ball`, `possession`, the
`carrier` test (only "the runner is not within 2 m of the ball" is checked), and the closing-speed clause of P05.
"""
import csv
import math
import re
import subprocess
import sys

WANT = sys.argv[1:]
sys.argv = sys.argv[:1] + ["metrica"]      # handcheck_tracking reads its source from argv
import handcheck_tracking as h  # noqa: E402  (same folder)

ROOT = h.ROOT
h.load_metrica()
HZ, DIFF, M = h.HZ, h.DIFF, h.M
SIDES = ("home", "away")
OTHER = {"home": "away", "away": "home"}

# first frame clock of each period, to put the events file (file clock) on the period clock
rows = list(csv.reader(open(h.DATA / "Sample_Game_1_RawTrackingData_Home_Team.csv")))[3:]
FIRST = {}
for r in rows:
    FIRST.setdefault(int(r[0]), float(r[2]) - 0.04)
del rows
EV = [r for r in list(csv.reader(open(h.DATA / "Sample_Game_1_RawEventsData.csv")))[1:]]


def sign(side, per):
    return h.attack_sign(side, per)


def pos(side, per, pid, i):
    """Canonical position of any player: x toward the goal `side` attacks."""
    tm = side if pid in h.TEAM[side][per]["xy"] else OTHER[side]
    t = h.TEAM[tm][per]["xy"][pid]
    g = sign(side, per)
    return (t.xs[i] * g, t.ys[i] * g)


def ball(side, per, i):
    b = h.TEAM[side][per]["ball"]
    g = sign(side, per)
    return (b.xs[i] * g, b.ys[i] * g)


def opp_x(side, per, i, keeper=False):
    g = sign(side, per)
    opp = OTHER[side]
    out = []
    for n, t in h.TEAM[opp][per]["xy"].items():
        if (keeper or n != h.KEEPER[opp]) and t.xs[i] == t.xs[i]:
            out.append((t.xs[i] * g, t.ys[i] * g))
    return out


def us_outfield(side, per, i):
    g = sign(side, per)
    return {n: (t.xs[i] * g, t.ys[i] * g) for n, t in h.TEAM[side][per]["xy"].items()
            if n != h.KEEPER[side] and t.xs[i] == t.xs[i]}


def lines(xs, gap=5.0, mn=2):
    """D-062: sort, join neighbours less than `gap` apart, keep lines of at least `mn` players; mean x of each, low to high."""
    xs = sorted(xs)
    groups, cur = [], [xs[0]]
    for a, b in zip(xs, xs[1:]):
        if b - a < gap:
            cur.append(b)
        else:
            groups.append(cur); cur = [b]
    groups.append(cur)
    return [sum(g) / len(g) for g in groups if len(g) >= mn]


def first_line(side, per, i):
    L = lines([p[0] for p in opp_x(side, per, i)])
    return L[0] if L else None


def final_line(side, per, i):
    L = lines([p[0] for p in opp_x(side, per, i)])
    return L[-1] if L else None


def second_line(side, per, i):
    L = lines([p[0] for p in opp_x(side, per, i)])
    return L[-2] if len(L) >= 2 else None


def last_line(side, per, i):
    return max(p[0] for p in opp_x(side, per, i))


def vel(side, per, pid, i):
    j = i - DIFF
    a, b = pos(side, per, pid, j), pos(side, per, pid, i)
    return ((b[0] - a[0]) * HZ / DIFF, (b[1] - a[1]) * HZ / DIFF)


def speed(side, per, pid, i):
    v = vel(side, per, pid, i)
    return math.hypot(*v)


def state_runs(cond, n, bridge=0, minlen=1.0, start=DIFF):
    """Maximal runs of `cond` after joining gaps of at most `bridge` false frames, kept if at least `minlen` s long."""
    runs, s = [], None
    for i in range(start, n):
        if cond(i) and s is None:
            s = i
        if not cond(i) and s is not None:
            runs.append([s, i]); s = None
    if s is not None:
        runs.append([s, n])
    out = []
    for r in runs:
        if out and r[0] - out[-1][1] <= bridge:
            out[-1][1] = r[1]
        else:
            out.append(r)
    return [(a, b) for a, b in out if (b - a) / HZ >= minlen - 1e-9]


def covered(runs, a, b, m=M):
    """Is the printed interval (frames a..b) inside one run, ignoring `m` frames at each edge?"""
    return any(r0 <= a + m and r1 >= b - m for r0, r1 in runs)


def receipts(side):
    """Completed passes of `side` as receipts: (player, period, t on the period clock, canonical x, y)."""
    out = []
    for r in EV:
        if r[1] == "PASS" and r[9] and r[0].lower() == side and r[12] != "NaN":
            per = int(r[3])
            g = sign(side, per)
            out.append((r[9], per, float(r[7]) - FIRST[per],
                        (float(r[12]) * 105 - 52.5) * g, (34 - float(r[13]) * 68) * g))
    return out


def passes(side):
    out = []
    for r in EV:
        if r[1] == "PASS" and r[8] and r[9] and r[0].lower() == side:
            out.append((r[8], r[9], int(r[3]), float(r[5]) - FIRST[int(r[3])], float(r[7]) - FIRST[int(r[3])]))
    return out


def run_q(q, side):
    out = subprocess.run([sys.executable, "-m", "pitchql", "run", str(ROOT / "queries" / f"{q}.pql"), "--source", "metrica",
                          "--us", side, "--limit", "200"], capture_output=True, text=True, cwd=ROOT).stdout
    return [l for l in out.splitlines() if l.startswith("   ")]


def fr(per, t):
    return h.frame_of(per, t)


def find_receipt(side, pid, per, t, tol=0.12):
    for p, pr, rt, x, y in receipts(side):
        if p == pid and pr == per and abs(rt - t) <= tol:
            return rt, x, y
    return None


def secs(s):
    return h.secs(s)


def span(s):
    return h.span(s)


# ---------------------------------------------------------------- per query
def forward_cond(side, per, pid):
    def c(i):
        vx, vy = vel(side, per, pid, i)
        sp = math.hypot(vx, vy)
        return sp >= 5.5 and vx >= sp * 0.7071
    return c


def not_near_ball(side, per, pid, a, b):
    return all(math.dist(pos(side, per, pid, i), ball(side, per, i)) > 2.0 for i in range(a + M, b - M))


def p15(side, notes):
    ok = bad = 0
    n = h.TEAM[side][1]["n"]
    for ln in run_q("P15", side):
        if " true " not in ln[:12] and not ln.strip().startswith("true"):
            continue
        m = re.search(r"P(\d) .* p=metrica-(\S+), r=([\d:.\-]+)", ln)
        per, pid, r = int(m.group(1)), m.group(2), span(m.group(3))
        a, b = fr(per, r[0]), fr(per, r[1])
        N = h.TEAM[side][per]["n"]
        base = forward_cond(side, per, pid)
        runs = state_runs(lambda i: base(i) and pos(side, per, pid, i)[0] <= last_line(side, per, i), N, bridge=5)
        problems = []
        if not covered(runs, a, b):
            problems.append("not one onside forward run")
        if not not_near_ball(side, per, pid, a, b):
            problems.append("runner within 2 m of the ball")
        if not any(pos(side, per, pid, i)[0] > ball(side, per, i)[0] for i in (a - 1, a, a + 1)):
            problems.append("runner not ahead of the ball at the start")
        if problems:
            bad += 1; notes.append(f"  P15 {side} P{per} {pid} r={m.group(3)}: " + "; ".join(problems))
        else:
            ok += 1
    return ok, bad


def p26_p30_p28_common(side, q, notes):
    """P26, P30: a `moving` state, then a receipt within 1 s of its end."""
    ok = bad = 0
    for ln in run_q(q, side):
        if not ln.strip().startswith("true"):
            continue
        m = re.search(r"P(\d) (\S+) - (\S+)\s+p=metrica-(\S+), m=([\d:.\-]+)", ln)
        per, pid, mm = int(m.group(1)), m.group(4), span(m.group(5))
        clip_end = secs(m.group(3))
        rt = clip_end - 2.0
        a, b = fr(per, mm[0]), fr(per, mm[1])
        N = h.TEAM[side][per]["n"]
        if q == "P26":
            cond = lambda i: speed(side, per, pid, i) >= 3.0
        else:
            cond = lambda i: speed(side, per, pid, i) >= 3.0 and vel(side, per, pid, i)[0] < 0
        runs = state_runs(cond, N)
        problems = []
        if not covered(runs, a, b):
            problems.append("not one moving run")
        rec = find_receipt(side, pid, per, rt)
        if rec is None:
            problems.append("no receipt by this player at the clip end - 2 s")
        else:
            t, x, y = rec
            if not (mm[1] <= t + 0.12 and t - mm[1] <= 1.12):
                problems.append(f"receipt at {t:.1f} not within 1 s after m.end {mm[1]:.1f}")
            i_s, i_e, i_r = a, b, fr(per, t)
            if q == "P26":
                def shape(i):
                    fl, fi = first_line(side, per, i), final_line(side, per, i)
                    hw = max(abs(p[1]) for p in opp_x(side, per, i) if p[0] >= fi - 5)
                    return fl, fi, hw
                fl, fi, hw = shape(i_s); p0 = pos(side, per, pid, i_s)
                s0 = fl <= p0[0] <= fi and abs(p0[1]) <= hw
                fl, fi, hw = shape(i_e); p1 = pos(side, per, pid, i_e)
                s1 = fl <= p1[0] <= fi and abs(p1[1]) <= hw
                fl, fi = first_line(side, per, i_r), final_line(side, per, i_r)
                if not s0: problems.append("start position not in shape")
                if s1: problems.append("end position still in shape")
                if not (fl <= x <= fi): problems.append("receipt not between first and final line")
            else:   # P30
                def offside(i):
                    p = pos(side, per, pid, i)
                    xs = sorted((q_[0] for q_ in opp_x(side, per, i, keeper=True)), reverse=True)
                    return p[0] > 0 and p[0] > ball(side, per, i)[0] and p[0] > xs[1]
                if not offside(i_s): problems.append("not in an offside position at m.start")
                if offside(i_r): problems.append("still offside at the receipt")
                if not x < final_line(side, per, i_r): problems.append("receipt not before the final line")
        if problems:
            bad += 1; notes.append(f"  {q} {side} P{per} {pid} m={m.group(5)}: " + "; ".join(problems))
        else:
            ok += 1
    return ok, bad


def p05(side, notes):
    ok = bad = 0
    for ln in run_q("P05", side):
        if not ln.strip().startswith("true"):
            continue
        m = re.search(r"P(\d) .* m=([\d:.\-]+)", ln)
        per, mm = int(m.group(1)), span(m.group(2))
        a, b = fr(per, mm[0]), fr(per, mm[1])

        def ok_frame(i):
            xs = sorted(p[0] for p in us_outfield(side, per, i).values())
            return xs[0] <= -32.5 and xs[2] - xs[0] <= 5 and sum(1 for x in xs if x <= xs[0] + 15) >= 7
        bad_frames = [i for i in range(a + M, b - M) if not ok_frame(i)]
        problems = []
        if bad_frames:
            problems.append(f"{len(bad_frames)} frames fail the shape tests")
        if mm[1] - mm[0] < 2.95:
            problems.append("shorter than 3 s")
        before = [r for r in EV if r[0].lower() == OTHER[side] and r[1] == "SET PIECE" and int(r[3]) == per
                  and r[2] in ("CORNER KICK", "FREE KICK", "PENALTY") and mm[0] - 10 <= float(r[5]) - FIRST[per] <= mm[0]]
        if before:
            problems.append("an opposition restart in the 10 s before")
        if problems:
            bad += 1; notes.append(f"  P05 {side} P{per} m={m.group(2)}: " + "; ".join(problems))
        else:
            ok += 1
    return ok, bad


def p18(side, notes):
    ok = bad = 0
    for ln in run_q("P18", side):
        if not ln.strip().startswith("true"):
            continue
        m = re.search(r"P(\d) (\S+) - (\S+)\s+a=", ln)
        per = int(m.group(1))
        at, ct = secs(m.group(2)) + 2.0, secs(m.group(3)) - 3.0     # clip = a.t - 2 s .. c.t + 3 s
        P = [p for p in passes(side) if p[2] == per]
        A = [p for p in P if abs(p[3] - at) <= 0.12]
        problems = []
        found = False
        for a in A:
            for b in P:
                if b[0] == a[1] and b[1] not in (a[0], a[1]) and 0 <= b[3] - a[3] <= 6.0 and abs(b[4] - ct) <= 0.12:
                    # a run by the third man (b's recipient): 5.5 m/s toward their goal for >= 1 s, starting at/after a.t, containing b.t
                    pid = b[1]
                    N = h.TEAM[side][per]["n"]
                    runs = state_runs(lambda i: speed(side, per, pid, i) >= 5.5 and vel(side, per, pid, i)[0] > 0, N)
                    ia, ib = fr(per, a[3]), fr(per, b[3])
                    if any(r0 >= ia - M and r0 <= ib and r1 > ib for r0, r1 in runs):
                        c_x = [x for p_, pr, rt, x, y in receipts(side) if p_ == b[1] and pr == per and abs(rt - b[4]) <= 0.12]
                        found = True
                        ic = fr(per, ct)
                        cl = [p for p in [pos(side, per, o, ic) for o in h.TEAM[OTHER[side]][per]["xy"]]
                              if p[0] == p[0]]
                        # receipt location again from the pass end
                        rr = find_receipt(side, b[1], per, b[4])
                        if rr:
                            near = [o for o in h.TEAM[OTHER[side]][per]["xy"]
                                    if math.dist(pos(side, per, o, ic), (rr[1], rr[2])) <= 3.0]
                            if near:
                                problems.append(f"{len(near)} opponents within 3 m of the receipt")
        if not found:
            problems.append("no pass chain a->b->c with a third-man run")
        if problems:
            bad += 1; notes.append(f"  P18 {side} P{per} {m.group(2)}-{m.group(3)}: " + "; ".join(problems))
        else:
            ok += 1
    return ok, bad


def search_p28(side):
    """P28 completeness: any moving_away -> forward_run -> receipt beyond the final line, ignoring nothing."""
    hits = []
    for per in (1, 2):
        N = h.TEAM[side][per]["n"]
        for pid in h.TEAM[side][per]["xy"]:
            if pid == h.KEEPER[side]:
                continue
            away = state_runs(lambda i: speed(side, per, pid, i) >= 3 and vel(side, per, pid, i)[0] < 0, N)
            fwd = state_runs(forward_cond(side, per, pid), N, bridge=5)
            for a0, a1 in away:
                for f0, f1 in fwd:
                    if f0 >= a1 and (f0 - a1) / HZ <= 0.5:
                        for p_, pr, rt, x, y in receipts(side):
                            if p_ == pid and pr == per and f0 / HZ <= rt - h.T0[per] + 0.04 and rt <= (f1 / HZ + h.T0[per]) + 1 \
                                    and x > final_line(side, per, fr(per, rt)):
                                hits.append((per, pid, a0, f0, rt))
    return hits


def search_p29(side):
    hits = []
    for per in (1, 2):
        N = h.TEAM[side][per]["n"]
        for pid in h.TEAM[side][per]["xy"]:
            if pid == h.KEEPER[side]:
                continue
            for f0, f1 in state_runs(forward_cond(side, per, pid), N, bridge=5):
                s, e = f0, f1 - 1
                if not (pos(side, per, pid, s)[0] <= last_line(side, per, s) and pos(side, per, pid, e)[0] > last_line(side, per, e)):
                    continue
                fs, fe = final_line(side, per, s), final_line(side, per, e)
                ss, se = second_line(side, per, s), second_line(side, per, e)
                if None in (fs, fe, ss, se):
                    continue
                pe = pos(side, per, pid, e)
                if not any(p[0] >= fs - 5 and math.dist(p, pe) <= 4 for p in opp_x(side, per, s)):
                    continue
                if fe - fs >= 2 and (fe - se) - (fs - ss) >= 2:
                    hits.append((per, pid, s, e))
    return hits


def search_p21(side):
    """P21 geometry only (a superset): line height >= -17.5 for 30 s (bridge 15 s), then <= -27.5 for 30 s within 3 min, period 2, after 35 min."""
    out = []
    for per in (2,):
        N = h.TEAM[side][per]["n"]

        def lh(i):
            xs = sorted(p[0] for p in us_outfield(side, per, i).values())
            return sum(xs[:4]) / 4
        hi = state_runs(lambda i: lh(i) >= -17.5, N, bridge=15 * 25, minlen=30, start=0)
        lo = state_runs(lambda i: lh(i) <= -27.5, N, bridge=15 * 25, minlen=30, start=0)
        for h0, h1 in hi:
            if h0 / HZ + h.T0[per] < 35 * 60:
                continue
            for l0, l1 in lo:
                if l0 >= h1 and (l0 - h1) / HZ <= 180:
                    out.append((h0 / HZ, h1 / HZ, l0 / HZ))
        out.append(("high runs", len(hi), "low runs", len(lo)))
    return out


if __name__ == "__main__":
    want = WANT or ["P15", "P05", "P18", "P26", "P30", "P28", "P29", "P21"]
    for q in want:
        notes = []
        if q in ("P15", "P05", "P18", "P26", "P30"):
            f = {"P15": p15, "P05": p05, "P18": p18}.get(q)
            tot = [0, 0]
            for side in SIDES:
                ok, bad = f(side, notes) if f else p26_p30_p28_common(side, q, notes)
                tot[0] += ok; tot[1] += bad
            print(f"{q}: {tot[0]} true answers checked and correct, {tot[1]} with a problem")
        elif q == "P28":
            print("P28: interpreter returns 0 / 0; independent search finds", [search_p28(s) for s in SIDES])
        elif q == "P29":
            print("P29: interpreter returns 0 / 0; independent search finds", [search_p29(s) for s in SIDES])
        elif q == "P21":
            print("P21: interpreter returns 0 (home); geometry-only search (superset) finds", [search_p21(s) for s in SIDES])
        for l in notes:
            print(l)
        sys.stdout.flush()
