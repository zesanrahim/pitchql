"""Tracking loaders (Metrica, IDSSE) and the shared 25 Hz store. Run: python3 -m unittest discover tests"""
import math
import unittest
from array import array
from pathlib import Path

from pitchql.model import OPP, UNKNOWN, US, TrackPeriod, Tracking

ROOT = Path(__file__).resolve().parents[1]
MET = ROOT / "data" / "metrica"
IDS = ROOT / "data" / "idsse"
NAN = float("nan")


class Store(unittest.TestCase):
    def setUp(self):
        a = lambda *v: array("d", v)
        players = {
            "h1": ("home", True, a(-50, -50, -50, -50), a(0, 0, 0, 0)),
            "h2": ("home", False, a(NAN, 10, NAN, 12), a(NAN, 5, NAN, 5)),     # comes on at frame 1
            "a1": ("away", False, a(20, 21, NAN, NAN), a(-3, -3, NAN, NAN)),   # goes off after frame 1
        }
        tp = TrackPeriod(1, 0.04, 25.0, a(0, 1, NAN, 3), a(0, 0, NAN, 0), players)
        self.tr = Tracking({1: tp}, "home", {1: True})

    def test_index_is_last_frame_at_or_before(self):
        tp = self.tr.periods[1]
        self.assertIsNone(tp.index_at(0.0))
        self.assertEqual(tp.index_at(0.04), 0)
        self.assertEqual(tp.index_at(0.079), 0)
        self.assertEqual(tp.index_at(0.08), 1)
        self.assertEqual(tp.index_at(99.0), 3)

    def test_on_pitch_span_and_unknown(self):
        ids = lambda f: sorted(p.player for p in f.players)
        self.assertEqual(ids(self.tr.frame(1, 0)), ["a1", "h1"])
        self.assertEqual(ids(self.tr.frame(1, 1)), ["a1", "h1", "h2"])
        f2 = self.tr.frame(1, 2)
        self.assertEqual(ids(f2), ["h1", "h2"])                 # a1 off: not listed
        self.assertIs(next(p for p in f2.players if p.player == "h2").loc, UNKNOWN)   # NaN inside span
        self.assertIs(f2.ball, UNKNOWN)
        self.assertEqual(f2.seen[0], (-52.5, -34.0))            # whole pitch seen

    def test_rebind_mirrors_and_swaps_roles(self):
        f = self.tr.rebind("away").frame(1, 1)
        h1 = next(p for p in f.players if p.player == "h1")
        self.assertEqual((h1.team, h1.loc, h1.keeper), (OPP, (50.0, 0.0), True))
        self.assertEqual(f.ball, (-1.0, 0.0))


@unittest.skipUnless((MET / "Sample_Game_1_RawEventsData.csv").exists(), "Metrica sample not downloaded")
class Metrica(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pitchql.load_metrica import load_match
        cls.m = load_match(MET, 1, us="home")
        cls.a = load_match(MET, 1, us="away")

    def test_shape(self):
        self.assertEqual({k: len(v) for k, v in self.m.starters.items()}, {US: 11, OPP: 11})
        self.assertEqual(self.m.meta["keepers"], {"home": "Player11", "away": "Player25"})
        self.assertEqual(len(self.m.tracking.frame_at(1, 600.0).players), 22)
        self.assertEqual(len(self.m.lineup_changes), 12)          # 3 subs a side, on + off

    def test_direction(self):
        for m in (self.m, self.a):
            for e in m.events:
                if e.type == "shot" and e.location is not UNKNOWN:
                    self.assertGreater(e.location[0] * (1 if e.team == US else -1), 0, e.id)

    def test_every_set_piece_attached(self):
        self.assertEqual(sum(e.restart != "open_play" for e in self.m.events), 77 + 22)   # 77 set pieces + 22 goal-kick passes

    def test_order(self):
        keys = [e.key for e in self.m.events]
        self.assertEqual(keys, sorted(keys))


@unittest.skipUnless((IDS / "events_J03WMX.xml").exists() and
                     ((IDS / "positions_J03WMX.xml").exists() or (IDS / "cache_J03WMX.pkl").exists()),
                     "IDSSE sample not downloaded")
class Idsse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pitchql.load_idsse import load_match
        cls.m = load_match(IDS, "J03WMX", us="home")

    def test_result_from_shots(self):
        goals = {US: 0, OPP: 0}
        for e in self.m.events:
            if e.type == "shot" and e.outcome == "succeeded":
                goals[e.team] += 1
        self.assertEqual(f"{goals[US]}:{goals[OPP]}", self.m.meta["result"])    # Köln 1:2 Bayern

    def test_direction(self):
        for e in self.m.events:
            if e.type == "shot":
                self.assertGreater(e.location[0] * (1 if e.team == US else -1), 0, e.id)

    def test_shape(self):
        self.assertEqual({k: len(v) for k, v in self.m.starters.items()}, {US: 11, OPP: 11})
        self.assertEqual(len(self.m.lineup_changes), 10)
        self.assertFalse(any(e.extra.get("idsse.tag") == "Delete" for e in self.m.events))
        f = self.m.tracking.frame_at(1, 600.0)
        self.assertEqual(len(f.players), 22)
        self.assertEqual(sum(p.keeper for p in f.players), 2)

    def test_events_line_up_with_tracking(self):
        d = []
        for e in self.m.events:
            if e.type == "pass" and e.player and e.location is not UNKNOWN:
                f = self.m.tracking.frame_at(e.period, e.t)
                for p in f.players if f else []:
                    if p.player == e.player and p.loc is not UNKNOWN:
                        d.append(math.dist(p.loc, e.location))
        d.sort()
        self.assertLess(d[len(d) // 2], 4.0)        # median passer-to-event distance (2.65 m measured)


if __name__ == "__main__":
    unittest.main()
