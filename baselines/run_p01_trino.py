"""Run the P01 MATCH_RECOGNIZE baseline in Trino next to PitchQL and pandas.

    python3 baselines/run_p01_trino.py      # needs a running Trino (baselines/TRINO.md),
                                            # pandas and the 6 matches in data/statsbomb

The table is the one run_p01.py builds for pandas, so all three see the same input.
The query is P01_match_recognize.sql, changed only to partition by match and team.
"""
import collections
import csv
import io
import math
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "baselines"))
import run_p01 as rp  # noqa: E402
from tests.test_interpreter import PITCH, Build, OPP, US, press_trap_match  # noqa: E402

SERVER = "http://127.0.0.1:8089"
COLS = ["period", "t", "seq", "type", "team", "x", "y", "back_deg", "poss_id", "ahead_cnt"]
INTS = {"period", "seq", "poss_id", "ahead_cnt"}


def press_between_build_up():
    """A true press-trap with our press between their two build-up passes."""
    b = Build()
    b.add("pass", OPP, 1, (30.0, -20.0), (28.0, -22.0))
    b.add("pressure", US, 2, (28.0, -21.0))
    b.add("pass", OPP, 3, (30.0, -20.0), (28.0, -22.0))
    b.add("pass", OPP, 10, (25.0, -25.0), (40.0, -25.0))
    r = b.add("recovery", US, 15, (30.0, -20.0))
    b.frame(r, [35, 36, 37, 38] + [10.0] * 6, PITCH)
    return b.match()


def literal(col, v):
    if isinstance(v, str):
        return "'%s'" % v
    if math.isnan(v):
        return "CAST(NULL AS %s)" % ("integer" if col in INTS else "double")
    return str(int(v)) if col in INTS else "DOUBLE '%r'" % float(v)


def trino(sql):
    with tempfile.NamedTemporaryFile("w", suffix=".sql") as f:
        f.write(sql)
        f.flush()
        out = subprocess.run(["trino", "--server", SERVER, "--catalog", "memory", "--schema", "default",
                              "--output-format", "CSV_HEADER", "-f", f.name],
                             capture_output=True, text=True)
    if out.returncode:
        sys.exit(out.stderr)
    return out.stdout


def main():
    cases = [("made-up: true", 1, "toy", press_trap_match()),
             ("made-up: regain too late", 2, "toy", press_trap_match(regain_t=18.1)),
             ("made-up: press between build-up", 3, "toy", press_between_build_up())]
    for mid in rp.MATCHES:
        for us in ("home", "away"):
            cases.append((f"{mid} {us}", mid, us, rp.load_match(ROOT / "data" / "statsbomb", mid, us=us)))

    trino("DROP TABLE IF EXISTS events; CREATE TABLE events (match_id integer, us varchar, period integer, "
          "t double, seq integer, type varchar, team varchar, x double, y double, back_deg double, "
          "poss_id integer, ahead_cnt integer);")
    counts = {}
    for name, mid, us, match in cases:
        ev = rp.table(match)
        rows = ["(%d,'%s',%s)" % (mid, us, ",".join(literal(c, v) for c, v in zip(COLS, r)))
                for r in ev[COLS].itertuples(index=False)]
        for i in range(0, len(rows), 500):
            trino("INSERT INTO events VALUES " + ",".join(rows[i:i + 500]) + ";")
        counts[name] = (len(rp.run_pattern(match, rp.P01, rp.P01.patterns[0])), len(rp.base.p01(ev)))

    sql = (ROOT / "baselines" / "P01_match_recognize.sql").read_text()
    sql = sql.replace("PARTITION BY period", "PARTITION BY match_id, us, period")
    found = collections.Counter((int(r["match_id"]), r["us"]) for r in csv.DictReader(io.StringIO(trino(sql))))

    print(f"{'case':34} PitchQL pandas MATCH_RECOGNIZE")
    for name, mid, us, _ in cases:
        pq, pd_ = counts[name]
        print(f"{name:34} {pq:7} {pd_:6} {found[(mid, us)]:15}")


if __name__ == "__main__":
    main()
