import tempfile
import unittest

import numpy as np
import pandas as pd

from services.analytics import HABITS, HabitModel
from services.coach import LookupFailed, Reference, find_player, player_report
from services.riot import MatchArchive, RiotConfig
from tests.data.samples import match_dict
from tests.riot.fakes import TEST_KEY, FakeRiot

ME, SET = "me", 99
ACCOUNT = "/riot/account/v1/accounts/by-riot-id/Aman/NA1"


def riot(games: int, traits: int, tier="GOLD") -> FakeRiot:
    """A player whose every final board has `traits` active traits of four units each."""
    fake = FakeRiot().add(ACCOUNT, {"puuid": ME, "gameName": "Aman", "tagLine": "NA1"})
    fake.add(f"/tft/league/v1/by-puuid/{ME}", [{"queueType": "RANKED_TFT", "tier": tier, "rank": "II", "leaguePoints": 5}])
    ids = [f"NA1_{100 + i}" for i in range(games)]
    fake.add(f"/tft/match/v1/matches/by-puuid/{ME}/ids", ids)
    for match_id in ids:
        match = match_dict(match_id)
        mine = match["info"]["participants"][3]
        mine["puuid"] = match["metadata"]["participants"][3] = ME
        mine["traits"] = [{"name": f"T{i}", "num_units": 4, "style": 1, "tier_current": 1, "tier_total": 3} for i in range(traits)]
        fake.add(f"/tft/match/v1/matches/{match_id}", match)
    return fake


class NoSetting:
    def remove(self, habits, players, rows, rounds):
        return habits.loc[rows]


def reference(proven=("traits",)) -> Reference:
    """Gold players average 5 traits and top players 7; players differ by about 1, games by about 1."""
    names = [f"gold-{i}" for i in range(40)] + [f"top-{i}" for i in range(40)]
    averages = pd.DataFrame(np.random.default_rng(0).normal(5, 1, (80, len(HABITS))), names, list(HABITS))
    averages.iloc[40:] += 2
    one = pd.Series(1.0, list(HABITS))
    return Reference(HabitModel(averages, one, one * 0, one), NoSetting(), averages,
                     pd.Series([n.split("-")[0] for n in names], names), pd.Series("NA1", names), tuple(proven), ())


def report(games: int, traits: int, tier="GOLD", **kw) -> dict:
    with tempfile.TemporaryDirectory() as tmp, riot(games, traits, tier):
        player = find_player(RiotConfig(api_key=TEST_KEY), MatchArchive(tmp), "Aman#NA1", "NA1", tft_set=SET, since=0)
    out = player_report(reference(**kw), player.boards, player.puuid, "NA1", player.group)
    return out | {"traits": next((h for h in out["habits"] if h["habit"] == "traits"), None)}


class ReportTests(unittest.TestCase):
    def test_names_a_habit_that_is_clearly_different(self):
        low, high = report(24, traits=1), report(24, traits=9)
        self.assertEqual((low["traits"]["verdict"], low["traits"]["closer"], low["traits"]["you"]), ("lower", False, 1.0))
        self.assertEqual((high["traits"]["verdict"], high["traits"]["closer"]), ("higher", True))
        self.assertAlmostEqual(low["traits"]["usual"], 5, delta=.5)
        self.assertAlmostEqual(low["traits"]["top"], 7, delta=.5)

    def test_says_nothing_about_an_ordinary_player(self):
        self.assertIsNone(report(24, traits=5)["traits"]["verdict"])

    def test_says_nothing_before_twenty_games(self):
        early = report(19, traits=1)
        self.assertFalse(early["enough"])
        self.assertTrue(all(h["verdict"] is None for h in early["habits"]))

    def test_no_better_or_worse_where_the_ranks_were_not_shown_to_differ(self):
        traits = report(24, traits=1, proven=())["traits"]
        self.assertEqual((traits["verdict"], traits["closer"]), ("lower", None))

    def test_a_rank_the_study_does_not_cover(self):
        silver = report(24, traits=1, tier="SILVER")
        self.assertEqual((silver["games"], silver["peers"], silver["habits"]), (24, 0, []))


class LookupTests(unittest.TestCase):
    def find(self, riot_id="Aman#NA1", server="NA1", archive="unused"):
        return find_player(RiotConfig(api_key=TEST_KEY), MatchArchive(archive), riot_id, server, tft_set=SET, since=0)

    def test_a_second_lookup_does_not_download_the_games_again(self):
        with tempfile.TemporaryDirectory() as tmp, riot(3, 2) as fake:
            first, asked = self.find(archive=tmp), len(fake.calls)
            again = self.find(archive=tmp)
            self.assertEqual((asked, len(fake.calls) - asked), (3 + 3, 3))
        self.assertEqual((len(first.boards), len(again.boards)), (24, 24))
        self.assertEqual((first.name, first.rank, first.group), ("Aman#NA1", "Gold II 5 LP", "gold"))

    def test_the_server_decides_where_to_ask(self):
        with FakeRiot() as fake, self.assertRaises(LookupFailed):
            self.find(server="KR")
        self.assertEqual(fake.calls[0]["host"], "asia.api.riotgames.com")

    def test_problems_are_told_in_plain_words(self):
        with FakeRiot():
            for riot_id, server, words in (("Aman", "NA1", "Name#NA1"), ("Nobody#NA1", "NA1", "no player called Nobody#NA1"),
                                           ("Aman#NA1", "BR1", "Pick one of")):
                with self.subTest(riot_id=riot_id, server=server), self.assertRaisesRegex(LookupFailed, words):
                    self.find(riot_id, server)
        for status in (401, 403):
            with self.subTest(status=status), FakeRiot().add(ACCOUNT, status=status), \
                    self.assertRaisesRegex(LookupFailed, "did not accept the key"):
                self.find()


if __name__ == "__main__":
    unittest.main()
