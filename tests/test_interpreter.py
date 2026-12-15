"""Interpreter tests. Run: python3 -m unittest discover tests

Hand-built matches check the matcher's meaning; the StatsBomb sample (if downloaded)
checks the library and a regression on P20.
"""
import unittest
from pathlib import Path

from pitchql.evaluate import Context, is_regain, run_pattern
from pitchql.model import (OPP, PITCH, UNKNOWN, US, Event, Frame, Match, Period, PlayerPos, Team)
from pitchql.syntax import Program, SyntaxErr, parse, parse_file
from pitchql.types import check

ROOT = Path(__file__).resolve().parents[1]
LIB = parse_file(ROOT / "queries" / "lib" / "events.pql")
D = ROOT / "data" / "statsbomb"

PRESS_TRAP = """
PATTERN left_press_trap ON match M:
  b  : pass(team = OPP, location IN LeftBuildupThird@OPP){2,};
  p  : pressure(team = US)+ AFTER b.first BEFORE bp;
  bp : pass(team = OPP, angle_from_straight_back <= 45deg);
  r  : regain(team = US)
  WHERE r.location IN OppHalf@US
    AND same_possession(b.first, bp)
    AND gameclock(r) - gameclock(bp) <= 8s
    AND count(players(US, r.t) WHERE x > ball.x) >= 3
  RETURN clip(b.first.t - 2s, r.t + 5s);
"""


def prog(src: str) -> Program:
    p = parse(src)
    p.defines = LIB.defines + p.defines
    errs = check(p)
    assert not errs, errs
    return p


class Build:
    """A tiny match: 11 players a side (ids 1-11 US, 21-31 OPP; 1 and 21 are keepers)."""

    def __init__(self):
        self.events, self.frames = [], {}

    def add(self, typ, team, t, loc, end=None, player=None, outcome="succeeded", subtype=None):
        n = len(self.events)
        player = player or (5 if team == US else 25)
        e = Event(f"e{n}", typ, team, player, 1, float(t), n, loc, end, outcome,
                  None, "open_play", subtype)
        self.events.append(e)
        return e

    def frame(self, e, us_xs, seen=PITCH):
        players = [PlayerPos(US, (x, 0.0)) for x in us_xs]
        if seen is PITCH:   # whole pitch seen: list everyone
            players += [PlayerPos(US, (-50.0, 0.0), keeper=True)] if len(us_xs) < 11 else []
            players += [PlayerPos(OPP, (40.0 - i, 5.0), keeper=(i == 0)) for i in range(11)]
        self.frames[e.id] = Frame("freeze", e.period, e.t, e.location, list(seen), players)

    def match(self):
        starters = {US: [(i, i == 1) for i in range(1, 12)], OPP: [(i, i == 21) for i in range(21, 32)]}
        return Match("test", "test", Team(1, "Us", "home"), Team(2, "Them", "away"), Team(1, "Us", "home"),
                     [Period(1, 0.0, 2700.0)], self.events, self.frames, starters, [])


def press_trap_match(regain_t=15, ahead=(35, 36, 37, 38), seen=PITCH, n_build=3):
    b = Build()
    for k in range(n_build):           # their build-up on their left: x >= 17.5, y <= -11.33
        b.add("pass", OPP, 1 + k, (30.0, -20.0), (28.0, -22.0))
    b.add("pressure", US, 5, (28.0, -21.0))
    b.add("pass", OPP, 10, (25.0, -25.0), (40.0, -25.0))     # straight back toward their goal
    r = b.add("recovery", US, regain_t, (30.0, -20.0))
    b.frame(r, list(ahead) + [10.0] * (10 - len(ahead)), seen)
    return b.match()


