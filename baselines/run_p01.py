"""Run the P01 pandas baseline and PitchQL P01 on the same StatsBomb matches and compare.

    python3 baselines/run_p01.py            # needs pandas and the 6 matches in data/statsbomb

The flat table the baseline needs is built here from our loader (that work is not
counted in SIZES.md). Each team's x, y are in its own view (attacking +x), which is what
the baseline's zone tests assume. Also runs both without the press step, so the two are
compared on candidates and not only on an empty result.
"""
import importlib.util
import math
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pitchql.evaluate import Context, is_regain, run_pattern  # noqa: E402
from pitchql.load_statsbomb import load_match  # noqa: E402
from pitchql.model import OPP, US  # noqa: E402
from pitchql.syntax import parse, parse_file  # noqa: E402
from pitchql.types import check  # noqa: E402

MATCHES = (3795506, 3788741, 3788742, 3788743, 3788744, 3788747)

spec = importlib.util.spec_from_file_location("p01_pandas", ROOT / "baselines" / "P01_pandas.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)


def program(src):
    p = parse(src)
    p.defines = parse_file(ROOT / "queries" / "lib" / "events.pql").defines + p.defines
    errs = check(p)
    assert not errs, errs
    return p


SRC = (ROOT / "queries" / "P01.pql").read_text()
P01 = program(SRC)
P01_NO_PRESS = program(re.sub(r"\n\s*p\s*:\s*pressure[^\n]*", "", SRC))


def table(m):
    ctx = Context(m, P01)
    rows = []
    for i, e in enumerate(m.events):
        loc = e.location if isinstance(e.location, tuple) else None
        x, y = (float("nan"),) * 2 if loc is None else (loc if e.team == US else (-loc[0], -loc[1]))
        back = float("nan")
        if e.type == "pass" and loc and isinstance(e.end_location, tuple):
            dx, dy = e.end_location[0] - loc[0], e.end_location[1] - loc[1]
            if e.team == OPP:
                dx, dy = -dx, -dy
            if dx or dy:
                back = abs(math.degrees(math.atan2(dy, -dx)))       # 0 = straight back
        typ = e.type
        if is_regain(e):
            typ = "tackle_won" if e.type == "duel" else "recovery"
        elif e.type in ("recovery", "interception"):
            typ = e.type + "_failed"
        ahead = float("nan")
        fr = m.frames360.get(e.id)
        if fr and loc:     # listed players only: the baseline has no "unknown"
            ahead = sum(1 for p in fr.players if p.team == US and isinstance(p.loc, tuple) and p.loc[0] > loc[0])
        rows.append(dict(period=e.period, t=e.t, seq=e.seq, type=typ, team=e.team, x=x, y=y,
                         back_deg=back, poss_id=ctx.poss_of[i], ahead_cnt=ahead))
    return pd.DataFrame(rows)


def main():
    tot = [0, 0, 0, 0]
    print("match    US     | as written: pandas PitchQL | no press step: pandas PitchQL")
    for mid in MATCHES:
        for us in ("home", "away"):
            m = load_match(ROOT / "data" / "statsbomb", mid, us=us)
            ev = table(m)
            no_press = pd.concat([ev, ev[ev.type == "pass"].assign(type="pressure", team="US")])
            got = [len(base.p01(ev)), len(run_pattern(m, P01, P01.patterns[0])),
                   len(base.p01(no_press)), len(run_pattern(m, P01_NO_PRESS, P01_NO_PRESS.patterns[0]))]
            tot = [a + b for a, b in zip(tot, got)]
            print(f"{mid}  {us:5}  | {got[0]:17} {got[1]:7} | {got[2]:20} {got[3]:7}")
    print(f"total          | {tot[0]:17} {tot[1]:7} | {tot[2]:20} {tot[3]:7}")


if __name__ == "__main__":
    main()
