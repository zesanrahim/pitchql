"""Tracking in the interpreter: STATE intervals (4.5), speed, carrier, has_ball, player and
possession steps, on a made-up 25 Hz match. Run: python3 -m unittest discover tests"""
import unittest
from array import array

from pitchql.evaluate import Context, Evaluator, Ivl, run_pattern
from pitchql.model import OPP, UNKNOWN, US, Event, Match, Period, Team, TrackPeriod, Tracking
from pitchql.syntax import parse
from pitchql.types import check

HZ = 25.0
N = 150                    # 6 s
NAN = float("nan")


def runner_xs(stop=(50, 60), missing=()):
    """US player u1 runs +x at 6 m/s, stands still for frames stop[0]..stop[1]-1, then runs again."""
    xs, x = [], -20.0
    for i in range(N):
        if i and not stop[0] <= i < stop[1]:
            x += 6.0 / HZ
        xs.append(NAN if i in missing else x)
    return xs


def match(xs, ball_on_runner=True):
    a = lambda v: array("d", v)
    ys = [0.0 if v == v else NAN for v in xs]
    players = {
        "u1": ("home", False, a(xs), a(ys)),
        "u0": ("home", True, a([-50.0] * N), a([0.0] * N)),
        "o1": ("away", False, a([30.0] * N), a([5.0] * N)),
        "o2": ("away", False, a([10.0] * N), a([-5.0] * N)),
        "o0": ("away", True, a([50.0] * N), a([0.0] * N)),
    }
    bx = a([v if v == v else 0.0 for v in xs]) if ball_on_runner else a([0.0] * N)
    tp = TrackPeriod(1, 0.0, HZ, bx, a([0.5] * N), players)
    tr = Tracking({1: tp}, "home", {1: True})
    ev = [Event("e0", "pass", US, "u1", 1, 0.0, 0, (-20.0, 0.0), (-10.0, 0.0), "succeeded", "u1", "open_play"),
          Event("e1", "recovery", OPP, "o1", 1, 5.0, 1, (30.0, 5.0), None, "succeeded", None, "open_play")]
    starters = {US: [("u1", False), ("u0", True)], OPP: [("o1", False), ("o2", False), ("o0", True)]}
    home, away = Team(1, "H", "home"), Team(2, "A", "away")
    return Match("t", "test", home, away, home, [Period(1, 0.0, N / HZ)], ev, {}, starters, [], tracking=tr)


def program(src):
    p = parse(src)
    errs = check(p)
    assert not errs, errs
    return p


FAST = "DEFINE fast(p) AS STATE speed(p) >= 5 m/s FOR >= 1s{bridge};\n"
PAT = "PATTERN q ON match M:\n  p : player(team = US);\n  m : fast(p)\n  RETURN m;"


def intervals(m, src):
    p = program(src)
    return [(r.bindings["m"], r.truth) for r in run_pattern(m, p, p.patterns[0])]


