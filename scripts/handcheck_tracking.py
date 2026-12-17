"""Hand check of tracking answers (docs/handcheck_tracking.md).

  python3 scripts/handcheck_tracking.py metrica [data/metrica]
  python3 scripts/handcheck_tracking.py idsse   [data/idsse]

Independent of the interpreter: it reads the raw files itself and applies the conditions of
P22 and P14 as written in queries/*.pql, frame by frame, with its own speed arithmetic
(IDSSE's own speed column is not used, D-025). The only thing it takes from pitchql is the
printed list of answers (it runs `python -m pitchql run`).

It checks each printed answer (soundness): the state holds on every frame inside the printed
interval, apart from a 2-frame margin at each edge, because the printed times have 0.1 s
resolution. It does not search for answers the interpreter missed, except for P22's geometry.
What needs a human (who has the ball; dead balls) is not decided here: it is listed as a note.
"""
import csv
import math
import re
import subprocess
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = sys.argv[1] if len(sys.argv) > 1 else "metrica"
DATA = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / SRC
HZ, DIFF, DT = 25.0, 5, 0.04   # semantics 1.5 / D-025: speed over 5 frames (0.2 s), backward
M = 2                          # frames of margin at the edges of a printed interval


class Track:
    """x and y of one player over one period, frame by frame; NaN when not on the pitch."""
    def __init__(self, xs, ys):
        self.xs, self.ys = xs, ys

    def __getitem__(self, i):
        return (self.xs[i], self.ys[i])


# TEAM[side][period] = {"xy": {player: Track}, "ball": Track, "n": frames}; T0[period] = clock of frame 0
TEAM = {"home": {}, "away": {}}
T0, KEEPER, KICK = {}, {}, {}
POSS, ALIVE = {}, {}   # IDSSE provider flags per period: who has the ball (1 home, 2 away), ball alive (1) or dead (0)


def load_metrica():
    for side in ("home", "away"):
        rows = list(csv.reader(open(DATA / f"Sample_Game_1_RawTrackingData_{side.title()}_Team.csv")))
        cols = {n: j for j, n in enumerate(rows[2]) if n.startswith("Player")}
        per_rows = {1: [], 2: []}
        for r in rows[3:]:
            per_rows[int(r[0])].append(r)
        for per, rs in per_rows.items():
            xy = {}
            for n, j in cols.items():
                xy[n] = Track([float(r[j]) * 105 - 52.5 for r in rs], [34 - float(r[j + 1]) * 68 for r in rs])
            TEAM[side][per] = {"xy": xy, "n": len(rs),
                               "ball": Track([float(r[-2]) * 105 - 52.5 for r in rs], [34 - float(r[-1]) * 68 for r in rs])}
            T0[per] = 0.04          # the first frame of a period is 0.04 s into it (loader doc)
    KEEPER.update(home="Player11", away="Player25")