class Matcher(unittest.TestCase):
    def run_one(self, m, src=PRESS_TRAP):
        p = prog(src)
        return run_pattern(m, p, p.patterns[0])

    def test_press_trap_true(self):
        res = self.run_one(press_trap_match())
        self.assertEqual(len(res), 1)
        self.assertIs(res[0].truth, True)
        self.assertEqual(len(res[0].bindings["b"]), 3)        # D-033: earliest start, all 3 passes
        self.assertEqual(res[0].clip, (1, 0.0, 20.0))

    def test_lines_of_players(self):
        """D-062: opposition outfield x = -30, -29 | -10, -9, -8 | 20, 21 form three lines."""
        b = Build()
        e = b.add("pass", US, 1, (0.0, 0.0), (5.0, 0.0))
        players = [PlayerPos(US, (float(x), 0.0)) for x in range(-20, -10)]
        players += [PlayerPos(OPP, (60.0, 0.0), keeper=True)]
        players += [PlayerPos(OPP, (float(x), 5.0)) for x in (-30, -29, -10, -9, -8, 20, 21)]
        b.frames[e.id] = Frame("freeze", e.period, e.t, e.location, list(PITCH), players)
        m = b.match()

        def hit(cond):
            src = ("PATTERN q ON match M:\n  e : event(team = US)\n  WHERE " + cond +
                   "\n  RETURN instant(e.t);")
            return len(self.run_one(m, src))
        S = "x OF players(OPP, e.t) WHERE NOT keeper"
        self.assertEqual(hit(f"lowest_line(1, 5m, 2, {S}) >= -29.6m AND lowest_line(1, 5m, 2, {S}) <= -29.4m"), 1)
        self.assertEqual(hit(f"lowest_line(2, 5m, 2, {S}) >= -9.1m AND lowest_line(2, 5m, 2, {S}) <= -8.9m"), 1)
        self.assertEqual(hit(f"highest_line(1, 5m, 2, {S}) >= 20.4m AND highest_line(1, 5m, 2, {S}) <= 20.6m"), 1)
        self.assertEqual(hit(f"highest_line(2, 5m, 2, {S}) >= -9.1m AND highest_line(2, 5m, 2, {S}) <= -8.9m"), 1)
        self.assertEqual(hit(f"lowest_line(4, 5m, 2, {S}) >= -100m"), 0)      # only 3 lines: none, so false
        self.assertEqual(hit(f"lowest_line(1, 5m, 3, {S}) >= -9.1m AND lowest_line(1, 5m, 3, {S}) <= -8.9m"), 1)  # min 3 skips the pair at -30

    def test_sum_of_nothing_is_zero(self):
        """D-063: the sum of no members is 0; max of no members is none."""
        b = Build()
        e = b.add("pass", US, 1, (0.0, 0.0), (5.0, 0.0))
        players = [PlayerPos(OPP, (60.0, 0.0), keeper=True)]
        b.frames[e.id] = Frame("freeze", e.period, e.t, e.location, list(PITCH), players)
        m = b.match()
        S = "x OF players(OPP, e.t) WHERE NOT keeper"

        def hit(cond):
            src = ("PATTERN q ON match M:\n  e : event(team = US)\n  WHERE " + cond +
                   "\n  RETURN instant(e.t);")
            return len(self.run_one(m, src))
        self.assertEqual(hit(f"sum({S}) = 0m"), 1)
        self.assertEqual(hit(f"sum({S}) >= 1m"), 0)
        self.assertEqual(hit(f"max({S}) >= -100m"), 0)

    def test_line_unknown_when_an_unseen_player_could_join_two(self):
        """D-062 with D-027: lines -30,-29 and -21,-20 are seen; one opponent is unseen in the
        strip -27 < x < -22. At -24.5 they would join both lines (mean -24.9), so a test that is
        true at both ends of the strip is still only unknown."""
        b = Build()
        e = b.add("pass", US, 1, (0.0, 0.0), (5.0, 0.0))
        players = [PlayerPos(US, (-50.0 + i, 30.0)) for i in range(10)] + [PlayerPos(OPP, (50.0, 0.0), keeper=True)]
        players += [PlayerPos(OPP, (x, 0.0)) for x in (-30.0, -29.0, -21.0, -20.0, 10.0, 12.0, 14.0, 16.0, 18.0)]
        seen = [(-52.5, -34.0), (-27.0, -34.0), (-27.0, 33.0), (-22.0, 33.0), (-22.0, -34.0),
                (52.5, -34.0), (52.5, 34.0), (-52.5, 34.0)]
        b.frames[e.id] = Frame("freeze", 1, 1.0, e.location, seen, players)
        src = ("PATTERN q ON match M:\n  e : event(team = US)\n  WHERE lowest_line(1, 5m, 2, "
               "x OF players(OPP, e.t) WHERE NOT keeper) <= -25m\n  RETURN instant(e.t);")
        res = self.run_one(b.match(), src)
        self.assertEqual([r.truth for r in res], [UNKNOWN])

    def test_press_trap_window(self):
        self.assertEqual(self.run_one(press_trap_match(regain_t=18.1)), [])
        self.assertEqual(len(self.run_one(press_trap_match(regain_t=18.0))), 1)   # 8 s is inside

    def test_press_trap_too_few_ahead(self):
        self.assertEqual(self.run_one(press_trap_match(ahead=(35, 36))), [])

    def test_press_trap_unknown_when_unseen(self):
        # only a small box around the ball is seen; 2 listed ahead, others could be ahead
        box = [(25.0, -25.0), (33.0, -25.0), (33.0, -15.0), (25.0, -15.0)]
        res = self.run_one(press_trap_match(ahead=(31, 32), seen=box))
        self.assertEqual(len(res), 1)
        self.assertIs(res[0].truth, UNKNOWN)

    def test_press_trap_false_when_area_seen(self):
        # the whole area ahead of the ball is seen, so unseen players cannot be there (1.5)
        ahead_area = [(30.0, -34.0), (52.5, -34.0), (52.5, 34.0), (30.0, 34.0)]
        self.assertEqual(self.run_one(press_trap_match(ahead=(31, 32), seen=ahead_area)), [])

    def test_min_repeat(self):
        self.assertEqual(self.run_one(press_trap_match(n_build=1)), [])

    def test_absent_window(self):
        b = Build()
        b.add("pressure", US, 10, (0.0, 0.0), player=5)
        b.add("pressure", US, 12, (0.0, 0.0), player=6)    # 2 s later: inside, ends included
        b.add("pressure", US, 20, (0.0, 0.0), player=7)
        src = """PATTERN lone ON match M:
          p : pressure(team = US)
          WHERE NOT EXISTS q : pressure(team = US, player != p.player) BETWEEN p.t - 2s AND p.t + 2s
          RETURN p;"""
        res = self.run_one(b.match(), src)
        self.assertEqual([r.bindings["p"].player for r in res], [7])

    def test_list_field_rejected(self):
        p = parse("PATTERN t ON match M:\n b : pass(team = US)+;\n r : shot(team = US)\n"
                  " WHERE b.location IN OppHalf RETURN r;")
        self.assertTrue(any("is a list" in e for e in check(p)))

    def test_units_rejected(self):
        p = parse("PATTERN t ON match M:\n b : pass(team = US);\n r : shot(team = US)\n"
                  " WHERE r.t - b.t <= 8 RETURN r;")
        self.assertTrue(any("needs its unit" in e for e in check(p)))

    def test_last_list_runs_to_end_of_possession(self):
        """D-069: P03's moves and P11's passes are all of them, not the first."""
        b = Build()
        b.add("pass", OPP, 1, (0.0, 0.0), (5.0, 0.0))
        b.add("recovery", US, 2, (-20.0, 0.0))
        for t, x in ((3, -20.0), (5, -5.0), (7, 10.0)):
            b.add("carry", US, t, (x, 0.0), (x + 15.75, 0.0))
        p = parse_file(ROOT / "queries" / "P03.pql")
        res = run_pattern(b.match(), p, p.patterns[0])
        self.assertEqual([len(r.bindings["m"]) for r in res], [3])

        b = Build()
        for t in range(1, 7):                 # six passes: more than P11 allows
            b.add("pass", OPP, t, (30.0, 0.0), (28.0, 0.0))
        p = parse_file(ROOT / "queries" / "P11.pql")
        self.assertEqual(run_pattern(b.match(), p, p.patterns[0]), [])

    def test_true_match_beats_earlier_unknown_one(self):
        b = Build()
        b.add("pass", US, 1, (0.0, 0.0))
        b.add("shot", US, 2, (30.0, 0.0))                          # no frame: unknown
        s = b.add("shot", US, 3, (30.0, 0.0))
        b.frame(s, [1.0] * 11)
        res = self.run_one(b.match(), """PATTERN q ON match M:
          a : pass(team = US);
          s : shot(team = US)
          WHERE count(players(US, s.t) WHERE x >= 0m) >= 1
          RETURN a, s;""")
        self.assertEqual([(r.truth, r.bindings["s"].t) for r in res], [(True, 3.0)])

    def test_unknown_list_member(self):
        b = Build()
        b.add("pass", US, 1, (0.0, 0.0))
        p1 = b.add("pressure", US, 2, (0.0, 0.0))
        b.frame(p1, [1.0] * 11)
        b.add("pressure", US, 3, (0.0, 0.0))                       # no frame: possible member
        b.add("shot", US, 4, (30.0, 0.0))
        m = b.match()

        def truths(where):
            return [r.truth for r in self.run_one(m, """PATTERN q ON match M:
              a : pass(team = US);
              p : pressure(team = US, count(players(US, t) WHERE x >= 0m) >= 1)+;
              s : shot(team = US)
              """ + where + " RETURN a, p, s;")]
        self.assertEqual(truths(""), [True])
        self.assertEqual(truths("WHERE count(p) >= 1"), [True])
        self.assertEqual(truths("WHERE count(p) >= 2"), [UNKNOWN])
        self.assertEqual(truths("WHERE count(p WHERE t >= a.t) >= 2"), [UNKNOWN])
        self.assertEqual(truths("WHERE p.last.t > a.t"), [UNKNOWN])
        self.assertEqual(truths("WHERE ALL x IN p WHERE x.team = US"), [True])
        self.assertEqual(truths("WHERE EXISTS x IN p WHERE x.t > a.t + 1s"), [UNKNOWN])

    def test_loose_syntax_rejected(self):
        for body in ("a : pass(){1.5,}; RETURN a;", "a : pass() AFTER 1s AFTER 2s; RETURN a;",
                     "a : pass(team = US,); RETURN a;", "a : pass() WHERE count(a,) > 0 RETURN a;"):
            with self.assertRaises(SyntaxErr, msg=body):
                parse("PATTERN t ON match M:\n " + body)
        for body, word in (("a : pass(keeper); RETURN a;", "only a state step"),
                           ("a : pass()+; RETURN a;", "nothing ends")):
            errs = check(parse("PATTERN t ON match M:\n " + body))
            self.assertTrue(any(word in x for x in errs), (body, errs))

    def test_p10_runs(self):
        p = parse_file(ROOT / "queries" / "P10.pql")

        def lengths(passes, shot):
            b = Build()
            for t in range(1, passes + 1):
                b.add("pass", US, t, (0.0, 0.0), (1.0, 0.0))
            if shot:
                b.add("shot", US, passes + 1, (40.0, 0.0))
            return [len(r.bindings["p"]) for r in run_pattern(b.match(), p, p.patterns[0])]
        self.assertEqual(lengths(10, True), [10])
        self.assertEqual(lengths(9, True), [])
        self.assertEqual(lengths(14, True), [14])
        self.assertEqual(lengths(12, False), [])

    def test_authored_zone(self):
        """D-068: closed edges, @OPP mirrors, and unseen players can be in it."""
        b = Build()
        e = b.add("pass", US, 1, (0.0, 20.0), (5.0, -20.0))
        b.frames[e.id] = Frame("freeze", e.period, e.t, e.location, [], [])
        m = b.match()

        def truths(cond):
            src = ("ZONE Side AS y >= 20m;\n"
                   "PATTERN q ON match M:\n  e : event(team = US)\n  WHERE " + cond +
                   "\n  RETURN instant(e.t);")
            return [r.truth for r in self.run_one(m, src)]
        self.assertEqual(truths("e.location IN Side"), [True])            # on the edge
        self.assertEqual(truths("e.location IN Side@OPP"), [])
        self.assertEqual(truths("e.end_location IN Side@OPP"), [True])
        self.assertEqual(truths("count(players(US, e.t) WHERE loc IN Side) >= 1"), [UNKNOWN])

    def test_bad_zone_rejected(self):
        for src in ("ZONE Z AS y > 20m;", "ZONE Z AS y >= 20;", "ZONE Z AS t >= 1m;",
                    "ZONE OppHalf AS x >= 0m;"):
            self.assertTrue(check(parse(src)), src)
        p = parse("PATTERN t ON match M:\n e : event(location IN Nowhere@US);\n RETURN e;")
        self.assertTrue(any("unknown zone" in x for x in check(p)))

    def test_every_query_passes_the_checker(self):
        for f in sorted((ROOT / "queries").glob("P*.pql")):
            self.assertEqual(check(parse_file(f)), [], f.name)

    def test_order_override_rejected_on_state_step(self):
        p = parse("DEFINE fast(p) AS STATE speed(p) >= 3 m/s FOR >= 1s;\n"
                  "PATTERN t ON match M:\n p : player(team = US);\n m : fast(p) AFTER 1s;\n RETURN m;")
        self.assertTrue(any("event steps only" in e for e in check(p)))

    def test_no_bounded_repeat(self):
        with self.assertRaises(SyntaxErr):
            parse("PATTERN t ON match M:\n b : pass(team = US){2,4};\n RETURN b;")


