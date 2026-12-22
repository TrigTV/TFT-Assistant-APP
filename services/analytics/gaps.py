"""Which habits separate high ranks from low ranks, and is it more than chance?

Every sampled player counts once, as the average of their games, so a player with many
games is not many pieces of evidence. All eight boards of a game count: a player on
the way up wins more than most, and winning boards look better whoever holds them.

Chance is measured by shuffling who is high and who is low, within each server, and
asking how often the biggest gap among all the habits is as large as the one seen.
That accounts for testing many habits.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

LOW, HIGH = ("gold", "platinum"), ("master", "top")
SHUFFLES = 9999
DRAWS = 2000
WIDE = 2.58       # errors either side of a gap: a 99% range, because strong players turn up in many of the games
LUCK = 0.001      # a claim needs a smaller chance of luck than this
MOST = 200 / 3    # % of the way from Gold to the top that Diamond must surely have covered

# Written down before any of the players they are tested on were scored: +1 means high ranks have more.
CLAIMS = {"traits": 1, "items": 1, "two-star 4-costs": 1, "two-star 5-costs": 1, "level": 1,
          "items on one-stars": -1, "three-star units": -1, "50+ gold": -1, "loose component": -1}


def rank_gaps(averages: pd.DataFrame, high: pd.Series, group: pd.Series, shuffles: int = SHUFFLES) -> pd.DataFrame:
    """One row per habit: both averages, the gap, its 99% range and the chance of a gap this big by luck.

    `averages` has one row per sampled player; `high` says who is high-ranked and `group` which
    server they play on. Each server counts the same.
    """
    values, high, group = averages.to_numpy(float), high.to_numpy(bool), group.to_numpy()
    gap, error, low_mean, high_mean = _compare(values, high, group)
    rng, biggest = np.random.default_rng(0), np.empty(shuffles)
    for i in range(shuffles):
        shuffled = high.copy()
        for g in np.unique(group):
            shuffled[group == g] = rng.permutation(high[group == g])
        luck, luck_error, *_ = _compare(values, shuffled, group)
        biggest[i] = np.max(np.abs(luck / luck_error))
    size = np.abs(gap / error)
    by_luck = (1 + (biggest[:, None] >= size).sum(axis=0)) / (shuffles + 1)
    return pd.DataFrame({"low": low_mean, "high": high_mean, "gap": gap, "from": gap - WIDE * error,
                         "to": gap + WIDE * error, "by_luck": by_luck}, index=averages.columns)


def _compare(values, high, group):
    lows, highs, errors = [], [], []
    for g in np.unique(group):
        a, b = values[(group == g) & ~high], values[(group == g) & high]
        lows.append(a.mean(axis=0))
        highs.append(b.mean(axis=0))
        errors.append(a.var(axis=0, ddof=1) / len(a) + b.var(axis=0, ddof=1) / len(b))
    low, up = np.mean(lows, axis=0), np.mean(highs, axis=0)
    return up - low, np.sqrt(np.maximum(np.sum(errors, axis=0), 1e-12)) / len(errors), low, up


def judge(averages: pd.DataFrame, fair_averages: pd.DataFrame, high: pd.Series, group: pd.Series) -> pd.DataFrame:
    """`rank_gaps` for every claim, with a verdict.

    "holds" needs all three: luck ruled out across the servers together, the claimed direction
    beyond the 99% range on each server alone, and luck ruled out again with the server, the day
    and the length of the game taken out (`fair_averages`).
    """
    out, fair = rank_gaps(averages, high, group), rank_gaps(fair_averages, high, group)
    alone = [rank_gaps(averages[group == g], high[group == g], group[group == g]) for g in sorted(group.unique())]
    for habit, sign in CLAIMS.items():
        everywhere = all(sign * a.loc[habit, "gap"] > 0 and a.loc[habit, "from"] * a.loc[habit, "to"] > 0 for a in alone)
        sure = all(t.loc[habit, "by_luck"] < LUCK and sign * t.loc[habit, "gap"] > 0 for t in (out, fair))
        out.loc[habit, "verdict"] = "holds" if sure and everywhere else "holds overall only" if sure else "not shown"
    out["fair_gap"] = fair["gap"]
    for g, a in zip(sorted(group.unique()), alone):
        out[f"gap {g}"] = a["gap"]
    return out


def covered_by_diamond(averages: pd.DataFrame, rank: pd.Series, group: pd.Series) -> dict:
    """How much of the way from Gold to the top (Grandmaster and Challenger) Diamond has come, in %.

    The average over all habits, each server counting the same, with a 99% range from redrawing
    players within each server and rank.
    """
    values, rng = averages.to_numpy(float), np.random.default_rng(0)
    cells = {r: [np.flatnonzero(((group == g) & (rank == r)).to_numpy()) for g in group.unique()]
             for r in ("gold", "diamond", "top")}

    def share(pick) -> np.ndarray:
        gold, diamond, top = (np.mean([values[pick(rows)].mean(axis=0) for rows in cells[r]], axis=0) for r in cells)
        return 100 * (diamond - gold) / (top - gold)

    each = share(lambda rows: rows)
    drawn = [share(lambda rows: rng.choice(rows, len(rows))).mean() for _ in range(DRAWS)]
    low, high = np.quantile(drawn, [.005, .995])
    return {"covered": each.mean(), "low": low, "high": high, "holds": bool(low > MOST),
            "each": dict(zip(averages.columns, each))}
