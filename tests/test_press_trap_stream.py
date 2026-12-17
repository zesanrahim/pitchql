"""Check of docs/press_trap_streaming.md: the hand-designed streaming matcher for P01.

`StreamP01` is the state machine from section 5 of that document, written for P01 only (it is not a
compiler). It reads one event at a time, never looks ahead, and keeps a handful of registers. The
tests run it on the hand-worked variants and on random small matches, and compare its final answer
with the reference interpreter (`run_pattern`). Geometry that is not part of the streaming design
(zones, pass angle) is written out again here, not imported, so a mistake in one shows up as a
disagreement. Run: python3 -m unittest discover tests
"""
import random
import unittest

from pitchql.evaluate import is_controlling, is_regain, run_pattern
from pitchql.model import OPP, PITCH, UNKNOWN, US, Frame, PlayerPos

try:
    from test_interpreter import PRESS_TRAP, Build, prog
except ImportError:                       # run as `python3 -m unittest tests.test_press_trap_stream`
    from tests.test_interpreter import PRESS_TRAP, Build, prog

X3, Y6, HALF_X, HALF_Y = 17.5, 68.0 / 6, 52.5, 34.0
WINDOW, NEED_AHEAD, N_US = 8.0, 3, 11


def in_left_buildup(e):                   # their defensive third on their left, in our view
    x, y = e.location
    return x >= X3 and y <= -Y6


def is_back_pass(e):                      # within 45 degrees of straight back (toward their goal line, +x)
    dx = e.end_location[0] - e.location[0]
    dy = e.end_location[1] - e.location[1]
    return dx > 0 and abs(dy) <= dx


def ahead_range(frame, ball_x):
    """Players of US past the ball: (lowest, highest). Seen areas here are rectangles."""
    lo = sum(1 for p in frame.players if p.team == US and p.loc is not UNKNOWN and p.loc[0] > ball_x)
    listed = sum(1 for p in frame.players if p.team == US)
    unseen = max(0, N_US - listed)
    xs = [q[0] for q in frame.seen]
    ys = [q[1] for q in frame.seen]
    covers = bool(xs) and min(xs) <= ball_x and max(xs) >= HALF_X and min(ys) <= -HALF_Y and max(ys) >= HALF_Y
    return lo, lo + (0 if covers else unseen)


class StreamP01:
    """Registers (section 5.2). One period at a time; reset when the period changes."""

    def __init__(self, frames):
        self.frames, self.out, self.period = frames, [], None
        self.reset()

    def reset(self):
        self.holder = None            # team holding the ball (1.8)
        self.b_first = None           # first build-up pass of this possession
        self.b_n = 0                  # build-up passes so far, capped at 2
        self.last_p = None            # seq of our latest pressure
        self.pending = []             # back-passes still inside 8 s: (seq, t, b_first)
        self.reported = {}            # first build-up pass -> (truth, regain seq)

    def feed(self, e):
        if e.period != self.period:
            self.period = e.period
            self.reset()
        # 1. the clock moved: forget back-passes that can no longer reach a regain
        self.pending = [q for q in self.pending if e.t <= q[1] + WINDOW]
        self.reported = {k: v for k, v in self.reported.items() if k in {q[2] for q in self.pending} | self.live()}
        # 2. a possession change resets the build-up registers
        if is_controlling(e) and e.team != self.holder:
            self.holder, self.b_first, self.b_n = e.team, None, 0
        # 3. regain: try to close a match
        if e.team == US and is_regain(e):
            self.regain(e)
        # 4. back-pass: judged against the build-up as it was before this event
        if e.team == OPP and e.type == "pass" and is_back_pass(e):
            if self.b_n >= 2 and self.last_p is not None and self.last_p > self.b_first:
                self.pending.append((e.seq, e.t, self.b_first))
        # 5. build-up pass
        if e.team == OPP and e.type == "pass" and in_left_buildup(e):
            if self.b_first is None:
                self.b_first = e.seq
            self.b_n = min(2, self.b_n + 1)
        # 6. pressure
        if e.team == US and e.type == "pressure":
            self.last_p = e.seq

    def live(self):
        return {self.b_first} if self.b_first is not None else set()

    def regain(self, r):
        if not self.pending or r.location[0] < 0:                      # r IN OppHalf@US
            return
        lo, hi = ahead_range(self.frames[r.id], r.location[0])
        if hi < NEED_AHEAD:
            return
        truth = True if lo >= NEED_AHEAD else UNKNOWN
        # per ending event: earliest start, then lowest back-pass
        b0 = min(q[2] for q in self.pending)
        bp = min(q[0] for q in self.pending if q[2] == b0)
        # per start event: a true match before an unknown one, then the earlier ending
        old = self.reported.get(b0)
        if old is None or (old[0] is UNKNOWN and truth is True):
            self.reported[b0] = (truth, r.seq)
            self.out.append((truth, b0, bp, r.seq, max(0.0, self.t_of[b0] - 2), r.t + 5))


