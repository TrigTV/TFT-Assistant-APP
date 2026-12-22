"""How strong a final board is, learned from fights between boards of the same round.

The last two players fight each other, almost always in the same round, so neither
had longer to build. Which board wins is a true 50/50 question.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import scipy.sparse as sp
from sklearn.linear_model import LogisticRegression

from .boards import Boards
from .features import Vocabulary, build_vocabulary

CAUTION = 0.03        # regularisation: smaller trusts single parts less
OTHER_PAIR = 0.3      # weight of same-round pairs who did not have to fight each other


@dataclass(frozen=True)
class StrengthModel:
    vocabulary: Vocabulary
    weights: np.ndarray

    def score(self, boards: Boards) -> np.ndarray:
        return self.vocabulary.matrix(boards) @ self.weights

    @staticmethod
    def chance(score: np.ndarray, other: np.ndarray) -> np.ndarray:
        """Chance that the first board beats the second."""
        return 1 / (1 + np.exp(other - score))


def same_round_pairs(players: pd.DataFrame, rows: np.ndarray) -> pd.DataFrame:
    """Pairs from one lobby who went out in the same round; `better` placed higher."""
    p = players.loc[rows, ["match_id", "placement", "last_round"]].rename_axis("board").reset_index()
    pairs = p.merge(p, on=["match_id", "last_round"], suffixes=("", "_worse"))
    pairs = pairs[pairs["placement"] < pairs["placement_worse"]]
    return pd.DataFrame({"match_id": pairs["match_id"], "better": pairs["board"], "worse": pairs["board_worse"],
                         "final": (pairs["placement"] == 1) & (pairs["placement_worse"] == 2)})


def final_fights(players: pd.DataFrame, rows: np.ndarray) -> pd.DataFrame:
    pairs = same_round_pairs(players, rows)
    return pairs[pairs["final"]]


def fit_strength(boards: Boards, rows: np.ndarray) -> StrengthModel:
    vocabulary = build_vocabulary(boards, rows)
    parts, pairs = vocabulary.matrix(boards), same_round_pairs(boards.players, rows)
    difference = parts[pairs["better"].to_numpy()] - parts[pairs["worse"].to_numpy()]
    weight = np.where(pairs["final"], 1.0, OTHER_PAIR)
    # Each pair is used both ways round, so the order of the two boards carries no information.
    fit = LogisticRegression(C=CAUTION, fit_intercept=False, max_iter=300, solver="liblinear").fit(
        sp.vstack([difference, -difference]), np.repeat([1, 0], len(pairs)), sample_weight=np.tile(weight, 2))
    return StrengthModel(vocabulary, fit.coef_[0])
