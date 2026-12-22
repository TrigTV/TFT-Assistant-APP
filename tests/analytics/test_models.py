import unittest

import numpy as np
import pandas as pd

from services.analytics import (HABITS, Setting, StrengthModel, covered_by_diamond, final_fights, fit_leaks, fit_strength,
                                game_length, judge, rank_gaps, score_calls)
from services.analytics.gaps import CLAIMS
from services.analytics.leaks import SURE

from .synthetic import lobbies


class StrengthTests(unittest.TestCase):
    def test_learns_what_wins_a_final_fight(self):
        boards = lobbies(240)
        seen, unseen = np.split(np.arange(len(boards)), 2)
        model, fights = fit_strength(boards, seen), final_fights(boards.players, unseen)
        self.assertEqual(len(fights), 120)
        score = model.score(boards)
        self.assertTrue((model.chance(score[fights["better"]], score[fights["worse"]]) > .5).all())

    def test_the_two_chances_add_up_to_one(self):
        a, b = np.array([0.3, -2.0]), np.array([1.0, 0.5])
        np.testing.assert_allclose(StrengthModel.chance(a, b) + StrengthModel.chance(b, a), 1)


def people(gap=0.0, seed=0):
    """Average habits of 25 low- and 25 high-ranked people a server, `gap` apart in every habit, with 0.5 between people."""
    group = np.repeat(["NA1", "EUW1", "KR"], 50)
    high = np.tile(np.repeat([False, True], 25), 3)
    values = np.random.default_rng(seed).normal(0, .5, (len(high), len(HABITS))) + gap * high[:, None]
    return pd.DataFrame(values, columns=list(HABITS)), pd.Series(high), pd.Series(group)


class GapTests(unittest.TestCase):
    def test_finds_a_real_gap(self):
        gaps = rank_gaps(*people(gap=1.0))
        self.assertTrue((gaps["by_luck"] < .001).all())
        self.assertTrue(((gaps["from"] < 1) & (gaps["to"] > 1)).mean() > .7)

    def test_luck_rarely_passes_for_a_gap(self):
        found = sum((rank_gaps(*people(seed=s), shuffles=499)["by_luck"] < .05).any() for s in range(20))
        self.assertLessEqual(found, 4)

    def test_a_server_that_is_different_is_not_a_rank_gap(self):
        values, high, group = people()
        self.assertTrue((rank_gaps(values.add(5.0 * (group == "KR"), axis=0), high, group)["by_luck"] > .05).all())

    def test_a_claim_must_hold_on_every_server(self):
        values, high, group = people(gap=1.0)
        verdict = judge(values, values, high, group)["verdict"]
        self.assertEqual((verdict["traits"], verdict["items on one-stars"]), ("holds", "not shown"))  # claimed: fewer
        values.loc[(group == "KR") & high, "traits"] -= 1.0
        self.assertEqual(judge(values, values, high, group)["verdict"]["traits"], "holds overall only")

    def test_a_gap_that_is_only_the_setting_does_not_hold(self):
        (seen, high, group), (fair, *_) = people(gap=1.0), people()
        self.assertEqual(set(judge(seen, fair, high, group)["verdict"]), {"not shown"})

    def test_how_far_diamond_has_come(self):
        rng = np.random.default_rng(0)
        for where, expected in ((0.9, True), (0.5, False)):
            rank = pd.Series(np.tile(np.repeat(["gold", "diamond", "top"], 25), 3))
            level = rank.map({"gold": 0.0, "diamond": where, "top": 1.0}).to_numpy()[:, None] * list(CLAIMS.values())
            values = pd.DataFrame(level + rng.normal(0, .3, (len(rank), len(CLAIMS))), columns=list(CLAIMS))
            found = covered_by_diamond(values, rank, pd.Series(np.repeat(["NA1", "EUW1", "KR"], 75)))
            self.assertTrue(found["low"] < 100 * where < found["high"])
            self.assertEqual(found["holds"], expected)


class SettingTests(unittest.TestCase):
    def setUp(self):
        self.players = pd.DataFrame({
            "match_id": np.repeat([f"NA1_{i}" for i in range(40)], 8), "last_round": np.tile(np.arange(26, 34), 40),
            "game_creation": pd.Timestamp("2026-12-10") + pd.to_timedelta(np.repeat(np.arange(40) // 20, 8), "D")})
        self.rows = np.arange(len(self.players))
        # Day 1 is mostly low-ranked games and day 2 mostly high-ranked ones.
        self.rank = pd.Series(np.repeat(np.where(np.arange(40) % 4 == 0, np.arange(40) < 20, np.arange(40) >= 20), 8))

    def left(self, values, rounds):
        habits = pd.DataFrame({"level": values})
        return Setting(habits, self.players, self.rows, rounds, self.rank).remove(habits, self.players, self.rows, rounds)["level"]

    def test_the_day_and_the_rounds_are_taken_out(self):
        day_two = np.repeat(np.arange(40) >= 20, 8)
        rounds = self.players["last_round"]
        self.assertLess(self.left(5.0 * day_two + 0.5 * rounds, rounds).std(), 1e-6)

    def test_the_day_does_not_take_the_credit_for_the_rank(self):
        left = self.left(1.0 * self.rank, game_length(self.players))
        self.assertAlmostEqual(left[self.rank].mean() - left[~self.rank].mean(), 1.0, places=6)


def seasons(habit, seed=0):
    """48 games each of 40 people in two ranks, with noise of 1 a game.

    Even-numbered people sit `habit` above their rank in active traits, odd-numbered ones as far below.
    """
    rng = np.random.default_rng(seed)
    names = [f"{rank}-{i}" for rank in ("NA1 gold", "NA1 master") for i in range(40)]
    ranks = pd.Series([n.split("-")[0] for n in names], names)
    lean = pd.Series(habit * np.tile([1, -1], 40), names)
    puuid = pd.Series(np.repeat(names, 48))
    values = pd.DataFrame({h: rng.normal(0, 1, len(puuid)) + (ranks[puuid] == "NA1 master").to_numpy() for h in HABITS})
    values["traits"] += lean[puuid].to_numpy()
    return values, puuid, ranks


class LeakTests(unittest.TestCase):
    def calls(self, habit):
        values, puuid, ranks = seasons(habit, seed=2)
        averages = values.groupby(puuid).mean()
        return score_calls(fit_leaks(*seasons(habit, seed=1)), values, puuid,
                           lambda p: averages[(ranks[averages.index] == ranks[p]) & (averages.index != p)])

    def test_finds_a_real_habit_and_says_so(self):
        traits = self.calls(1.0).query("habit == 'traits'")
        self.assertGreater((traits["sure"] >= SURE).mean(), .7)
        self.assertGreater(traits["right"].mean(), .95)
        self.assertGreater(traits["expected"].mean(), .9)

    def test_stays_quiet_when_there_are_no_habits(self):
        self.assertLess((self.calls(0.0)["sure"] >= SURE).mean(), .05)

    def test_more_games_make_it_surer(self):
        values, puuid, ranks = seasons(1.0)
        model, own = fit_leaks(values, puuid, ranks), values[puuid == "NA1 gold-0"]
        gold = values.groupby(puuid).mean()[lambda a: a.index.str.startswith("NA1 gold")]
        few, many = (model.compare(own.iloc[:n], gold).loc["traits"] for n in (1, 48))
        self.assertGreater(many["chance_higher"], few["chance_higher"])
        self.assertLess(many["error"], few["error"])


if __name__ == "__main__":
    unittest.main()
