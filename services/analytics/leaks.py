"""Which habits set one player apart from others of their rank, and how sure is that?

A player's average is their rank's average, plus their own lasting habit, plus a
recent streak, plus the luck of each game. Few or noisy games pull the estimate
back to the rank and lower the confidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd
from scipy.stats import norm

SURE = 0.98       # below this the tool says nothing; 0.95 after 10 games was not reliable enough when tested
MIN_GAMES = 20
MIN_OTHERS = 15   # games needed to check a call against
TINY = 1e-6       # a habit that never varies means "no idea", not a division by zero


@dataclass(frozen=True)
class HabitModel:
    average: pd.DataFrame  # server and rank x habit: what is usual there
    lasting: pd.Series     # variance between players of one rank that is still there in later games
    streak: pd.Series      # variance between players that is not
    game: pd.Series        # variance between one player's games

    def compare(self, own: pd.DataFrame, peers: pd.DataFrame) -> pd.DataFrame:
        """For each habit: the player's likely lasting gap from their peers, and the chance it is above 0.

        `own` has one row per game, `peers` one row per other player of the same server and rank.
        """
        trust = self.lasting / (self.lasting + self.streak + self.game / len(own) + peers.var() / len(peers))
        gap = trust * (own.mean() - peers.mean())
        error = np.sqrt(self.lasting * (1 - trust))
        return pd.DataFrame({"gap": gap, "error": error, "chance_higher": norm.cdf(gap / error)})


def fit_leaks(values: pd.DataFrame, puuid: pd.Series, ranks: pd.Series) -> HabitModel:
    """`values` are habits per board, oldest first, with the setting removed; `ranks` maps puuid -> rank."""
    average = values.groupby(puuid).mean()
    average = average.groupby(ranks[average.index]).mean()
    apart = values - average.loc[ranks[puuid]].to_numpy()
    players, games = apart.groupby(puuid), puuid.map(puuid.value_counts())
    within = (players.var() * (players.size() - 1).to_numpy()[:, None]).sum() / (len(apart) - players.ngroups)
    between = players.mean().var() - within * (1 / players.size()).mean()

    first_half = players.cumcount() < games // 2
    early = apart[first_half].groupby(puuid[first_half]).mean()
    late = apart[~first_half].groupby(puuid[~first_half]).mean()
    both = early.index.intersection(late.index)
    lasting = pd.Series({h: early.loc[both, h].cov(late.loc[both, h]) for h in values}).clip(lower=TINY)
    streak = 2 * (between - lasting).clip(lower=0)  # `between` averages two halves, each with its own streak
    return HabitModel(average, lasting, streak, within.clip(lower=TINY))


def score_calls(model: HabitModel, values: pd.DataFrame, puuid: pd.Series, peers: Callable[[str], pd.DataFrame],
                games: int = MIN_GAMES) -> pd.DataFrame:
    """Call every habit from a player's first `games` and check it against the later ones, then the other way round.

    `peers` gives the averages of the other players of someone's server and rank. Half of them say what is
    usual for the call and the other half for the check: one shared group would push both the same way and
    make the calls look better than they are. `expected` is how often a correct model would match: the games
    it is checked against are noisy too.
    """
    out = []
    for player, own in values.groupby(puuid):
        others = len(own) - games
        if others < MIN_OTHERS:
            continue
        usual = peers(player).sort_index()  # IDs are random, so every second one is a random half
        callers, judges = usual[::2], usual[1::2]
        for used, checked in ((own.iloc[:games], own.iloc[games:]), (own.iloc[-games:], own.iloc[:-games])):
            call = model.compare(used, callers)
            noise = np.sqrt(call["error"] ** 2 + model.streak + model.game / others + judges.var() / len(judges))
            out.append(pd.DataFrame({
                "puuid": player, "habit": call.index, "sure": norm.cdf((call["gap"] / call["error"]).abs()),
                "expected": norm.cdf(call["gap"].abs() / noise), "higher": (call["gap"] > 0).to_numpy(),
                "higher_elsewhere": (checked.mean() > judges.mean()).to_numpy()}))
    calls = pd.concat(out, ignore_index=True)
    calls["right"] = calls["higher"] == calls["higher_elsewhere"]
    return calls
