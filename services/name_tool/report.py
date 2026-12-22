"""A player's habits next to their own rank and the top ranks, saying only what their games can support."""

from __future__ import annotations

import json
from math import sqrt
from pathlib import Path
from statistics import NormalDist, fmean

RANKED = 1100
DAY = 86_400_000  # milliseconds


def load_reference() -> dict:
    """What the study learned. Every list in it has one value per habit, in the order of `habits`."""
    return json.loads(Path(__file__).with_name("reference.json").read_text(encoding="utf-8"))


def game_row(match: dict, puuid: str, tft_set: int) -> list | None:
    """The day, the player's last round and the count for each habit, or None if the game doesn't count."""
    try:
        info = match["info"]
        queue = info.get("queue_id", info.get("queueId"))
        if (queue, info["tft_set_number"], len(info["participants"])) != (RANKED, tft_set, 8):
            return None
        board = next(p for p in info["participants"] if p["puuid"] == puuid)
        # Riot counts costs from 0
        units = [(u["rarity"] + 1, u["tier"], u.get("itemNames", [])) for u in board["units"]]
        items = [item for *_, held in units for item in held]
        loose = sum("Component" in item for item in items)
        return [
            info["gameCreation"] // DAY,
            board["last_round"],
            sum(t["tier_current"] > 0 and t["num_units"] >= 2 for t in board["traits"]),
            len(items) - loose,
            sum(cost == 4 and stars >= 2 for cost, stars, _ in units),
            sum(cost == 5 and stars >= 2 for cost, stars, _ in units),
            sum(len(held) for _, stars, held in units if stars == 1),
            board["level"],
            sum(stars >= 3 for _, stars, _ in units),
            100 * (board["gold_left"] >= 50),
            100 * (loose > 0),
        ]
    except (KeyError, TypeError, StopIteration):  # not a match we can read
        return None


def player_report(reference: dict, games: dict[str, list | None], server: str, rank: str) -> dict:
    """Every habit with the player's average, what is usual in games like theirs, and a verdict or None.

    `games` maps match IDs to `game_row`. A verdict needs `min_games` games and a chance of at least `sure`.
    `closer` says whether the player leans the way the top ranks do; it is None where the ranks were not
    shown to differ.
    """
    rows = [row for match_id, row in games.items() if row and match_id.startswith(f"{server}_")]
    peers, top = reference["ranks"].get(f"{server} {rank}"), reference["top"][server]
    out = {"games": len(rows), "peers": peers["players"] if peers else 0, "enough": len(rows) >= reference["min_games"],
           "habits": []}
    if not rows or not peers:
        return out
    days, last_rounds, *counts = zip(*rows)
    owed = [_setting(reference, server, day, last_round) for day, last_round in zip(days, last_rounds)]
    for h, (habit, words) in enumerate(reference["habits"].items()):
        you = fmean(counts[h])
        setting = fmean(effects[h] for effects in owed)
        usual = setting + peers["mean"][h]
        lasting = reference["lasting"][h]
        noise = reference["streak"][h] + reference["game"][h] / len(rows) + peers["variance"][h] / peers["players"]
        trust = lasting / (lasting + noise)
        higher = NormalDist().cdf(trust * (you - usual) / sqrt(lasting * (1 - trust)))
        sure = max(higher, 1 - higher)
        verdict = closer = None
        if out["enough"] and sure >= reference["sure"]:
            verdict = "higher" if higher > .5 else "lower"
            if reference["top_ranks_are"][h]:
                closer = verdict == reference["top_ranks_are"][h]
        out["habits"].append({
            "habit": habit, "words": words, "you": you, "usual": usual, "top": setting + top["mean"][h],
            "verdict": verdict, "sure": sure, "closer": closer})
    return out


def _setting(reference: dict, server: str, day: int, last_round: int) -> list[float]:
    """What each habit owes to the server, the day and surviving this long."""
    return [sum(effects) for effects in zip(reference["server"][server], _nearest(reference["day"], day),
                                            _nearest(reference["round"], last_round))]


def _nearest(table: list, value: int) -> list[float]:
    """The effects of the closest day or round. A tie goes to the later one, as it does in the tested version."""
    return min(table, key=lambda entry: (abs(entry[0] - value), -entry[0]))[1]