class States(unittest.TestCase):
    def test_two_runs_without_bridge(self):
        got = intervals(match(runner_xs()), FAST.format(bridge="") + PAT)
        self.assertEqual(len(got), 2)
        self.assertTrue(all(t is True for _, t in got))
        (a, _), (b, _) = got
        self.assertLess(a.end, b.start)
        self.assertAlmostEqual(a.start, 0.0)
        self.assertAlmostEqual(b.end, N / HZ)                 # [start, end): end = last frame + 0.04 s

    def test_bridge_joins_a_short_false_gap(self):
        got = intervals(match(runner_xs()), FAST.format(bridge=" BRIDGE 1s") + PAT)
        self.assertEqual(len(got), 1)
        self.assertAlmostEqual(got[0][0].start, 0.0)
        self.assertAlmostEqual(got[0][0].end, N / HZ)

    def test_bridge_too_short_keeps_two(self):
        got = intervals(match(runner_xs()), FAST.format(bridge=" BRIDGE 0.2s") + PAT)
        self.assertEqual(len(got), 2)

    def test_missing_positions_give_a_possible_interval(self):
        # no stop; positions missing in frames 20-29, so speed is unknown there (and 5 frames after)
        xs = runner_xs(stop=(0, 0), missing=range(20, 30))
        got = intervals(match(xs), FAST.format(bridge="") + PAT)
        truths = sorted(str(t) for _, t in got)
        # definite runs: frames 0-19 (0.8 s, too short) and 35-149 (4.6 s); the possible run is
        # the whole 6 s and contains a definite one, so only the definite one is bound (4.5)
        self.assertEqual(truths, ["True"])
        self.assertAlmostEqual(got[0][0].start, 35 / HZ)

    def test_missing_only_possible_binds_unknown(self):
        # a gap every 20 frames: no definite run reaches 1 s, but the possible run is the whole 6 s
        gaps = set()
        for k in range(15, N, 20):
            gaps |= set(range(k, k + 5))
        got = intervals(match(runner_xs(stop=(0, 0), missing=gaps)), FAST.format(bridge="") + PAT)
        self.assertEqual([t for _, t in got], [UNKNOWN])
        self.assertAlmostEqual(got[0][0].start, 0.0)


class Functions(unittest.TestCase):
    def setUp(self):
        self.m = match(runner_xs())
        self.ctx = Context(self.m, program("PATTERN q ON match M:\n  e : pass(team = US)\n  RETURN e;"))

    def test_speed_from_positions(self):
        v = self.ctx.velocity("u1", 1, 30)
        self.assertAlmostEqual(v.x, 6.0)
        self.assertAlmostEqual(v.y, 0.0)
        self.assertIsNone(self.ctx.velocity("nobody", 1, 30))

    def test_carrier_and_has_ball(self):
        self.assertEqual(self.ctx.carrier(1, 30), "u1")         # US in possession, ball at u1
        self.assertIsNone(self.ctx.carrier(1, 140))             # OPP in possession, nobody near
        self.assertEqual(self.ctx.poss_at(1, 2.0).team, US)
        self.assertEqual(self.ctx.poss_at(1, 5.5).team, OPP)

    def test_player_stands_for_position(self):
        p = program("PATTERN q ON match M:\n  e : pass(team = US)\n"
                    "  WHERE distance(e.player, e.location) <= 1m\n  RETURN e;")
        self.assertEqual(len(run_pattern(self.m, p, p.patterns[0])), 1)

    def test_possession_step(self):
        p = program("PATTERN q ON match M:\n  s : possession(team = OPP)\n  RETURN s;")
        res = run_pattern(self.m, p, p.patterns[0])
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].bindings["s"].team, OPP)

    def test_exists_over_a_state_and_instant_in_interval(self):
        """P18's form: EXISTS i IN state(p) WHERE (e.t IN i)."""
        src = FAST.format(bridge="") + ("PATTERN q ON match M:\n  e : pass(team = US)\n"
                                        "  WHERE EXISTS i IN fast(e.player) WHERE (e.t IN i AND i.start <= e.t)\n  RETURN e;")
        self.assertEqual(len(run_pattern(self.m, program(src), program(src).patterns[0])), 1)
        src2 = src.replace("(e.t IN i AND i.start <= e.t)", "(i.start > e.t AND i.end > e.t)")
        self.assertEqual(len(run_pattern(self.m, program(src2), program(src2).patterns[0])), 1)   # the 2nd run
        src3 = src.replace("(e.t IN i AND i.start <= e.t)", "(i.start > e.t + 5s)")
        self.assertEqual(len(run_pattern(self.m, program(src3), program(src3).patterns[0])), 0)

    def test_state_at_an_instant(self):
        """An event tests a state at its own time (4.5): inside a definite interval or not."""
        d = parse(FAST.format(bridge="")).defines[0]
        s = Evaluator(self.ctx).call_def(d, ["u1"], {})
        self.assertIs(s.holds_at(1, 1.0), True)
        self.assertIs(s.holds_at(1, 2.1), False)


if __name__ == "__main__":
    unittest.main()
