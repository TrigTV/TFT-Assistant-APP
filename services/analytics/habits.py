"""How someone plays, as plain counts read off their final boards."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .boards import Boards

HABITS = {
    "traits": "active traits made of two or more units",
    "items": "finished items",
    "two-star 4-costs": "4-cost units at two stars or more",
    "two-star 5-costs": "5-cost units at two stars or more",
    "items on one-stars": "items sitting on one-star units",
    "level": "level reached",
    "three-star units": "units at three stars",
    "50+ gold": "% of games ended with 50 gold or more unspent",
    "loose component": "% of games ended with an unbuilt item component on the board",
}
ROUNDS = (20, 38)  # rarer final rounds count as the nearest of these


def habit_table(boards: Boards) -> pd.DataFrame:
    """One row per board, one column per habit."""
    units, items, players = boards.units, boards.items, boards.players
    cost, two_star = units["cost"] + 1, units["stars"] >= 2  # Riot counts costs from 0
    loose = items["item"].str.contains("Component")

    def count(rows: pd.DataFrame) -> np.ndarray:
        return rows.groupby("board").size().reindex(players.index, fill_value=0).to_numpy(float)

    one_star_items = units[units["stars"] == 1].groupby("board")["items"].sum()
    return pd.DataFrame({
        "traits": count(boards.traits[boards.traits["units"] >= 2]),
        "items": count(items[~loose]),
        "two-star 4-costs": count(units[(cost == 4) & two_star]),
        "two-star 5-costs": count(units[(cost == 5) & two_star]),
        "items on one-stars": one_star_items.reindex(players.index, fill_value=0).to_numpy(float),
        "level": players["level"].to_numpy(float),
        "three-star units": count(units[units["stars"] == 3]),
        "50+ gold": 100.0 * (players["gold_left"] >= 50).to_numpy(),
        "loose component": 100.0 * (count(items[loose]) > 0),
    }, index=players.index)[list(HABITS)]


def server(players: pd.DataFrame) -> pd.Series:
    """The game server each board was played on, such as NA1."""
    return players["match_id"].str.split("_").str[0]


def game_length(players: pd.DataFrame) -> pd.Series:
    """The last round of each board's game, the same for all eight players."""
    return players.groupby("match_id")["last_round"].transform("max")


class Setting:
    """What a habit owes to the server, the day and the number of rounds, learned from every board in `rows`.

    `rounds` has one value per board: the length of the game, or how long that player survived.
    `rank` is the rank of each game; it is part of the fit so that a day on which more
    high-ranked games were played doesn't take the credit for how they are played.
    """

    def __init__(self, habits: pd.DataFrame, players: pd.DataFrame, rows: np.ndarray, rounds: pd.Series, rank: pd.Series):
        labels = self._labels(players.loc[rows], rounds.loc[rows]) | {"rank": rank.loc[rows]}
        dummies = [pd.get_dummies(values, dtype=float) for values in labels.values()]
        effects = np.linalg.lstsq(np.hstack(dummies), habits.loc[rows].to_numpy(), rcond=None)[0]
        ends = np.cumsum([d.shape[1] for d in dummies])[:-1]
        self.effects = {name: pd.DataFrame(e, index=d.columns, columns=habits.columns)
                        for name, d, e in zip(labels, dummies, np.split(effects, ends)) if name != "rank"}

    def remove(self, habits: pd.DataFrame, players: pd.DataFrame, rows: np.ndarray, rounds: pd.Series) -> pd.DataFrame:
        """`rows` of the habits, as distances from what is usual for that server, day and number of rounds."""
        out = habits.loc[rows]
        for name, values in self._labels(players.loc[rows], rounds.loc[rows]).items():
            effect = self.effects[name]
            known = values if name == "server" else effect.index[effect.index.get_indexer(values, method="nearest")]
            out = out - effect.loc[known].to_numpy()
        return out

    @staticmethod
    def _labels(players: pd.DataFrame, rounds: pd.Series) -> dict[str, pd.Series]:
        return {"server": server(players), "round": rounds.clip(*ROUNDS), "day": players["game_creation"].dt.floor("D")}