def load_idsse():
    from datetime import datetime
    info = (DATA / "matchinfo_J03WMX.xml").read_text()
    home = re.search(r'HomeTeamId="([^"]+)"', info).group(1)
    for tm in re.finditer(r'<Team TeamId="([^"]+)".*?</Team>', info, re.S):
        side = "home" if tm.group(1) == home else "away"
        kp = re.search(r'PersonId="([^"]+)"[^>]*Starting="true"[^>]*PlayingPosition="TW"', tm.group(0))
        KEEPER[side] = kp.group(1)

    def wall(s):
        return datetime.fromisoformat(s).timestamp()

    kick = KICK
    ev = (DATA / "events_J03WMX.xml").read_text()
    for m in re.finditer(r'EventTime="([^"]+)"[^>]*>\s*<KickOff [^>]*GameSection="(\w+)"', ev):
        kick[1 if m.group(2) == "firstHalf" else 2] = wall(m.group(1))
    raw = {1: {}, 2: {}}     # period -> (team key, person) -> {frame number: (wall, x, y)}
    cur = None
    fs = re.compile(r'<FrameSet GameSection="(\w+)"[^>]*TeamId="([^"]+)" PersonId="([^"]+)"')
    fr = re.compile(r'<Frame N="(\d+)" T="([^"]+)" X="([-\d.]+)" Y="([-\d.]+)"')
    with open(DATA / "positions_J03WMX.xml") as f:
        for line in f:
            if line.startswith("<FrameSet"):
                m = fs.match(line)
                cur = (1 if m.group(1) == "firstHalf" else 2, m.group(2), m.group(3))
                raw[cur[0]].setdefault((cur[1], cur[2]), {})
            elif line.startswith("<Frame ") and cur:
                m = fr.match(line)
                raw[cur[0]][(cur[1], cur[2])][int(m.group(1))] = (m.group(2), float(m.group(3)), float(m.group(4)))
    away = re.search(r'GuestTeamId="([^"]+)"', info).group(1)
    ballfr = re.compile(r'<Frame N="(\d+)" .*BallPossession="(\d)" BallStatus="(\d)"')
    sec = None
    with open(DATA / "positions_J03WMX.xml") as f:      # second pass: the provider's ball flags
        for line in f:
            if line.startswith("<FrameSet"):
                sec = (1 if 'GameSection="firstHalf"' in line else 2) if 'TeamId="BALL"' in line else None
            elif sec and line.startswith("<Frame "):
                m = ballfr.match(line)
                POSS.setdefault(sec, {})[int(m.group(1))] = (int(m.group(2)), int(m.group(3)))
    for per, d in raw.items():
        ball = d[("BALL", next(p for (t, p) in d if t == "BALL"))]
        n0, n1 = min(ball), max(ball)
        T0[per] = wall(ball[n0][0]) - kick[per]
        n = n1 - n0 + 1
        POSS[per] = [POSS[per].get(n0 + i, (0, 0)) for i in range(n)]

        def track(frames):
            xs, ys = array("d", [math.nan]) * n, array("d", [math.nan]) * n
            for k, (_, x, y) in frames.items():
                if n0 <= k <= n1:
                    xs[k - n0], ys[k - n0] = x, y
            return Track(xs, ys)
        for side, tid in (("home", home), ("away", away)):
            TEAM[side][per] = {"xy": {p: track(fr_) for (t, p), fr_ in d.items() if t == tid}, "ball": track(ball), "n": n}


def attack_sign(side, per):
    """+1 if the team attacks toward +x in this period (its keeper starts at its own goal)."""
    k = TEAM[side][per]["xy"][KEEPER[side]]
    xs = [k.xs[i] for i in range(min(200, TEAM[side][per]["n"])) if k.xs[i] == k.xs[i]]
    return 1 if sum(xs) / len(xs) < 0 else -1


def frame_of(per, t):
    return round((t - T0[per]) / DT)


def outfield(side, per, i):
    out = {}
    for n, v in TEAM[side][per]["xy"].items():
        if n != KEEPER[side] and v.xs[i] == v.xs[i]:
            out[n] = (v.xs[i], v.ys[i])
    return out


def width(side, per, i):
    ys = [y for _, y in outfield(side, per, i).values()]
    return max(ys) - min(ys)


def secs(s):
    m = re.fullmatch(r"(\d+):(\d+\.\d)", s)
    return int(m.group(1)) * 60 + float(m.group(2))


def span(s):
    a, b = s.split("-")
    return secs(a), secs(b)


def run(query, side):
    out = subprocess.run([sys.executable, "-m", "pitchql", "run", str(ROOT / "queries" / query), "--source", SRC,
                          "--us", side, "--limit", "100", "--data", str(DATA)],
                         capture_output=True, text=True, cwd=ROOT).stdout
    return [l for l in out.splitlines() if l.startswith("   ")]


def check_p22(side):
    lines = run("P22.pql", side)
    ok = bad = 0
    notes = []
    for ln in lines:
        m = re.search(r"P(\d) .* w=(\S+), n=(\S+)", ln)
        per = int(m.group(1))
        w, n = span(m.group(2)), span(m.group(3))
        iw = (frame_of(per, w[0]), frame_of(per, w[1]))
        inn = (frame_of(per, n[0]), frame_of(per, n[1]))
        problems = []
        if not all(width(side, per, i) >= 50 for i in range(iw[0] + M, iw[1] - M)):
            problems.append("width < 50 inside w")
        if not all(width(side, per, i) <= 40 for i in range(inn[0] + M, inn[1] - M)):
            problems.append("width > 40 inside n")
        if w[1] - w[0] < 0.95:
            problems.append("w shorter than 1 s")
        if n[1] - n[0] < 2.95:
            problems.append("n shorter than 3 s")
        if not (0 <= n[0] - w[1] <= 10.05):
            problems.append("gap not within 10 s")
        a, b = iw[1], inn[0] + 1
        mx = lambda i: max(y for _, y in outfield(side, per, i).values())
        mn = lambda i: min(y for _, y in outfield(side, per, i).values())
        if not (mx(b) < mx(a) and mn(b) > mn(a)):
            problems.append("n.start not inside w.end")
        if problems:
            bad += 1
            notes.append(f"  P{per} w={m.group(2)} n={m.group(3)}: " + "; ".join(problems))
        else:
            ok += 1
    return ok, bad, notes


