"""Validation of the rules, prediction chronology, and live/backtester parity."""

import itertools
import random
import unittest
from dataclasses import replace
from unittest.mock import patch

import hex_bot
from backtester import SCORES, play, score_round, tournament
from hex_bot import (Config, MOVES, Strategy, collision, context_at, fit_models, forecast,
                     payoffs, periods, predicted_values)
from opponents import BY_NAME, fixed, variant


class RulesTests(unittest.TestCase):
    def test_all_64_move_profiles_using_destinations(self):
        for moves in itertools.product(MOVES, repeat=3):
            destinations = []
            awards = {"F": 4, "B": 2, "L": 3, "R": 3}
            for seat, action in enumerate(moves):
                destination = {"F": ("center",), "B": ("outside", seat),
                               "L": ("edge", seat), "R": ("edge", (seat - 1) % 3)}
                destinations.append(destination[action])
            expected = [awards[m] if destinations.count(d) == 1 else 0
                        for m, d in zip(moves, destinations)]
            self.assertEqual(expected, score_round(moves))
            self.assertEqual(expected, SCORES[moves])
            for seat, action in enumerate(moves):
                left, right = moves[(seat + 1) % 3], moves[(seat + 2) % 3]
                self.assertEqual(expected[seat], payoffs(left, right)[MOVES.index(action)])
                self.assertEqual(expected[seat] == 0, collision(action, left, right))

    def test_expected_values_and_joint_forward_probability(self):
        outcome = predicted_values((0.25, 0.5, 1))
        self.assertEqual(outcome, {"F": 1.0, "B": 2, "L": 1.5, "R": 3})
        strategy = Strategy(Config())
        for t in range(10):
            strategy.observe("B", "F" if t % 2 else "L", "B" if t % 2 else "F")
        self.assertEqual(strategy.frequencies()[0], 0)
        self.assertEqual((strategy.left_f, strategy.right_f), (5, 5))

    def test_simultaneous_completed_histories_only(self):
        seen = []

        class Spy:
            def __init__(self, bot, seed):
                self.action = bot.args[0]
                self.engine = None

            def decide(self, mine, left, right):
                seen.append(tuple(map(tuple, (mine, left, right))))
                return self.action

            def observe(self, mine, left, right):
                pass

        with patch("backtester.Agent", Spy):
            result = play((fixed("F"), fixed("R"), fixed("L")), 5, rounds=4)
        self.assertEqual(result.totals, (16, 12, 12))
        for t in range(4):
            for seat in range(3):
                order = ("F", "R", "L")
                self.assertEqual(seen[t * 3 + seat],
                                 tuple((order[(seat + i) % 3],) * t for i in range(3)))

    def test_tournament_plays_each_unique_trio_once(self):
        entries = tuple(fixed(m) for m in MOVES)
        totals, ranks, results = tournament(entries, 12, rounds=10)
        self.assertEqual(len({g.names for g in results}), 4)
        self.assertEqual(dict(totals), {"Always F": 120, "Always B": 60,
                                       "Always L": 30, "Always R": 30})
        self.assertEqual(ranks["Always L"], ranks["Always R"])


