"""A board as countable parts: units, stars, items, traits and totals."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
import scipy.sparse as sp

from .boards import Boards

MIN_SEEN = 25     # rarer parts are ignored: too few to learn from
MIN_PAIRS = 40    # the same for one item on one unit


@dataclass(frozen=True)
class Vocabulary:
    """The parts a model knows, fixed when it was trained. Unknown parts are skipped."""

    parts: pd.DataFrame  # index: part name; column: scale

    def matrix(self, boards: Boards) -> sp.csr_matrix:
        found = board_parts(boards)
        names = found["part"].cat
        column = self.parts.index.get_indexer(names.categories)[names.codes]
        known = column >= 0
        values = found["value"].to_numpy(float)[known] / self.parts["scale"].to_numpy()[column[known]]
        return sp.csr_matrix((values, (found["board"].to_numpy()[known], column[known])),
                             shape=(len(boards), len(self.parts)))


def build_vocabulary(boards: Boards, rows: np.ndarray) -> Vocabulary:
    """The parts that turn up often enough on the boards in `rows`."""
    found = board_parts(boards)
    found = found[found["board"].isin(rows)]
    by_part = found.groupby("part", observed=True).agg(min_seen=("min_seen", "first"), seen=("board", "size"),
                                                       spread=("value", "std"))
    by_part = by_part[by_part["seen"] >= by_part["min_seen"]]
    by_part.index = by_part.index.astype(str)
    # Totals run into the tens while everything else is 0 or 1, so only totals are scaled.
    scale = by_part["spread"].where(by_part.index.str.startswith("total "), 1.0).replace(0, 1.0).fillna(1.0)
    return Vocabulary(pd.DataFrame({"scale": scale}))


@lru_cache(maxsize=2)  # every fold of a test needs the same table
def board_parts(boards: Boards) -> pd.DataFrame:
    """Long table: board, part, value, and how often a part must turn up to be used."""
    units, traits = boards.units, boards.traits
    items = boards.items.merge(units[["board", "unit_index", "unit"]], on=["board", "unit_index"])
    body = "cost " + units["cost"].astype(str) + " at " + units["stars"].astype(str) + " stars"
    upgraded, one_star = units[units["stars"] >= 2], units[units["stars"] == 1]
    tables = [
        _parts(units["board"], body),
        _parts(units["board"], units["unit"]),
        _parts(units["board"], "items on " + body, units["items"]),
        _parts(items["board"], items["item"]),
        _parts(items["board"], items["item"] + " on " + items["unit"], min_seen=MIN_PAIRS),
        _parts(traits["board"], traits["trait"] + " tier " + traits["tier"].astype(str)),
        _total("upgraded units", upgraded.groupby("board").size()),
        _total("items", units.groupby("board")["items"].sum()),
        _total("items on one-stars", one_star.groupby("board")["items"].sum()),
        _total("active traits", traits.groupby("board").size()),
        _total("units", units.groupby("board").size()),
        _total("level", boards.players["level"]),
    ]
    return pd.concat(tables, ignore_index=True).astype({"part": "category"})


def _parts(board, part, value=1.0, min_seen: int = MIN_SEEN) -> pd.DataFrame:
    return pd.DataFrame({"board": board, "part": part, "value": value, "min_seen": min_seen})


def _total(name: str, value: pd.Series) -> pd.DataFrame:
    return _parts(value.index, f"total {name}", value.to_numpy())
