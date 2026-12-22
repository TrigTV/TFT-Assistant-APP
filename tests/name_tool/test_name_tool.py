import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.share_reference import share
from services import coach
from services.analytics import HABITS, HabitModel, Setting, habit_table, load_boards
from services.data.database import TftDatabase, utc_now
from services.data.normalizer import normalize_match
from services.data.parser import parse_match
from services.name_tool import LookupFailed, find_player, load_reference, player_report
from services.name_tool.report import game_row
from services.riot import RiotConfig
from tests.data.samples import match_dict
from tests.riot.fakes import TEST_KEY, FakeRiot

ME, SET, DAY = "me", 99, 86_400_000
ACCOUNT = "/riot/account/v1/accounts/by-riot-id/Aman/NA1"
MATCH = "/tft/match/v1/matches/"


def traits(active: int) -> list[dict]:
    return [{"name": f"T{i}", "num_units": 4, "style": 1, "tier_current": 1, "tier_total": 3} for i in range(active)]


def riot(games: int, active: int, tier="GOLD") -> FakeRiot:
    """A player whose every final board has `active` traits of four units each."""
    fake = FakeRiot().add(ACCOUNT, {"puuid": ME, "gameName": "Aman", "tagLine": "NA1"})
    fake.add(f"/tft/league/v1/by-puuid/{ME}",
             [{"queueType": "RANKED_TFT", "tier": tier, "rank": "II", "leaguePoints": 5}])
    ids = [f"NA1_{100 + i}" for i in range(games)]
    fake.add(f"/tft/match/v1/matches/by-puuid/{ME}/ids", ids)
    for match_id in ids:
        match = match_dict(match_id)
        match["info"]["participants"][3] |= {"puuid": ME, "traits": traits(active)}
        fake.add(MATCH + match_id, match)
    return fake


def reference(top_ranks_are="higher") -> dict:
    """Gold players average 5 of everything and top players 7; players differ by about 1, games by about 1."""
    size, level = len(HABITS), [0.0] * len(HABITS)
    return {"habits": HABITS, "top_ranks_are": [top_ranks_are] * size, "sure": .98, "min_games": 20,
            "ranks": {"NA1 gold": {"players": 40, "mean": [5.0] * size, "variance": [1.0] * size}},
            "top": {"NA1": {"players": 40, "mean": [7.0] * size, "variance": [1.0] * size}},
            "server": {"NA1": level}, "day": [[20_000, level]], "round": [[30, level]],
            "lasting": [1.0] * size, "streak": level, "game": [1.0] * size}


def report(games: int, active: int, tier="GOLD", **kw) -> dict:
    with tempfile.TemporaryDirectory() as tmp, riot(games, active, tier):
        player = find_player(RiotConfig(api_key=TEST_KEY), Path(tmp), "Aman#NA1", "NA1", tft_set=SET, since=0)
    out = player_report(reference(**kw), player.games, "NA1", player.group)
    return out | {"traits": next((h for h in out["habits"] if h["habit"] == "traits"), None)}


class ReportTests(unittest.TestCase):
    def test_names_a_habit_that_is_clearly_different(self):
        low, high = report(24, active=1), report(24, active=9)
        self.assertEqual((low["traits"]["verdict"], low["traits"]["closer"]), ("lower", False))
        self.assertEqual((high["traits"]["verdict"], high["traits"]["closer"]), ("higher", True))
        self.assertEqual([low["traits"][k] for k in ("you", "usual", "top")], [1, 5, 7])

    def test_says_nothing_about_an_ordinary_player(self):
        self.assertIsNone(report(24, active=5)["traits"]["verdict"])

    def test_says_nothing_before_twenty_games(self):
        early = report(19, active=1)
        self.assertFalse(early["enough"])
        self.assertTrue(all(h["verdict"] is None for h in early["habits"]))

    def test_no_better_or_worse_where_the_ranks_were_not_shown_to_differ(self):
        found = report(24, active=1, top_ranks_are=None)["traits"]
        self.assertEqual((found["verdict"], found["closer"]), ("lower", None))

    def test_a_rank_the_study_does_not_cover(self):
        silver = report(24, active=1, tier="SILVER")
        self.assertEqual((silver["games"], silver["peers"], silver["habits"]), (24, 0, []))