def check_p14(side):
    opp = "away" if side == "home" else "home"
    lines = run("P14.pql", side)
    ok = bad = 0
    notes = []
    for ln in lines:
        m = re.search(r"P(\d) .* p=(?:metrica-)?(\S+), r=(\S+), b=(\S+)", ln)
        per, pl = int(m.group(1)), m.group(2)
        r, b = span(m.group(3)), span(m.group(4))
        T = TEAM[side][per]
        sg = attack_sign(side, per)
        xy = T["xy"][pl]
        fr = (frame_of(per, r[0]), frame_of(per, r[1]))
        problems = []

        def vel(i):
            j = i - DIFF
            return ((xy.xs[i] - xy.xs[j]) * sg * HZ / DIFF, (xy.ys[i] - xy.ys[j]) * sg * HZ / DIFF)

        fails = 0
        for i in range(fr[0] + M, fr[1] - M):
            vx, vy = vel(i)
            sp = math.hypot(vx, vy)
            if not (sp >= 5.5 and vx >= sp * 0.7071):
                fails += 1
        if fails > 5:   # BRIDGE 0.2 s
            problems.append(f"{fails} frames fail speed/heading")
        if r[1] - r[0] < 0.95:
            problems.append("run shorter than 1 s")
        near = [i for i in range(fr[0] + M, fr[1] - M) if math.dist(xy[i], T["ball"][i]) <= 2.0]
        if near:   # carrier test is "nearest player of the team in possession within 2 m": a strong necessary check
            problems.append(f"ball within 2 m of the runner in {len(near)} frames")
        last = lambda i: max(x for x, _ in outfield(opp, per, i).values()) if sg == 1 else -min(x for x, _ in outfield(opp, per, i).values())
        px = lambda i: xy.xs[i] * sg
        i0 = fr[0] + 1
        if not px(i0) <= last(i0):
            problems.append("already beyond the line at run start")
        if not [i for i in range(frame_of(per, b[0]) + 1, frame_of(per, b[1])) if px(i) > last(i)]:
            problems.append("never beyond their last line in b")
        if not (b[0] < r[1] and b[1] > r[0]):
            problems.append("b does not overlap r")
        if problems:
            bad += 1
            notes.append(f"  P{per} {pl} r={m.group(3)}: " + "; ".join(problems))
        else:
            ok += 1
    return ok, bad, notes


def check_p25_moving(side):
    """P25, the `moving` state only: speed >= 3 m/s for >= 1 s. The line tests (first_line) and the receipt
    are not re-done here: first_line clusters their players into lines (lowest_line, 5 m gap)."""
    ok = bad = 0
    notes = []
    for ln in run("P25.pql", side):
        m = re.search(r"P(\d) .* p=(?:metrica-)?(\S+), m=(\S+), r=", ln)
        per, pl, mm = int(m.group(1)), m.group(2), span(m.group(3))
        xy = TEAM[side][per]["xy"][pl]
        fr = (frame_of(per, mm[0]), frame_of(per, mm[1]))
        low = [i for i in range(fr[0] + M, fr[1] - M)
               if math.hypot(xy.xs[i] - xy.xs[i - DIFF], xy.ys[i] - xy.ys[i - DIFF]) * HZ / DIFF < 3.0]
        if low or mm[1] - mm[0] < 0.95:
            bad += 1
            notes.append(f"  P{per} {pl} m={m.group(3)}: {len(low)} frames under 3 m/s, length {mm[1] - mm[0]:.1f} s")
        else:
            ok += 1
    return ok, bad, notes


