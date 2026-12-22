"""Final boards of ranked eight-player games, with everything that was on them."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

RANKED = 1100

_GAMES = """
WITH games AS (
    SELECT match_id, game_creation FROM matches
    WHERE queue_id = $queue AND tft_set_number = $set AND participant_count = 8),
boards AS (
    SELECT p.*, g.game_creation, row_number() OVER (ORDER BY g.game_creation, p.match_id, p.participant_index) - 1 AS board
    FROM participants p JOIN games g USING (match_id)
    WHERE NOT p.is_bot)
"""
_TABLES = {
    "players": "SELECT board, match_id, puuid, placement, last_round, level, gold_left, game_creation FROM boards ORDER BY board",
    "units": """SELECT board, unit_index, character_id AS unit, rarity AS cost, least(tier, 3) AS stars, item_count AS items
                FROM units JOIN boards USING (match_id, participant_index)""",
    "items": """SELECT board, unit_index, item_id AS item
                FROM unit_items JOIN boards USING (match_id, participant_index)""",
    "traits": """SELECT board, trait_name AS trait, tier_current AS tier, num_units AS units
                 FROM traits JOIN boards USING (match_id, participant_index) WHERE tier_current > 0""",
}


@dataclass(frozen=True, eq=False)
class Boards:
    """`players` has one row per board, oldest first; row number = `board` in the other tables."""

    players: pd.DataFrame
    units: pd.DataFrame
    items: pd.DataFrame
    traits: pd.DataFrame

    def __len__(self) -> int:
        return len(self.players)


def load_boards(con, tft_set: int) -> Boards:
    values = {"queue": RANKED, "set": tft_set}
    return Boards(**{name: con.execute(_GAMES + sql, values).df() for name, sql in _TABLES.items()})
