"""Compare three published definitions of a cross, written in PitchQL, on the same
StatsBomb matches, against each other and against StatsBomb's own human-tagged `cross`
flag (a label: no query reads it).

    python3 scripts/compare_cross.py        # the 8 StatsBomb matches in data/statsbomb

Writes the table used in docs/definitions.md.
"""
import sys
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pitchql.evaluate import run_pattern  # noqa: E402
from pitchql.load_statsbomb import load_match  # noqa: E402
from pitchql.model import US  # noqa: E402
from pitchql.syntax import parse_file  # noqa: E402

MATCHES = [3795506, 3788741, 3788742, 3788743, 3788744, 3788747, 3788769, 3788770]
DEFS = {
    "Opta (P12)": ROOT / "queries" / "P12.pql",
    "StatsBomb spec": ROOT / "queries" / "definitions" / "cross_statsbomb.pql",
    "Wyscout": ROOT / "queries" / "definitions" / "cross_wyscout.pql",
}


def main():
    progs = {k: parse_file(p) for k, p in DEFS.items()}
    found = {k: set() for k in DEFS}
    label = set()
    passes = 0
    for mid in MATCHES:
        for us in ("home", "away"):
            m = load_match(ROOT / "data" / "statsbomb", mid, us=us)
            for e in m.events:
                if e.team == US and e.type == "pass":
                    passes += 1
                    if e.subtype == "cross":      # the loader keeps the tag as subtype; no query reads it
                        label.add((mid, e.id))
            for k, p in progs.items():
                for r in run_pattern(m, p, p.patterns[0]):
                    found[k].add((mid, r.bindings["c"].id))
    print(f"{len(MATCHES)} matches, both teams as US: {passes} passes, {len(label)} tagged as crosses by StatsBomb\n")
    print("| definition | crosses | agree with StatsBomb's tag | tagged crosses it finds | its crosses the tag also has |")
    print("|---|---|---|---|---|")
    for k, s in found.items():
        both = len(s & label)
        print(f"| {k} | {len(s)} | {both} | {both / len(label):.0%} | {both / len(s):.0%} |")
    print("\n| pair | in both | only in first | only in second | Jaccard |")
    print("|---|---|---|---|---|")
    for a, b in combinations(found, 2):
        x, y = found[a], found[b]
        print(f"| {a} / {b} | {len(x & y)} | {len(x - y)} | {len(y - x)} | {len(x & y) / len(x | y):.2f} |")
    every = set.intersection(*found.values())
    anyd = set.union(*found.values())
    print(f"\nAll three agree on {len(every)} passes; at least one calls {len(anyd)} a cross "
          f"({len(anyd) - len(every)} are disputed).")


if __name__ == "__main__":
    main()
