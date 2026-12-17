"""The two real press-traps traced in docs/press_trap_offline.md, checked against the
StatsBomb files (asked for in PR #24). Skipped unless both matches are downloaded:

    B=https://raw.githubusercontent.com/statsbomb/open-data/master/data
    for id in 3788770 3788769; do
      curl -sSfL -o data/statsbomb/events_$id.json $B/events/$id.json
      curl -sSfL -o data/statsbomb/360_$id.json    $B/three-sixty/$id.json; done
"""
import unittest
from pathlib import Path

from pitchql.evaluate import run_pattern
from pitchql.model import US
from pitchql.syntax import parse_file

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "statsbomb"
HAVE = all((D / f"{k}_{m}.json").exists() for k in ("events", "360") for m in (3788770, 3788769))

# (seq, clock "m:ss.s", team, type, location, end location) as written in the doc's tables
TRACES = {
    (3788770, "away"): ([
        (493, "10:43.0", "OPP", "pass", (43.0, -15.4), (37.0, -31.0)),
        (496, "10:44.6", "US", "pressure", (32.2, -31.2), None),
        (497, "10:45.1", "OPP", "pass", (37.0, -32.6), (5.8, -31.0)),
        (498, "10:46.5", "US", "pressure", (5.0, -31.4), None),
        (501, "10:48.5", "OPP", "pass", (10.8, -33.1), (19.2, -25.9)),
        (506, "10:55.3", "US", "recovery", (1.4, 19.0), None),
    ], [6.7, 6.8, 10.8, 15.7, 20.3, 25.6], (1, 641.0, 660.3)),
    (3788769, "home"): ([
        (47, "1:31.4", "OPP", "pass", (47.6, -25.5), (44.4, -25.8)),
        (49, "1:43.7", "OPP", "pass", (39.7, -33.9), (36.6, -23.7)),
        (52, "1:44.5", "OPP", "pass", (36.6, -24.5), (35.7, -30.3)),
        (55, "1:45.4", "OPP", "pass", (35.7, -30.3), (10.1, -15.1)),
        (56, "1:47.4", "US", "pressure", (7.0, -12.5), None),
        (59, "1:47.9", "OPP", "pass", (6.9, -13.4), (11.1, -9.3)),
        (63, "1:50.2", "US", "recovery", (11.2, -5.7), None),
    ], [16.5, 20.0, 27.9], (1, 89.4, 115.2)),
}


def clock(t):
    m, s = divmod(t, 60)
    return f"{int(m)}:{s:04.1f}"


@unittest.skipUnless(HAVE, "matches 3788770 and 3788769 not downloaded")
class RealTraces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pitchql.load_statsbomb import load_match
        cls.prog = parse_file(ROOT / "queries" / "P01.pql")
        cls.m = {k: load_match(D, k[0], us=k[1]) for k in TRACES}

    def test_traced_events_match_the_data(self):
        for k, (rows, _, _) in TRACES.items():
            by = {e.seq: e for e in self.m[k].events}
            for seq, t, team, typ, loc, end in rows:
                e = by[seq]
                self.assertEqual((clock(e.t), e.team, e.type), (t, team, typ), (k, seq))
                self.assertEqual(tuple(round(v, 1) for v in e.location), loc, (k, seq))
                if end:
                    self.assertEqual(tuple(round(v, 1) for v in e.end_location), end, (k, seq))

    def test_players_ahead_at_the_regain(self):
        for k, (rows, ahead, _) in TRACES.items():
            m = self.m[k]
            r = next(e for e in m.events if e.seq == rows[-1][0])
            xs = sorted(round(p.loc[0], 1) for p in m.frames360[r.id].players
                        if p.team == US and isinstance(p.loc, tuple) and p.loc[0] > r.location[0])
            for x in ahead:
                self.assertIn(x, xs, k)

    def test_interpreter_returns_the_traced_match(self):
        for k, (rows, _, clip) in TRACES.items():
            res = run_pattern(self.m[k], self.prog, self.prog.patterns[0])
            hit = [r for r in res if r.bindings["r"].seq == rows[-1][0]]
            self.assertEqual(len(hit), 1, k)
            self.assertIs(hit[0].truth, True)
            self.assertEqual((hit[0].clip[0], round(hit[0].clip[1], 1), round(hit[0].clip[2], 1)), clip)
            self.assertEqual(hit[0].bindings["bp"].seq, rows[-2][0])


if __name__ == "__main__":
    unittest.main()
