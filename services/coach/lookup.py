"""Riot name -> rank and recent ranked games, ready to be measured."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable

from services.analytics import Boards, load_boards
from services.data.database import TftDatabase, utc_now
from services.data.normalizer import normalize_match
from services.data.parser import parse_match
from services.data.schema import SCHEMA_VERSION
from services.data.validator import INVALID, validate_match
from services.riot import (AccountService, LeagueService, MatchArchive, MatchService, RiotClient, RiotConfig,
                           RiotError, RiotNotFound, RiotUnauthorized, parse_riot_id)
from services.riot.collector import RANK_GROUPS
from services.riot.endpoints.league import format_rank
from services.riot.routing import PLATFORM_TO_REGION

SERVERS = {"NA1": "North America", "EUW1": "Europe West", "KR": "Korea"}  # where the study has players to compare with
MAX_GAMES = 60


class LookupFailed(Exception):
    """The message is written for the person who typed the name."""


@dataclass(frozen=True)
class Player:
    puuid: str
    name: str
    rank: str        # as Riot shows it
    group: str       # the study's rank group; "" when unranked
    boards: Boards


def find_player(config: RiotConfig, archive: MatchArchive, riot_id: str, server_name: str, *, tft_set: int,
                since: int, on_progress: Callable[[int, int], None] = lambda done, total: None) -> Player:
    """`since` is the start of the set in epoch seconds. Games are kept in `archive`, so a second look is quick."""
    if server_name not in SERVERS:
        raise LookupFailed(f"Pick one of {', '.join(SERVERS.values())}.")
    platform = server_name.lower()
    client = RiotClient(replace(config, platform=platform, region=PLATFORM_TO_REGION[platform]))
    try:
        name, tag = parse_riot_id(riot_id)
    except ValueError:
        raise LookupFailed("Write the name with its tag, like Name#NA1.") from None
    try:
        account = AccountService(client).by_riot_id(name, tag)
        entry = LeagueService(client).ranked_entry(account["puuid"])
        listed = MatchService(client).ids_by_puuid(account["puuid"], count=MAX_GAMES, start_time=since)
        with TftDatabase(":memory:") as db:
            for i, match_id in enumerate(listed, 1):
                _add(db, _match(client, archive, match_id), match_id)
                on_progress(i, len(listed))
            boards = load_boards(db.con, tft_set)
    except RiotNotFound:
        raise LookupFailed(f"Riot has no player called {name}#{tag}.") from None
    except RiotUnauthorized:
        raise LookupFailed("Riot did not accept the key. It has probably expired: renew it, then try again.") from None
    except RiotError:
        raise LookupFailed("Riot did not answer. Try again in a minute.") from None
    tier = (entry or {}).get("tier", "").lower()
    group = next((g for g, tiers in RANK_GROUPS.items() if tier in tiers), "")
    return Player(account["puuid"], f"{account['gameName']}#{account['tagLine']}", format_rank(entry), group, boards)


def _match(client: RiotClient, archive: MatchArchive, match_id: str) -> bytes:
    if not archive.has(match_id):
        archive.save(match_id, MatchService(client).get_response(match_id).body, {})
    return archive.raw.load_bytes(match_id)


def _add(db: TftDatabase, body: bytes, match_id: str) -> None:
    match = parse_match(body)
    if validate_match(match, expected_match_id=match_id).status == INVALID:
        return
    now = utc_now()
    db.write_match(normalize_match(match, source_file=match_id, ingested_at=now),
                   {"match_id": match_id, "raw_sha256": match.raw_sha256, "source_file": match_id, "status": "inserted",
                    "schema_version": SCHEMA_VERSION, "processed_at": now, "warnings": None, "error": None})