class HoldBack:
    """The tie hold-back of section 5.1: events with the same (period, t) wait until a later one arrives
    (the clock has passed), then are released in seq order."""

    def __init__(self, sink):
        self.sink, self.group = sink, []

    def feed(self, e):
        if self.group and (e.period, e.t) != (self.group[0].period, self.group[0].t):
            self.flush()
        self.group.append(e)

    def flush(self):
        for e in sorted(self.group, key=lambda x: x.seq):
            self.sink(e)
        self.group = []


def run_stream(m, delivered=None, hold_back=False):
    """`delivered` is the order events arrive in (default: seq order). With `hold_back` they pass through
    the tie hold-back first."""
    s = StreamP01(m.frames360)
    s.t_of = {e.seq: e.t for e in m.events}
    hb = HoldBack(s.feed) if hold_back else None
    for e in (m.events if delivered is None else delivered):
        (hb.feed if hb else s.feed)(e)
    if hb:
        hb.flush()                                # end of the period: the clock passes everything
    final = {}                                    # one match per start event: later messages replace earlier
    for truth, b0, bp, r, c0, c1 in s.out:
        final[b0] = (truth, b0, r, c0, c1)
    return s.out, sorted(final.values(), key=lambda v: v[1])


def shuffle_ties(m, rng):
    """Delivery with each group of events at the same t in random order. Groups stay in time order: the
    lateness is bounded by the tie, which is the case the hold-back is for."""
    out, group = [], []
    for e in m.events:
        if group and e.t != group[0].t:
            rng.shuffle(group)
            out += group
            group = []
        group.append(e)
    rng.shuffle(group)
    return out + group


def run_ref(m):
    p = prog(PRESS_TRAP)
    out = []
    for res in run_pattern(m, p, p.patterns[0]):
        out.append((res.truth, res.bindings["b"][0].seq, res.bindings["r"].seq, res.clip[1], res.clip[2]))
    return sorted(out, key=lambda v: v[1])


BOX = [(25.0, -25.0), (33.0, -25.0), (33.0, -15.0), (25.0, -15.0)]


def trap(regains=((15, (35, 36, 37, 38), PITCH),), n_build=3, pressure=True):
    """The walkthrough match; `regains` is a list of (t, our players ahead, visible area)."""
    b = Build()
    for k in range(n_build):
        b.add("pass", OPP, 1 + k, (30.0, -20.0), (28.0, -22.0))
    if pressure:
        b.add("pressure", US, 5, (28.0, -21.0))
    b.add("pass", OPP, 10, (25.0, -25.0), (40.0, -25.0))
    for t, ahead, seen in regains:
        r = b.add("recovery", US, t, (30.0, -20.0))
        b.frame(r, list(ahead) + [10.0] * (10 - len(ahead)), seen)
    return b.match()


