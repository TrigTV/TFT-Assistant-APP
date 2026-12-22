"""Learn how people play from the first collections, then test the claims on new players (docs/LEAK_FINDER.md).

    python scripts/leak_finder.py train      # learn from TRAINED_ON and freeze the model
    python scripts/leak_finder.py confirm    # test the claims and the frozen model on the later collections, once

The model is saved to storage/processed/leak_finder.pkl. `confirm` never changes it, saves its numbers
to storage/processed/leak_finder_check.json, and refuses to run again or on incomplete collections.

    python scripts/leak_finder.py pack       # after the test: what the name tool compares people with
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.analytics import (Setting, covered_by_diamond, final_fights, fit_leaks, fit_strength,  # noqa: E402
                                game_length, habit_table, judge, load_boards, rank_gaps,
                                score_calls, server)
from services.analytics.gaps import HIGH, LOW  # noqa: E402
from services.analytics.leaks import MIN_GAMES, SURE  # noqa: E402
from services.coach import Reference  # noqa: E402
from services.riot.collector import CollectionRun, unique_matches  # noqa: E402

RUNS = ROOT / "storage/raw/riot/runs"
DATABASE = ROOT / "storage/processed/tft.duckdb"
MODEL = ROOT / "storage/processed/leak_finder.pkl"
CHECK = ROOT / "storage/processed/leak_finder_check.json"
PACK = ROOT / "storage/processed/coach.pkl"
TRAINED_ON = ("20261222T082852Z", "20261222T095151Z")
TEST_ON = {"NA1": 150, "EUW1": 150, "KR": 150}  # new players needed on each server
DRAWS = 2000  # redraws behind each 95% range
FOLDS = 5
SWAPS = 20
PASS = 75       # the low end of the range for sure calls must be above this %
TFT_SET = 19


class Sample:
    """The players drawn by some collections, their games, and what is on the boards of those games."""

    def __init__(self, boards, habits: pd.DataFrame, runs: list[CollectionRun], without: "Sample | None" = None):
        players = boards.players
        drawn = [p for run in runs for p in run.state["players"] if p["group"] != "named"]
        # A game listed by two drawn players counts for the first one only.
        owner = {m: p["puuid"] for m, p in unique_matches(drawn).items() if not without or m not in without.matches}
        owner = players["match_id"].map(owner)
        rank = pd.Series({p["puuid"]: p["group"] for p in drawn})
        self.rows = np.flatnonzero(owner.notna())
        self.matches = set(players.loc[self.rows, "match_id"])
        self.owner, game_rank = owner[self.rows], owner.map(rank)

        # Part 1: every board of a player's games.
        length = game_length(players)
        self.boards = habits.loc[self.rows]
        self.fair_boards = Setting(habits, players, self.rows, length, game_rank).remove(
            habits, players, self.rows, length)

        # Part 2: the drawn players' own boards.
        self.mine = self.rows[players.loc[self.rows, "puuid"].isin(rank.index).to_numpy()]
        self.puuid = players.loc[self.mine, "puuid"]
        self.rank = rank[rank.index.isin(self.puuid)]
        self.server = server(players.loc[self.mine]).groupby(self.puuid).first()[self.rank.index]
        self.setting = Setting(habits, players, self.rows, players["last_round"], game_rank)
        self.own = habits.loc[self.mine]
        self.fair = self.setting.remove(habits, players, self.mine, players["last_round"])

    @property
    def peers(self) -> pd.Series:
        """Who each player is compared with: their server and rank."""
        return self.server + " " + self.rank

    def ends(self, averages: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
        """The low- and high-ranked players among `averages`, who is high, and their server."""
        rank = self.rank[averages.index]
        rank = rank[rank.isin(LOW + HIGH)]
        return averages.loc[rank.index], rank.isin(HIGH), self.server[rank.index]


def share_right(right: pd.Series, source: pd.Series) -> dict:
    """% right, with a 95% range from redrawing whole sources: calls on one player are related."""
    totals = right.groupby(source.to_numpy()).agg(["sum", "size"]).to_numpy(float)
    picks = np.random.default_rng(0).integers(0, len(totals), (DRAWS, len(totals)))
    drawn = totals[picks].sum(axis=1)
    low, high = np.quantile(100 * drawn[:, 0] / drawn[:, 1], [.025, .975])
    return {"right": 100 * right.mean(), "low": low, "high": high, "calls": len(right), "sources": len(totals)}


def as_text(share: dict) -> str:
    return f"{share['right']:.0f}% [{share['low']:.0f}-{share['high']:.0f}] of {share['calls']}"


def call_report(calls: pd.DataFrame) -> dict:
    """How the calls the tool would make held up. `one answer` is the score of always giving the commoner one."""
    sure = calls[calls["sure"] >= SURE]
    if sure.empty:
        print("  no sure calls")
        return {"tested": calls["puuid"].nunique(), "calls": 0}
    commoner = calls.groupby("habit")["higher_elsewhere"].mean() > .5
    one_answer = (sure["higher_elsewhere"] == sure["habit"].map(commoner)).mean()
    out = {"tested": calls["puuid"].nunique(), **share_right(sure["right"], sure["puuid"]),
           "expected": 100 * sure["expected"].mean(), "one_answer": 100 * one_answer}
    out["holds"] = bool(out["low"] > PASS and out["high"] >= out["expected"])
    print(f"  {MIN_GAMES} games, sure calls: right {as_text(out)}, expected {out['expected']:.0f}%, "
          f"always the commoner answer {out['one_answer']:.0f}%; {out['sources']} of {out['tested']} players get one; "
          f"{'holds' if out['holds'] else 'not shown'}")
    return out


def swap_report(model, values: pd.DataFrame, puuid: pd.Series, peers: pd.Series) -> dict:
    """The same calls after dealing each rank's games out at random, so that no real person is behind them."""
    rng, rank, found = np.random.default_rng(0), puuid.map(peers), []
    for _ in range(SWAPS):
        dealt = puuid.groupby(rank).transform(lambda p: rng.permutation(p.to_numpy()))
        calls = score_calls(model, values, dealt, peers, MIN_GAMES)
        found.append(calls[calls["sure"] >= SURE])
    out = {"calls": len(pd.concat(found)) / SWAPS, "right": 100 * pd.concat(found)["right"].mean()}
    print(f"  games dealt out at random: {out['calls']:.0f} sure calls, right {out['right']:.0f}%")
    return out


