"""A player's habits next to their own rank and the top ranks, saying only what their games can support."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from services.analytics import HABITS, Boards, HabitModel, Setting, habit_table, server
from services.analytics.gaps import CLAIMS, HIGH
from services.analytics.leaks import MIN_GAMES, SURE


@dataclass(frozen=True)
class Reference:
    """What the study learned, and the averages of the players it sampled."""

    model: HabitModel
    setting: Setting
    averages: pd.DataFrame    # one row per sampled player: habits with the setting taken out
    rank: pd.Series           # their rank group, such as gold
    server: pd.Series         # their server, such as NA1
    proven: tuple[str, ...]   # habits whose difference between the ranks held on new players
    collections: tuple[str, ...]  # where those players came from

    def players(self, server_name: str, ranks: tuple[str, ...], without: str) -> pd.DataFrame:
        """The averages of everyone else sampled on that server in those ranks."""
        same = (self.server == server_name) & self.rank.isin(ranks) & (self.averages.index != without)
        return self.averages[same]


def player_report(reference: Reference, boards: Boards, puuid: str, server_name: str, rank: str) -> dict:
    """Every habit with the player's average, what is usual in games like theirs, and a verdict or None.

    A verdict needs MIN_GAMES games and a chance of at least SURE. `closer` says whether the
    player leans the way the top ranks do; it is None where the ranks were not shown to differ.
    """
    players = boards.players
    rows = np.flatnonzero((players["puuid"] == puuid) & (server(players) == server_name))
    peers = reference.players(server_name, (rank,), without=puuid)
    top = reference.players(server_name, HIGH, without=puuid)
    out = {"games": len(rows), "peers": len(peers), "top": len(top), "enough": len(rows) >= MIN_GAMES, "habits": []}
    if not len(rows) or not len(peers):
        return out
    habits = habit_table(boards)
    own, fair = habits.loc[rows], reference.setting.remove(habits, players, rows, players["last_round"])
    owed = own.mean() - fair.mean()  # what the server, the days and surviving this long add
    call = reference.model.compare(fair, peers)
    for habit, words in HABITS.items():
        higher = float(call.loc[habit, "chance_higher"])
        verdict = None
        if out["enough"] and max(higher, 1 - higher) >= SURE:
            verdict = "higher" if higher > .5 else "lower"
        closer = None
        if verdict and habit in reference.proven:
            closer = (CLAIMS[habit] > 0) == (verdict == "higher")
        out["habits"].append({
            "habit": habit, "words": words, "you": float(own[habit].mean()),
            "usual": float(owed[habit] + peers[habit].mean()), "top": float(owed[habit] + top[habit].mean()),
            "proven": habit in reference.proven, "verdict": verdict, "sure": max(higher, 1 - higher), "closer": closer})
    return out
