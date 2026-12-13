"""Run every query that is ready on the StatsBomb sample match, both teams as US.

  python3 scripts/run_queries.py      (needs data/statsbomb, see docs/loader_statsbomb.md)

Fails on a crash or an evaluation error. It does not check the results.
Queries that need tracking data report it and are not run.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pitchql.__main__ import main as pitchql  # noqa: E402
from tests.test_queries import NOT_YET_PASSING  # noqa: E402

NEEDS_INCLUDE_ONLY = {"P01", "P02"}   # listed as not passing, but run with the events library


def main() -> int:
    bad = []
    for path in sorted((ROOT / "queries").glob("*.pql")):
        if path.stem in NOT_YET_PASSING - NEEDS_INCLUDE_ONLY:
            continue
        print(f"== {path.stem}", flush=True)
        args = ["run", str(path), "--include", str(ROOT / "queries" / "lib" / "events.pql"),
                "--data", str(ROOT / "data" / "statsbomb"), "--limit", "0"]
        try:
            if pitchql(args):
                bad.append(path.stem)
        except Exception as e:   # keep going, so one run shows every broken query
            print(f"{type(e).__name__}: {e}")
            bad.append(path.stem)
    if bad:
        print("failed:", ", ".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
