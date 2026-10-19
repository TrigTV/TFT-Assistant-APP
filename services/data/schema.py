"""Schema version 1 of the processed TFT database.

This module is the single definition of every table: database.py creates the
tables from it, and normalizer.py produces rows whose keys are these column
names. Bump SCHEMA_VERSION whenever a table's meaning changes, so data built
under different representations is never silently mixed.

Participants are keyed by (match_id, participant_index), their position in
Riot's info.participants list, not by PUUID: normal games filled with bots
give every bot the PUUID "BOT", so a PUUID is not unique within a match.

Canonical tables: item rows live only in unit_items, augment rows only in
augments. There are no convenience item_1/item_2/item_3 columns to drift.
"""

from __future__ import annotations

from dataclasses import dataclass

SCHEMA_VERSION = 1
SOURCE = "riot tft-match-v1 raw archive"

BOT_PUUID = "BOT"
QUEUE_NAMES = {1090: "normal", 1100: "ranked", 1130: "hyper roll", 1160: "double up"}
STANDARD_PARTICIPANTS = 8


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[tuple[str, str], ...]   # (name, DuckDB type)
    primary_key: tuple[str, ...]

    @property
    def column_names(self) -> list[str]:
        return [c for c, _ in self.columns]

    def create_sql(self) -> str:
        cols = [f"{name} {ctype}" for name, ctype in self.columns]
        cols.append(f"PRIMARY KEY ({', '.join(self.primary_key)})")
        return f"CREATE TABLE IF NOT EXISTS {self.name} (\n    " + ",\n    ".join(cols) + "\n)"


DATASET_INFO = Table("dataset_info", (
    ("id", "INTEGER NOT NULL"),              # always 1: a single-row table
    ("schema_version", "INTEGER NOT NULL"),
    ("created_at", "TIMESTAMP NOT NULL"),
    ("last_updated_at", "TIMESTAMP NOT NULL"),
    ("source", "VARCHAR NOT NULL"),
), ("id",))

MATCHES = Table("matches", (
    ("match_id", "VARCHAR NOT NULL"),
    ("data_version", "VARCHAR"),
    ("game_id", "BIGINT"),
    ("game_version", "VARCHAR"),
    ("patch", "VARCHAR"),                    # null when game_version carries no patch number
    ("queue_id", "INTEGER"),
    ("tft_set_number", "INTEGER"),
    ("tft_set_core_name", "VARCHAR"),
    ("tft_game_type", "VARCHAR"),
    ("map_id", "INTEGER"),
    ("end_of_game_result", "VARCHAR"),
    ("game_creation", "TIMESTAMP"),          # UTC
    ("game_datetime", "TIMESTAMP NOT NULL"), # UTC, when the game ended
    ("game_length", "DOUBLE"),               # seconds
    ("participant_count", "INTEGER NOT NULL"),
    ("source_file", "VARCHAR NOT NULL"),
    ("raw_sha256", "VARCHAR NOT NULL"),
    ("ingested_at", "TIMESTAMP NOT NULL"),
    ("schema_version", "INTEGER NOT NULL"),
), ("match_id",))

PARTICIPANTS = Table("participants", (
    ("match_id", "VARCHAR NOT NULL"),
    ("participant_index", "INTEGER NOT NULL"),
    ("puuid", "VARCHAR NOT NULL"),
    ("is_bot", "BOOLEAN NOT NULL"),
    ("placement", "INTEGER NOT NULL"),
    ("win", "BOOLEAN"),
    ("level", "INTEGER"),
    ("last_round", "INTEGER"),
    ("gold_left", "INTEGER"),
    ("players_eliminated", "INTEGER"),
    ("total_damage_to_players", "INTEGER"),
    ("time_eliminated", "DOUBLE"),           # seconds
    ("companion_id", "VARCHAR"),             # companion.content_ID
    ("companion_item_id", "INTEGER"),
    ("companion_skin_id", "INTEGER"),
), ("match_id", "participant_index"))

UNITS = Table("units", (
    ("match_id", "VARCHAR NOT NULL"),
    ("participant_index", "INTEGER NOT NULL"),
    ("unit_index", "INTEGER NOT NULL"),      # position on Riot's units list, from 0
    ("character_id", "VARCHAR NOT NULL"),    # Riot's identifier, never a display name
    ("rarity", "INTEGER"),
    ("tier", "INTEGER"),                     # star level
    ("item_count", "INTEGER NOT NULL"),
), ("match_id", "participant_index", "unit_index"))