def fight_report(model, boards, rows, habits: pd.DataFrame) -> dict:
    fights = final_fights(boards.players, rows).reset_index(drop=True)
    score = model.score(boards)
    right = pd.Series(model.chance(score[fights["better"]], score[fights["worse"]]) > .5)
    out = {"model": share_right(right, fights["match_id"])}
    for habit in ("two-star 5-costs", "level", "two-star 4-costs", "traits", "three-star units", "items"):
        edge = habits[habit].to_numpy()[fights["better"]] - habits[habit].to_numpy()[fights["worse"]]
        apart = pd.Series(edge != 0)
        out[habit] = share_right(pd.Series(edge > 0)[apart], fights["match_id"][apart])
    for name, share in out.items():
        print(f"  final fights, {'the model picks the winner' if name == 'model' else 'more ' + name + ' wins'}: {as_text(share)}")
    return out


def train(boards) -> int:
    habits = habit_table(boards)
    seen = Sample(boards, habits, [CollectionRun.load(RUNS / r) for r in TRAINED_ON])
    print(f"Training on {len(seen.rank)} players, {len(seen.matches)} matches")
    model = {"trained_on": TRAINED_ON, "strength": fit_strength(boards, seen.rows),
             "habits": fit_leaks(seen.fair, seen.puuid, seen.peers)}
    MODEL.write_bytes(pickle.dumps(model))
    print(f"Frozen: {MODEL.name}, sha256 {hashlib.sha256(MODEL.read_bytes()).hexdigest()}")

    print("Estimate from the training players, each scored by a model that never saw them:")
    calls = []
    for held_out in np.array_split(np.random.default_rng(1).permutation(np.sort(seen.rank.index)), FOLDS):
        kept = ~seen.puuid.isin(held_out)
        fold = fit_leaks(seen.fair[kept], seen.puuid[kept], seen.peers)
        fold_calls = score_calls(fold, seen.fair, seen.puuid, seen.peers, MIN_GAMES)
        calls.append(fold_calls[fold_calls["puuid"].isin(held_out)])
    call_report(pd.concat(calls, ignore_index=True))
    return 0