class GameRowTests(unittest.TestCase):
    def test_counts_what_is_on_the_board(self):
        def unit(cost, stars, *items):
            return {"character_id": "U", "itemNames": list(items), "name": "", "rarity": cost - 1, "tier": stars}

        match = match_dict()
        match["info"]["participants"][3] |= {
            "puuid": ME, "last_round": 31, "level": 8, "gold_left": 50,
            "traits": traits(2) + [traits(1)[0] | {"num_units": 1}],
            "units": [unit(4, 2, "Sword"), unit(5, 3, "Bow", "TFT_Item_Component_Rod"), unit(4, 1, "Cape"), unit(1, 4)]}
        self.assertEqual(game_row(match, ME, SET)[1:], [31, 2, 3, 1, 1, 1, 8, 2, 100, 100])

    def test_other_games_do_not_count(self):
        def changed(**info):
            match = match_dict()
            match["info"] |= info
            return match

        for match in (changed(queue_id=1090), changed(tft_set_number=98), match_dict(players=4), {}, {"info": {}}):
            self.assertIsNone(game_row(match, "puuid-0", SET))
        self.assertIsNone(game_row(match_dict(), "somebody else", SET))


class SameAsTheStudyTests(unittest.TestCase):
    """The study tested services/coach. The small copy has to say the same."""

    @classmethod
    def setUpClass(cls):
        cls.rng = np.random.default_rng(0)
        cls.matches = {f"NA1_{i}": cls.random_match(f"NA1_{i}") for i in range(100, 160)}
        with TftDatabase(":memory:") as db:
            for match_id, match in cls.matches.items():
                now, parsed = utc_now(), parse_match(json.dumps(match).encode())
                db.write_match(normalize_match(parsed, source_file=match_id, ingested_at=now),
                               {"match_id": match_id, "raw_sha256": "", "source_file": match_id, "status": "inserted",
                                "schema_version": 1, "processed_at": now, "warnings": None, "error": None})
            cls.boards = load_boards(db.con, SET)
        cls.model = cls.random_model()

    @classmethod
    def random_match(cls, match_id: str) -> dict:
        roll, match = cls.rng.integers, match_dict(match_id)
        match["info"]["gameCreation"] += int(roll(0, 6)) * 2 * DAY
        for p in match["info"]["participants"]:
            p |= {"last_round": int(roll(12, 45)), "level": int(roll(5, 11)), "gold_left": int(roll(0, 90)),
                  "traits": traits(int(roll(0, 9)))}
            p["units"] = [
                {"character_id": "U", "name": "", "rarity": int(roll(0, 5)), "tier": int(roll(1, 5)),
                 "itemNames": [("Component" if roll(0, 6) == 0 else "Item") + str(k) for k in range(roll(0, 4))]}
                for _ in range(roll(3, 10))]
        return match

    @classmethod
    def random_model(cls) -> coach.Reference:
        habits, players = habit_table(cls.boards), cls.boards.players
        days = players["game_creation"].dt.floor("D")
        seen = np.flatnonzero(~days.isin(sorted(days.unique())[2:3]))  # one day in the middle is new to the model
        rank = pd.Series(np.where(players.index % 2, "gold", "top"), players.index)
        setting = Setting(habits, players, seen, players["last_round"], rank)
        fair = setting.remove(habits, players, players.index.to_numpy(), players["last_round"])
        names, usual = [f"p{i}" for i in range(80)], fair.mean()
        usual["traits"] -= fair["traits"].std()  # so that the players here stand out in two habits
        usual["level"] += fair["level"].std()
        averages = pd.DataFrame(cls.rng.normal(usual, fair.std() / 5, (80, len(HABITS))), names, list(HABITS))
        return coach.Reference(HabitModel(averages, fair.var() / 40, fair.var() / 400, fair.var()), setting, averages,
                               pd.Series(["gold", "top"] * 40, names), pd.Series("NA1", names), ("traits", "level"), ())

    def test_every_number_and_verdict_is_the_same(self):
        shared, verdicts = json.loads(json.dumps(share(self.model))), set()
        for seat in range(8):
            puuid = f"puuid-{seat}"
            games = {m: game_row(match, puuid, SET) for m, match in self.matches.items()}
            small = player_report(shared, games, "NA1", "gold")
            tested = coach.player_report(self.model, self.boards, puuid, "NA1", "gold")
            self.assertEqual([small[k] for k in ("games", "peers", "enough")],
                             [tested[k] for k in ("games", "peers", "enough")])
            for ours, theirs in zip(small["habits"], tested["habits"], strict=True):
                with self.subTest(puuid=puuid, habit=theirs["habit"]):
                    self.assertEqual([ours[k] for k in ("habit", "words", "verdict", "closer")],
                                     [theirs[k] for k in ("habit", "words", "verdict", "closer")])
                    for number in ("you", "usual", "top", "sure"):
                        self.assertAlmostEqual(ours[number], theirs[number], places=9)
                    verdicts.add((theirs["verdict"], theirs["closer"]))
        self.assertLessEqual({(None, None), ("higher", True), ("lower", False)}, verdicts)


