"""Riot name -> rank and one short row per ranked game, ready to be measured."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from services.riot import (AccountService, LeagueService, MatchService, RiotClient, RiotConfig, RiotError, RiotNotFound,
                           RiotUnauthorized, parse_riot_id)
from services.riot.collector import RANK_GROUPS
from services.riot.endpoints.league import format_rank
from services.riot.raw_store import atomic_write
from services.riot.routing import PLATFORM_TO_REGION

from .report import game_row

SERVERS = {"NA1": "North America", "EUW1": "Europe West", "KR": "Korea"}  # where the study has players to compare with
MAX_GAMES = 60


class LookupFailed(Exception):
    """The message is written for the person who typed the name."""


@dataclass(frozen=True)
class Player:
    name: str
    rank: str        # as Riot shows it
    group: str       # the study's rank group; "" when unranked
    games: dict[str, list | None]


def find_player(config: RiotConfig, folder: Path, riot_id: str, server: str, *, tft_set: int, since: int,
                on_progress: Callable[[int, int], None] = lambda done, total: None) -> Player:
    """`since` is the start of the set in epoch seconds. `folder` keeps the rows, so a second look is quick."""
    if server not in SERVERS:
        raise LookupFailed(f"Pick one of {', '.join(SERVERS.values())}.")
    platform = server.lower()
    client = RiotClient(replace(config, platform=platform, region=PLATFORM_TO_REGION[platform]))
    matches = MatchService(client)
    try:
        name, tag = parse_riot_id(riot_id)
    except ValueError:
        raise LookupFailed("Write the name with its tag, like Name#NA1.") from None
    try:
        account = AccountService(client).by_riot_id(name, tag)
        puuid = account["puuid"]
        entry = LeagueService(client).ranked_entry(puuid)
        listed = matches.ids_by_puuid(puuid, count=MAX_GAMES, start_time=since)
        games = _games(matches, folder / f"{puuid}.json", puuid, listed, tft_set, on_progress)
    except RiotNotFound:
        raise LookupFailed(f"Riot has no player called {name}#{tag}.") from None
    except RiotUnauthorized:
        raise LookupFailed("Riot did not accept the key. It has probably expired: renew it, then try again.") from None
    except RiotError:
        raise LookupFailed("Riot did not answer. Try again in a minute.") from None
    tier = (entry or {}).get("tier", "").lower()
    group = next((g for g, tiers in RANK_GROUPS.items() if tier in tiers), "")
    return Player(f"{account['gameName']}#{account['tagLine']}", format_rank(entry), group, games)


def _games(matches: MatchService, kept: Path, puuid: str, listed: list[str], tft_set: int, on_progress) -> dict:
    rows = json.loads(kept.read_bytes()) if kept.is_file() else {}
    unseen = set(listed) - rows.keys()
    try:
        for i, match_id in enumerate(listed, 1):
            if match_id in unseen:
                rows[match_id] = game_row(_match(matches, match_id), puuid, tft_set)
            on_progress(i, len(listed))
    finally:
        if unseen:
            atomic_write(kept, json.dumps(rows, separators=(",", ":")).encode())
    return {match_id: rows[match_id] for match_id in listed}


def _match(matches: MatchService, match_id: str) -> dict:
    try:
        return matches.get(match_id)
    except RiotNotFound:  # Riot lists a few matches it no longer has
        return {}
