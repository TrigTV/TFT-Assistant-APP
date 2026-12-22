"""Made-up lobbies for testing what the models learn from boards."""

from __future__ import annotations

import numpy as np
import pandas as pd

from services.analytics import Boards


def lobbies(games: int) -> Boards:
    """Every board has one unit with four items. The winner's has three stars and the runner-up's one."""
    place = np.tile(np.arange(1, 9), games)
    board = np.arange(len(place))
    holder = np.repeat(board, 4)
    return Boards(
        pd.DataFrame({"match_id": np.repeat([f"NA1_{g}" for g in range(games)], 8), "placement": place,
                      "last_round": np.where(place <= 2, 33, 33 - place), "level": 8}),
        pd.DataFrame({"board": board, "unit_index": 0, "unit": "Unit", "cost": 1,
                      "stars": np.select([place == 1, place == 2], [3, 1], 2), "items": 4}),
        pd.DataFrame({"board": holder, "unit_index": 0,
                      "item": np.random.default_rng(0).choice(["Sword", "Bow"], len(holder))}),
        pd.DataFrame({"board": board, "trait": "Trait", "tier": 1, "units": 2}))