def strip(per, a, b, side):
    """IDSSE events between a and b seconds of the period (clock = wall time minus the period's kick-off)."""
    from datetime import datetime
    ev = (DATA / "events_J03WMX.xml").read_text()
    info = (DATA / "matchinfo_J03WMX.xml").read_text()
    names = {m.group(1): m.group(2) for m in re.finditer(r'PersonId="([^"]+)" ShirtNumber="(\d+)"', info)}
    teams = {"home": re.search(r'HomeTeamId="([^"]+)"', info).group(1), "away": re.search(r'GuestTeamId="([^"]+)"', info).group(1)}
    inv = {v: k for k, v in teams.items()}
    rows = []
    for m in re.finditer(r'<Event [^>]*EventTime="([^"]+)"[^>]*>\s*<(\w+) ([^>]*?)/?>', ev):
        t = datetime.fromisoformat(m.group(1)).timestamp()
        pr = 1 if t < KICK[2] else 2
        if pr != per or not (a <= t - KICK[per] <= b) or m.group(2) == "Delete":
            continue
        at = dict(re.findall(r'(\w+)="([^"]*)"', m.group(3)))
        team = at.get("Team") or at.get("WinnerTeam") or at.get("TeamFouled")
        who = at.get("Player") or at.get("Winner") or at.get("Fouler")
        extra = at.get("Evaluation") or at.get("Type") or at.get("FoulType") or ""
        rows.append((t - KICK[per], inv.get(team, "-"), m.group(2), extra, names.get(who, "")))
    for t, tm, typ, extra, who in sorted(rows):
        mark = "US " if tm == side else "OPP" if tm in ("home", "away") else " - "
        print(f"      {t:7.1f} {mark} {typ:<14} {extra:<22} #{who}")


def possession_report(side):
    """IDSSE only. For each P22 / P14 answer: how much of it the provider's own flags agree with
    (BallPossession = who has the ball, BallStatus = alive / dead). These flags are the provider's labels:
    used here to check, never read by the language (independence rule)."""
    me = 1 if side == "home" else 2
    for name, lines in (("P22", run("P22.pql", side)), ("P14", run("P14.pql", side))):
        for ln in lines:
            if name == "P22":
                m = re.search(r"P(\d) .* w=(\S+), n=(\S+)", ln)
                per, parts = int(m.group(1)), [("w", span(m.group(2))), ("n", span(m.group(3)))]
            else:
                m = re.search(r"P(\d) .* s=poss US (\S+), p=(\S+), r=([\d:.\-]+)", ln)
                per, parts = int(m.group(1)), [("run", span(m.group(4)))]
            print(f"  {name} US={side} P{per} " + " ".join(f"{k}={v[0]:.1f}-{v[1]:.1f}" for k, v in parts))
            for k, (a, b) in parts:
                fr = range(frame_of(per, a) + M, frame_of(per, b) - M)
                flags = [POSS[per][i] for i in fr]
                opp = sum(1 for p, st in flags if p == 3 - me)
                us = sum(1 for p, st in flags if p == me)
                dead = sum(1 for p, st in flags if st == 0)
                need = "OPP" if name == "P22" else "US"
                print(f"    {k}: provider says OPP has the ball {100 * opp / len(flags):.0f}%, US {100 * us / len(flags):.0f}%, "
                      f"ball dead {100 * dead / len(flags):.0f}% of {len(flags)} frames (the query needs {need})")


def runs_where(cond, n):
    out, start = [], None
    for i in range(n):
        if cond(i) and start is None:
            start = i
        if not cond(i) and start is not None:
            out.append((start, i)); start = None
    if start is not None:
        out.append((start, n))
    return out


def geometry_candidates(side):
    """P22 geometry only (wide >= 1 s, then narrow >= 3 s within 10 s), ignoring who has the ball."""
    cnt = 0
    for per in (1, 2):
        n = TEAM[side][per]["n"]
        wide = [r for r in runs_where(lambda i: width(side, per, i) >= 50, n) if r[1] - r[0] >= 25]
        narrow = [r for r in runs_where(lambda i: width(side, per, i) <= 40, n) if r[1] - r[0] >= 75]
        for w in wide:
            if any(nn[0] >= w[1] and nn[0] - w[1] <= 250 for nn in narrow):
                cnt += 1
    return cnt


if __name__ == "__main__":
    (load_metrica if SRC == "metrica" else load_idsse)()
    if len(sys.argv) > 3 and sys.argv[3] == "--possession" and SRC == "idsse":
        for side in ("home", "away"):
            possession_report(side)
        sys.exit(0)
    if len(sys.argv) > 6 and sys.argv[3] == "--strip":   # --strip PERIOD FROM TO SIDE
        strip(int(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6]), sys.argv[7])
        sys.exit(0)
    for side in ("home", "away"):
        for name, fn in (("P22", check_p22), ("P14", check_p14)):
            ok, bad, notes = fn(side)
            print(f"{name} US={side}: {ok} correct, {bad} with a problem")
            for l in notes:
                print(l)
    if SRC == "metrica":
        for side in ("home", "away"):
            ok, bad, notes = check_p25_moving(side)
            print(f"P25 (moving state only) US={side}: {ok} correct, {bad} with a problem")
            for l in notes:
                print(l)
    for side in ("home", "away"):
        print(f"P22 geometry-only candidates US={side}: {geometry_candidates(side)}")