@unittest.skipUnless((D / "events_3795506.json").exists(), "StatsBomb sample not downloaded")
class OnSample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pitchql.load_statsbomb import load_match
        cls.m = load_match(D, 3795506, us="home")

    def test_regain_lib_matches_builtin(self):
        from pitchql.evaluate import Evaluator
        ctx = Context(self.m, LIB)
        E = Evaluator(ctx)
        d = next(x for x in LIB.defines if x.name == "regain")
        for e in self.m.events:
            self.assertEqual(E.call_def(d, [e], {}), is_regain(e), e.seq)

    def test_possessions(self):
        ctx = Context(self.m, Program())
        self.assertGreater(len(ctx.poss), 150)
        for a, b in zip(ctx.poss, ctx.poss[1:]):
            if a.period == b.period:
                self.assertNotEqual(a.team, b.team)

    def test_p20_finds_every_labelled_assist(self):
        p = parse_file(ROOT / "queries" / "P20.pql")
        got = {r.bindings["p"].seq for r in run_pattern(self.m, p, p.patterns[0])}
        label = {e.seq for e in self.m.events if e.team == US and e.extra.get("pass.shot_assist")}
        self.assertLessEqual(label, got)
        self.assertEqual(got - label, {1271, 2075, 2638})   # diagnosed in docs/interpreter.md


if __name__ == "__main__":
    unittest.main()