def test_runs(con) -> list[CollectionRun]:
    """The collections to test on. Stops unless they are complete and have not been tested before."""
    if CHECK.exists():
        raise SystemExit(f"The test has been run; its result is in {CHECK}. A second look would not be a test.")
    runs = [r for r in map(CollectionRun.load, sorted(RUNS.iterdir()))
            if r.settings.groups and r.settings.players > 1 and r.run_id > max(TRAINED_ON)]
    drawn = pd.Series({r.state["platform"].upper(): len(r.state["players"] or ()) for r in runs if r.finished})
    if len(runs) != len(TEST_ON) or drawn.to_dict() != TEST_ON:
        raise SystemExit(f"The test needs finished collections of {TEST_ON}; found {drawn.to_dict()}.")
    built = {m for m, in con.execute("SELECT match_id FROM ingestion_log").fetchall()}
    missing = [m for r in runs for m in unique_matches(r.state["players"])
               if m not in built and m not in r.state["match_failures"]]
    if missing:
        raise SystemExit(f"{len(missing)} matches are not in the database. Run scripts/build_database.py first.")
    return runs


def confirm(boards, runs: list[CollectionRun]) -> int:
    model, habits = pickle.loads(MODEL.read_bytes()), habit_table(boards)
    seen = Sample(boards, habits, [CollectionRun.load(RUNS / r) for r in model["trained_on"]])
    new = Sample(boards, habits, runs, without=seen)
    if set(new.rank.index) & set(seen.rank.index):
        raise SystemExit("A test player was also a training player.")
    print(f"{len(new.rank)} new players, {len(new.matches)} new matches: {new.server.value_counts().to_dict()}")

    lobbies, fair = (values.groupby(new.owner).mean() for values in (new.boards, new.fair_boards))
    averages, high, group = new.ends(lobbies)
    claims = judge(averages, new.ends(fair)[0], high, group)
    own = rank_gaps(*new.ends(new.own.groupby(new.puuid).mean()))
    claims[["own_gap", "own_from", "own_to"]] = own[["gap", "from", "to"]]
    print(claims.round(3).to_string())
    rank, group = new.rank[lobbies.index], new.server[lobbies.index]
    diamond = covered_by_diamond(lobbies, rank, group)
    print(f"Diamond has come {diamond['covered']:.0f}% [{diamond['low']:.0f}-{diamond['high']:.0f}] of the way from "
          f"Gold to the top; {'holds' if diamond['holds'] else 'not shown'}")
    calls = score_calls(model["habits"], new.fair, new.puuid, new.peers, MIN_GAMES)
    result = {"trained_on": model["trained_on"], "tested_on": [r.run_id for r in runs],
              "model_sha256": hashlib.sha256(MODEL.read_bytes()).hexdigest(), "players": len(new.rank),
              "matches": len(new.matches), "claims": claims.reset_index(names="habit").to_dict("records"),
              "by_rank": lobbies.groupby([group, rank]).mean().groupby(level=1).mean().T.to_dict(), "diamond": diamond,
              "calls": call_report(calls),
              "calls_by_server": {s: call_report(calls[calls["puuid"].map(new.server) == s]) for s in TEST_ON},
              "swapped": swap_report(model["habits"], new.fair, new.puuid, new.peers),
              "fights": fight_report(model["strength"], boards, new.rows, habits)}
    CHECK.write_text(json.dumps(result, indent=2, default=float), encoding="utf-8")
    return 0


def pack(boards) -> int:
    check, model = json.loads(CHECK.read_text(encoding="utf-8")), pickle.loads(MODEL.read_bytes())
    runs = [CollectionRun.load(RUNS / r) for r in (*check["trained_on"], *check["tested_on"])]
    everyone = Sample(boards, habit_table(boards), runs)
    proven = tuple(c["habit"] for c in check["claims"] if c["verdict"] == "holds")
    PACK.write_bytes(pickle.dumps(Reference(
        model["habits"], everyone.setting, everyone.fair.groupby(everyone.puuid).mean(), everyone.rank,
        everyone.server, proven)))
    print(f"{PACK.name}: {len(everyone.rank)} players, {len(proven)} differences that held")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("train", "confirm", "pack"))
    args = p.parse_args(argv)
    with duckdb.connect(str(DATABASE), read_only=True) as con:
        runs = test_runs(con) if args.command == "confirm" else None
        boards = load_boards(con, TFT_SET)
    if args.command == "confirm":
        return confirm(boards, runs)
    return train(boards) if args.command == "train" else pack(boards)


if __name__ == "__main__":
    sys.exit(main())