class SharedFileTests(unittest.TestCase):
    def test_holds_averages_and_no_players(self):
        shared = load_reference()
        self.assertEqual(len(shared["ranks"]), 18)
        self.assertTrue(all(group["players"] >= 20 for part in ("ranks", "top") for group in shared[part].values()))
        words = {w for w in json.dumps(shared).split('"')[1::2] if len(w) > 60}
        self.assertEqual(words, {shared["made_from"]["model_sha256"]})  # a player ID is 78 characters

    def test_needs_no_packages_but_the_riot_client(self):
        code = ("import sys, services.name_tool\n"
                "print({'numpy', 'pandas', 'scipy', 'sklearn', 'duckdb'} & set(sys.modules))")
        ran = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(ran.stdout.strip(), "set()")


class LookupTests(unittest.TestCase):
    def find(self, riot_id="Aman#NA1", server="NA1", folder="unused"):
        return find_player(RiotConfig(api_key=TEST_KEY), Path(folder), riot_id, server, tft_set=SET, since=0)

    def test_a_second_lookup_does_not_download_the_games_again(self):
        with tempfile.TemporaryDirectory() as tmp, riot(3, 2) as fake:
            first, asked = self.find(folder=tmp), len(fake.calls)
            again = self.find(folder=tmp)
            self.assertEqual((asked, len(fake.calls) - asked), (3 + 3, 3))
        self.assertEqual(first, again)
        self.assertEqual((first.name, first.rank, first.group, len(first.games)),
                         ("Aman#NA1", "Gold II 5 LP", "gold", 3))

    def test_games_read_before_a_failure_are_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            with riot(3, 2) as fake:
                fake.routes[MATCH + "NA1_102"] = [(403, {}, b"")]
                with self.assertRaises(LookupFailed):
                    self.find(folder=tmp)
            with riot(3, 2) as fake:
                self.find(folder=tmp)
                self.assertEqual(len(fake.calls), 3 + 1)

    def test_a_game_riot_no_longer_has_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp, riot(3, 2) as fake:
            fake.routes[MATCH + "NA1_101"] = [(404, {}, b"")]
            self.assertEqual([m for m, row in self.find(folder=tmp).games.items() if row], ["NA1_100", "NA1_102"])

    def test_the_server_decides_where_to_ask(self):
        with FakeRiot() as fake, self.assertRaises(LookupFailed):
            self.find(server="KR")
        self.assertEqual(fake.calls[0]["host"], "asia.api.riotgames.com")

    def test_problems_are_told_in_plain_words(self):
        with FakeRiot():
            for riot_id, server, words in (("Aman", "NA1", "Name#NA1"),
                                           ("Nobody#NA1", "NA1", "no player called Nobody#NA1"),
                                           ("Aman#NA1", "BR1", "Pick one of")):
                with self.subTest(riot_id=riot_id, server=server), self.assertRaisesRegex(LookupFailed, words):
                    self.find(riot_id, server)
        for status in (401, 403):
            with self.subTest(status=status), FakeRiot().add(ACCOUNT, status=status), \
                    self.assertRaisesRegex(LookupFailed, "did not accept the key"):
                self.find()


if __name__ == "__main__":
    unittest.main()