class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.config = replace(Config(), commitment=10, cooldown=20, scheduled=500)

    def feed(self, strategy, rounds, opponents):
        for _ in range(rounds):
            t = len(strategy.history)
            mine = strategy.select()
            left, right = opponents(t)
            strategy.observe(mine, left, right)

    def test_commitment_and_right_share_alignment(self):
        strategy = Strategy(self.config)
        self.feed(strategy, 10, lambda t: ("B", "F"))
        self.assertEqual(strategy.phase, "share")
        self.assertEqual(strategy.side, "R")
        self.feed(strategy, 9, lambda t: ("B", "F"))
        self.assertEqual("".join(m for m, _, _ in strategy.history), "F" * 10 + "RRF" * 3)

    def test_both_forward_bypass_negotiation(self):
        strategy = Strategy(self.config)
        self.feed(strategy, 10, lambda t: ("F", "F"))
        self.assertEqual(strategy.phase, "exploit")
        self.assertIn(strategy.select(), ("L", "R"))

    def test_one_collision_does_not_abandon_established_ownership(self):
        strategy = Strategy(self.config)
        self.feed(strategy, 40, lambda t: ("B", "B"))
        self.assertTrue(strategy.ownership)
        self.feed(strategy, 1, lambda t: ("F", "B"))
        self.assertEqual(strategy.select(), "F")

    def test_successful_sharing_persists_and_exits_on_real_failure(self):
        strategy = Strategy(self.config, track=True)
        self.feed(strategy, 10, lambda t: ("F", "B"))
        self.feed(strategy, 60, lambda t: ("B" if (t - 10) % 3 == 2 else "F", "B"))
        self.assertTrue(strategy.shared)
        self.assertEqual(strategy.phase, "share")
        successes = [row for row in strategy.events if row[1] == "negotiation_success"]
        self.assertEqual(len(successes), 1)
        self.assertAlmostEqual(successes[0][2][0], 10 / 3)
        self.feed(strategy, 14, lambda t: ("F", "B"))
        self.assertEqual(strategy.phase, "exploit")

    def test_failed_share_retries_at_most_once_and_respects_cooldown(self):
        strategy = Strategy(replace(self.config, scheduled=60), track=True)
        self.feed(strategy, 170, lambda t: ("F", "B"))
        shares = [t for t, name, _ in strategy.events if name == "share"]
        self.assertEqual(shares, [10, 60])
        self.assertEqual(strategy.phase, "exploit")

    def test_reclaim_after_clear_center_and_no_late_reclaim(self):
        strategy = Strategy(self.config, track=True)
        self.feed(strategy, 65, lambda t: ("F", "F"))
        self.feed(strategy, 3, lambda t: ("L", "B"))
        self.assertEqual(strategy.phase, "reinvade")
        self.feed(strategy, 45, lambda t: ("L", "B"))
        self.assertTrue(strategy.ownership)
        late = Strategy(self.config)
        self.feed(late, 950, lambda t: ("F", "F"))
        self.feed(late, 3, lambda t: ("L", "B"))
        self.assertEqual(late.phase, "exploit")

    def test_entry_reconstructs_state_and_accepts_short_histories(self):
        for config in (Config(), hex_bot.CONFIG):
            with patch.object(hex_bot, "CONFIG", config):
                expected = (config.fixed_side if config.version == 1 else
                            "L" if config.version == 2 else "F")
                self.assertEqual(hex_bot.move([], [], []), expected)
                self.assertIn(hex_bot.move(["F"], ["F"], ["F"]), MOVES)
                self.assertEqual(hex_bot.move([], [], []), expected)

    def test_live_and_incremental_match_for_every_variant(self):
        left_policy = BY_NAME["Half F then B"]
        right_policy = BY_NAME["Cycle FR"]
        for version in range(9):
            cfg = replace(self.config, version=version)
            candidate = variant("Entry", cfg)
            result = play((candidate, left_policy, right_policy), 16, rounds=170,
                          focus_name="Entry", trace=True)
            mine, left, right = [], [], []
            with patch.object(hex_bot, "CONFIG", cfg):
                for i, (_, a, b, c, *_) in enumerate(result.trace):
                    self.assertEqual(hex_bot.move(mine, left, right), a, (version, i))
                    mine.append(a)
                    left.append(b)
                    right.append(c)
        self.assertEqual(result.focus["invalid"], 0)


class PredictionTests(unittest.TestCase):
    @staticmethod
    def bits(sequence):
        bits = 0
        for value in sequence:
            bits = (bits << 1) | value
        return bits

    def test_period_detection_two_through_twenty(self):
        for period in range(2, 21):
            pattern = [1] + [0] * (period - 1)
            self.assertEqual(periods(self.bits(pattern * 5), period * 4, period, 0.82),
                             (period, 0.99))

    def test_periodicity_has_evidence_requirement_and_out_of_sample_gate(self):
        self.assertEqual(periods(self.bits([0, 1] * 2), 4, 0, 0.82)[0], 0)
        # Train alternates while the validation set switches to period four.
        sequence = [0, 1] * 45 + [0, 0, 1, 1] * 3
        bits = self.bits(sequence)
        history = [("F", "B" if x else "F", "B") for x in sequence]
        self.assertEqual(periods(bits, 64, 12, 0.82)[0], 2)
        self.assertIsNone(fit_models(history, [bits, -1, -1], Config(version=6))[0])

    def test_context_uses_only_prior_moves(self):
        history = [("F", "F", "B"), ("R", "L", "R"), ("B", "B", "F")]
        changed = history[:2] + [("F", "F", "F")]
        self.assertEqual(context_at(history, 2), context_at(changed, 2))
        self.assertEqual(context_at(history, 2)[1][1], "R")

    def test_conditional_model_is_selected_on_heldout_data(self):
        rng = random.Random(42)
        history, previous = [], "B"
        for _ in range(170):
            mine = rng.choice(("R", "B"))
            history.append((mine, "R" if previous == "R" else "B", "B"))
            previous = mine
        bits = [self.bits(payoffs(l, r)[i] > 0 for _, l, r in history)
                for i in (0, 2, 3)]
        config = Config()
        selected = fit_models(history, bits, config)
        self.assertEqual(selected[1][:2], ("conditional", 1))
        values = forecast(history, bits, selected, 25, config.model_min_count)
        self.assertEqual(values[1] > 0.8, history[-1][0] != "R")


if __name__ == "__main__":
    unittest.main()
