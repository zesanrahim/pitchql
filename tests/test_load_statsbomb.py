"""Run: python3 -m unittest discover tests   (needs data/statsbomb, see docs/data_preview.md section 0)"""
import unittest
from pathlib import Path

from pitchql.load_statsbomb import load_match, unseen
from pitchql.model import OPP, US

D = Path(__file__).resolve().parents[1] / "data" / "statsbomb"
MID = 3795506


@unittest.skipUnless((D / f"events_{MID}.json").exists(), "StatsBomb sample not downloaded")
class LoadStatsBomb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = load_match(D, MID, us="home")
        cls.away = load_match(D, MID, us="away")

    def test_no_shootout(self):  # D-004
        self.assertEqual({e.period for e in self.home.events}, {1, 2, 3, 4})

    def test_total_order_and_clock(self):  # 1.7
        keys = [e.key for e in self.home.events]
        self.assertEqual(keys, sorted(keys))
        for a, b in zip(self.home.events, self.home.events[1:]):
            if a.period == b.period:
                self.assertLessEqual(a.t, b.t)
        self.assertEqual(len(self.home.meta["timestamp_fixes"]), 3)

    def test_roles_flip_with_binding(self):  # D-003
        for a, b in zip(self.home.events[:500], self.away.events[:500]):
            self.assertNotEqual(a.team, b.team)
            if a.location:
                self.assertAlmostEqual(a.location[0], -b.location[0])
                self.assertAlmostEqual(a.location[1], -b.location[1])

    def test_keepers_at_own_goal(self):  # 1.6: +x is toward the goal US attacks
        m = self.home
        for role, sign in ((US, -1), (OPP, 1)):
            xs = [e.location[0] for e in m.events if e.type == "pass" and e.team == role and e.location
                  and m.players(role, e.key).get(e.player)]
            self.assertGreater(sign * sum(xs) / len(xs), 30)

    def test_coordinates_on_pitch(self):
        for e in self.home.events:
            if e.location:
                self.assertLessEqual(abs(e.location[0]), 52.5 + 1e-6)
                self.assertLessEqual(abs(e.location[1]), 34 + 1e-6)

    def test_frames(self):  # 1.5, D-026
        m = self.home
        used = [(e, m.frames360[e.id]) for e in m.events if e.id in m.frames360 and not m.frames360[e.id].note]
        self.assertGreater(len(used), 3900)
        for e, f in used:
            actors = [p for p in f.players if p.actor]
            self.assertEqual(len(actors), 1)
            self.assertEqual(actors[0].team, e.team)
            self.assertEqual(f.ball, e.location)
            for r in (US, OPP):
                self.assertGreaterEqual(unseen(m, e, r), 0)

    def test_eleven_a_side(self):  # 1.3: no red cards in this match
        for e in self.home.events[10::400]:
            self.assertEqual(len(self.home.players(US, e.key)), 11)
            self.assertEqual(sum(self.home.players(US, e.key).values()), 1)  # one keeper


if __name__ == "__main__":
    unittest.main()