class Walkthrough(unittest.TestCase):
    def agree(self, m):
        _, got = run_stream(m)
        self.assertEqual(got, run_ref(m))
        return got

    def test_true(self):
        got = self.agree(trap())
        self.assertEqual(got, [(True, 0, 5, 0.0, 20.0)])

    def test_late_and_boundary(self):
        self.assertEqual(self.agree(trap(regains=((18.1, (35, 36, 37, 38), PITCH),))), [])
        self.assertEqual(len(self.agree(trap(regains=((18.0, (35, 36, 37, 38), PITCH),)))), 1)

    def test_too_few_false_one_pass_no_press(self):
        self.assertEqual(self.agree(trap(regains=((15, (35, 36), PITCH),))), [])
        self.assertEqual(self.agree(trap(n_build=1)), [])
        self.assertEqual(self.agree(trap(pressure=False)), [])

    def test_unknown_and_false_by_view(self):
        got = self.agree(trap(regains=((15, (31, 32), BOX),)))
        self.assertIs(got[0][0], UNKNOWN)
        area = [(30.0, -34.0), (52.5, -34.0), (52.5, 34.0), (30.0, 34.0)]
        self.assertEqual(self.agree(trap(regains=((15, (31, 32), area),))), [])

    def test_second_regain_is_not_a_second_match(self):
        got = self.agree(trap(regains=((15, (35, 36, 37, 38), PITCH), (16, (35, 36, 37, 38), PITCH))))
        self.assertEqual(got, [(True, 0, 5, 0.0, 20.0)])

    def test_unknown_then_upgraded(self):
        m = trap(regains=((15, (31, 32), BOX), (16, (35, 36, 37, 38), PITCH)))
        out, got = run_stream(m)
        self.assertEqual([o[0] for o in out], [UNKNOWN, True])      # reported twice, replaced once
        self.assertEqual(got, run_ref(m))
        self.assertEqual(got, [(True, 0, 6, 0.0, 21.0)])

    def test_unknown_not_upgraded_after_window(self):
        m = trap(regains=((15, (31, 32), BOX), (19, (35, 36, 37, 38), PITCH)))   # 19 - 10 = 9 s: too late
        out, got = run_stream(m)
        self.assertEqual([o[0] for o in out], [UNKNOWN])
        self.assertEqual(got, run_ref(m))

    def test_regain_after_possession_closed_still_matches(self):
        """The regain closes their possession, but a second regain still reads the old back-pass."""
        m = trap(regains=((15, (31, 32), BOX), (17, (35, 36, 37, 38), PITCH)))
        self.assertEqual(self.agree(m), [(True, 0, 6, 0.0, 22.0)])


def real(events, ahead_xs, ball):
    """A real match as the offline doc lists it: only the events that are part of the match.
    The freeze frame is a stand-in: the listed players past the ball, the rest of our team behind it."""
    b = Build()
    for typ, team, t, loc, end in events:
        e = b.add(typ, team, t, loc, end)
    pad = [-20.0] * (10 - len(ahead_xs))
    b.frame(e, list(ahead_xs) + pad, PITCH)
    return b.match()


class RealMatches(unittest.TestCase):
    """The two real traces in docs/press_trap_streaming.md, section 7 (times in seconds from the half's start)."""

    def check(self, m, clip):
        out, got = run_stream(m)
        self.assertEqual(len(out), 1)                         # reported once, never replaced
        ref = run_ref(m)
        self.assertEqual([g[:3] for g in got], [r[:3] for r in ref])
        self.assertEqual(len(got), 1)
        self.assertIs(got[0][0], True)
        self.assertAlmostEqual(got[0][3], clip[0])
        self.assertAlmostEqual(got[0][4], clip[1])
        self.assertAlmostEqual(ref[0][3], clip[0])
        self.assertAlmostEqual(ref[0][4], clip[1])
        return got

    def test_north_macedonia_v_netherlands(self):             # match 3788770, 10:43.0 to 10:55.3
        m = real([("pass", OPP, 643.0, (43.0, -15.4), (37.0, -31.0)),
                  ("pressure", US, 644.6, (32.2, -31.2), None),
                  ("pass", OPP, 645.1, (37.0, -32.6), (5.8, -31.0)),
                  ("pressure", US, 646.5, (5.0, -31.4), None),
                  ("pass", OPP, 648.5, (10.8, -33.1), (19.2, -25.9)),
                  ("recovery", US, 655.3, (1.4, 19.0), None)],
                 [6.7, 6.8, 10.8, 15.7, 20.3, 25.6], 1.4)
        self.assertEqual(self.check(m, (641.0, 660.3))[0][1:3], (0, 5))

    def test_russia_v_denmark(self):                          # match 3788769, 1:31.4 to 1:50.2
        m = real([("pass", OPP, 91.4, (47.6, -25.5), (44.4, -25.8)),
                  ("pass", OPP, 103.7, (39.7, -33.9), (36.6, -23.7)),
                  ("pass", OPP, 104.5, (36.6, -24.5), (35.7, -30.3)),
                  ("pass", OPP, 105.4, (35.7, -30.3), (10.1, -15.1)),
                  ("pressure", US, 107.4, (7.0, -12.5), None),
                  ("pass", OPP, 107.9, (6.9, -13.4), (11.1, -9.3)),
                  ("recovery", US, 110.2, (11.2, -5.7), None)],
                 [16.5, 20.0, 27.9], 11.2)
        self.assertEqual(self.check(m, (89.4, 115.2))[0][1:3], (0, 6))