UNIT_ITEMS = Table("unit_items", (
    ("match_id", "VARCHAR NOT NULL"),
    ("participant_index", "INTEGER NOT NULL"),
    ("unit_index", "INTEGER NOT NULL"),
    ("item_slot", "INTEGER NOT NULL"),       # from 1
    ("item_id", "VARCHAR NOT NULL"),         # Riot's itemNames entry
), ("match_id", "participant_index", "unit_index", "item_slot"))

TRAITS = Table("traits", (
    ("match_id", "VARCHAR NOT NULL"),
    ("participant_index", "INTEGER NOT NULL"),
    ("trait_name", "VARCHAR NOT NULL"),
    ("num_units", "INTEGER"),
    ("style", "INTEGER"),                    # 0 = inactive; kept, not filtered
    ("tier_current", "INTEGER"),
    ("tier_total", "INTEGER"),
), ("match_id", "participant_index", "trait_name"))

AUGMENTS = Table("augments", (
    ("match_id", "VARCHAR NOT NULL"),
    ("participant_index", "INTEGER NOT NULL"),
    ("augment_slot", "INTEGER NOT NULL"),    # from 1
    ("augment_id", "VARCHAR NOT NULL"),
), ("match_id", "participant_index", "augment_slot"))

INGESTION_LOG = Table("ingestion_log", (
    ("match_id", "VARCHAR NOT NULL"),
    ("raw_sha256", "VARCHAR NOT NULL"),
    ("source_file", "VARCHAR NOT NULL"),
    ("schema_version", "INTEGER NOT NULL"),
    ("processed_at", "TIMESTAMP NOT NULL"),
    ("status", "VARCHAR NOT NULL"),          # inserted | invalid | failed
    ("warnings", "VARCHAR"),                 # JSON list of {code, message}
    ("error", "VARCHAR"),
), ("match_id",))

# --- Patch knowledge (docs/PATCH_KNOWLEDGE.md) -------------------------------------
# Derived tables: services/patches/build.py replaces their contents on every run
# from data/patch_calendar.csv and the CommunityDragon files in storage/raw/cdragon/.
# They never change what the match tables above mean.

PATCHES = Table("patches", (
    ("patch", "VARCHAR NOT NULL"),           # TFT patch-notes label, e.g. "18.4"
    ("client_version", "VARCHAR NOT NULL"),  # CommunityDragon folder, e.g. "16.20"
    ("released_on", "DATE NOT NULL"),        # Pacific date it went live
    ("starts_utc", "TIMESTAMP NOT NULL"),
    ("source", "VARCHAR NOT NULL"),
    ("drop_evidence", "VARCHAR"),
    ("label_confidence", "VARCHAR NOT NULL"),
    ("cdragon_sha256", "VARCHAR"),           # null when the patch's file isn't downloaded
), ("patch",))

MATCH_PATCH = Table("match_patch", (
    ("match_id", "VARCHAR NOT NULL"),
    ("patch", "VARCHAR"),                    # inferred from game_creation; matches.patch stays Riot's value
    ("confidence", "VARCHAR NOT NULL"),      # normal | boundary | none
    ("reason", "VARCHAR"),                   # why patch is null
), ("match_id",))

REF_UNITS = Table("ref_units", (
    ("patch", "VARCHAR NOT NULL"),
    ("character_id", "VARCHAR NOT NULL"),
    ("name", "VARCHAR NOT NULL"),
    ("cost", "INTEGER"),
    ("traits", "VARCHAR"),                   # JSON list of trait display names
    ("name_source_patch", "VARCHAR NOT NULL"),  # differs from patch when filled from a later file
), ("patch", "character_id"))

REF_ITEMS = Table("ref_items", (
    ("patch", "VARCHAR NOT NULL"),
    ("item_id", "VARCHAR NOT NULL"),
    ("name", "VARCHAR NOT NULL"),
    ("name_source_patch", "VARCHAR NOT NULL"),
), ("patch", "item_id"))

REF_TRAITS = Table("ref_traits", (
    ("patch", "VARCHAR NOT NULL"),
    ("trait_name", "VARCHAR NOT NULL"),
    ("name", "VARCHAR NOT NULL"),
    ("breakpoints", "VARCHAR"),              # JSON list of unit counts
    ("name_source_patch", "VARCHAR NOT NULL"),
), ("patch", "trait_name"))

PATCH_TABLES = (PATCHES, MATCH_PATCH, REF_UNITS, REF_ITEMS, REF_TRAITS)

# Tables filled from a match, parent first.
MATCH_TABLES = (MATCHES, PARTICIPANTS, UNITS, UNIT_ITEMS, TRAITS, AUGMENTS)
ALL_TABLES = (DATASET_INFO, *MATCH_TABLES, INGESTION_LOG, *PATCH_TABLES)
TABLES = {t.name: t for t in ALL_TABLES}
