import unittest
from dataclasses import replace

from hex_bot import Config, StrategyV9


class V9Tests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config(version=9, commitment=10, window=60, negotiation=15)

    def feed(self, engine, rounds, opponents):
        for _ in range(rounds):
            t = len(engine.history)
            engine.observe(engine.select(), *opponents(t))

    def test_sharing_exit_after_opponent_yields(self):
        engine = StrategyV9(self.cfg, track=True)
        self.feed(engine, 90, lambda t: ("F" if t < 15 else "L", "B"))
        self.assertIn((26, "reinvade", "sharing_center_clear"), engine.events)
        self.assertTrue(all(m == "F" for m, _, _ in engine.history[26:]))

    def test_sharing_retained_against_active_cooperator(self):
        engine = StrategyV9(self.cfg)
        self.feed(engine, 120, lambda t: ("B" if t >= 10 and (t - 10) % 3 == 2 else "F", "B"))
        self.assertTrue(engine.shared)
        self.assertEqual(engine.phase, "share")

    def test_two_blockers_use_separate_commitment(self):
        cfg = replace(self.cfg, commitment=60, two_commitment=25)
        one, two = StrategyV9(cfg), StrategyV9(cfg)
        self.feed(one, 25, lambda t: ("F", "B"))
        self.feed(two, 25, lambda t: ("F", "F"))
        self.assertEqual(one.phase, "claim")
        self.assertEqual(two.phase, "exploit")

    def test_extension_requires_sustained_change(self):
        cfg = replace(self.cfg, commitment=60, extension=24)
        hardcoded, easing, isolated = (StrategyV9(cfg, track=True) for _ in range(3))
        self.feed(hardcoded, 60, lambda t: ("F", "B"))
        self.feed(easing, 60, lambda t: ("B" if 48 <= t < 60 and t % 2 else "F", "B"))
        self.feed(isolated, 60, lambda t: ("B" if t == 58 else "F", "B"))
        self.assertEqual(hardcoded.extensions, 0)
        self.assertEqual(easing.extensions, 1)
        self.assertEqual(isolated.extensions, 0)
        self.feed(easing, 24, lambda t: ("F", "B"))
        self.assertEqual(easing.extensions, 1)
        self.assertNotEqual(easing.phase, "claim")

    def test_reacquisition_bypasses_stale_window(self):
        engine = StrategyV9(self.cfg, track=True)
        self.feed(engine, 253, lambda t: ("F" if t < 250 else "L", "B"))
        self.assertEqual(engine.phase, "reinvade")
        self.assertEqual(engine.select(), "F")

    def test_sharing_exit_can_use_high_forward_ev_with_sparse_collisions(self):
        engine = StrategyV9(replace(self.cfg, release_clear=30), track=True)
        self.feed(engine, 25, lambda t: ("B" if t >= 10 and (t - 10) % 3 == 2 else "F", "B"))
        self.assertTrue(engine.shared)
        self.feed(engine, 30, lambda t: ("F" if t % 12 == 4 else "L", "B"))
        self.assertTrue(any(detail == "sharing_center_clear" for _, _, detail in engine.events))