KINDS = [("pass", OPP, (30.0, -20.0), (28.0, -22.0)),      # build-up pass (twice: most likely)
         ("pass", OPP, (30.0, -20.0), (28.0, -22.0)),
         ("pass", OPP, (25.0, -25.0), (40.0, -25.0)),      # back-pass in the build-up zone
         ("pressure", US, (20.0, -20.0), None),
         ("recovery", US, (30.0, -20.0), None),
         ("pass", OPP, (5.0, 10.0), (20.0, 10.0)),         # back-pass elsewhere
         ("pass", OPP, (0.0, 0.0), (-5.0, 0.0)),           # forward pass elsewhere
         ("pressure", US, (20.0, -20.0), None),
         ("recovery", US, (30.0, -20.0), None),
         ("recovery", US, (-10.0, 0.0), None),             # our half: not a match
         ("pass", US, (0.0, 0.0), (10.0, 0.0))]            # ends their possession


def random_match(rng, times, n_lo, n_hi):
    b = Build()
    for t in sorted(rng.choice(times) for _ in range(rng.randint(n_lo, n_hi))):
        typ, team, loc, end = rng.choice(KINDS)
        e = b.add(typ, team, t, loc, end)
        if typ == "recovery":
            ahead = [rng.choice([5.0, 35.0, 36.0, 37.0]) for _ in range(rng.randint(1, 6))]
            seen = PITCH if rng.random() < 0.6 else BOX
            b.frame(e, ahead + [10.0] * (10 - len(ahead)), seen)
    return b.match()


class Random(unittest.TestCase):
    def test_random_matches_agree(self):
        rng = random.Random(5118)
        true_n = unknown_n = 0
        for _ in range(1500):
            m = random_match(rng, [k / 2 for k in range(0, 40)], 5, 16)
            ref, got = run_ref(m), run_stream(m)[1]
            self.assertEqual(got, ref, [(e.type, e.team, e.t) for e in m.events])
            true_n += sum(1 for v in ref if v[0] is True)
            unknown_n += sum(1 for v in ref if v[0] is UNKNOWN)
        self.assertGreater(true_n, 10)       # the random matches are not all empty
        self.assertGreater(unknown_n, 3)


class TieHoldBack(unittest.TestCase):
    """Section 5.1 and 5.5: tied events can arrive in any order inside their tie."""

    def tied_pressure(self):
        """A pressure and the back-pass share t = 10. In the order the pressure comes first (seq 3, back-pass 4)."""
        b = Build()
        for k in range(3):
            b.add("pass", OPP, 1 + k, (30.0, -20.0), (28.0, -22.0))
        p = b.add("pressure", US, 10, (28.0, -21.0))
        bp = b.add("pass", OPP, 10, (25.0, -25.0), (40.0, -25.0))
        r = b.add("recovery", US, 15, (30.0, -20.0))
        b.frame(r, [35.0, 36.0, 37.0, 38.0] + [10.0] * 6, PITCH)
        return b.match(), p, bp

    def test_late_tied_pressure_is_lost_without_the_hold_back(self):
        m, p, bp = self.tied_pressure()
        ref = run_ref(m)
        self.assertEqual(len(ref), 1)                                      # in the order: pressure, then back-pass
        late = [e for e in m.events if e is not p]
        late.insert(late.index(bp) + 1, p)                                 # the pressure arrives after the back-pass
        self.assertEqual(run_stream(m, delivered=late)[1], [])             # no buffer: the match is lost
        self.assertEqual(run_stream(m, delivered=late, hold_back=True)[1], ref)

    def test_in_order_delivery_is_unchanged_by_the_hold_back(self):
        m, _, _ = self.tied_pressure()
        self.assertEqual(run_stream(m, hold_back=True)[1], run_ref(m))

    def test_random_ties(self):
        """Many ties, each tie group delivered in random order. With the hold-back the answer is always the
        interpreter's; without it some answers differ."""
        rng = random.Random(1)
        without_differs = with_differs = nonempty = 0
        for _ in range(1500):
            m = random_match(rng, [float(k) for k in range(0, 14)], 6, 14)
            ref = run_ref(m)
            order = shuffle_ties(m, rng)
            with_differs += run_stream(m, delivered=order, hold_back=True)[1] != ref
            without_differs += run_stream(m, delivered=order)[1] != ref
            nonempty += bool(ref)
        self.assertEqual(with_differs, 0)
        self.assertGreater(without_differs, 0)       # the test can fail: the buffer is doing something
        self.assertGreater(nonempty, 10)


if __name__ == "__main__":
    unittest.main()
