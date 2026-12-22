# The match database

How the raw archive becomes a DuckDB database, and what each table holds.

## Building it

```
python scripts/build_database.py --limit 20    # small first run
python scripts/build_database.py               # everything not processed yet
python scripts/validate_database.py            # integrity checks + report; exit 0 = PASS
```

`build_database.py` reads `storage/raw/riot/matches/` and, for each raw file
not yet processed, runs parse -> validate -> normalize -> insert. It writes
`storage/processed/tft.duckdb`, then exports every match table to
`storage/processed/parquet/<table>.parquet`.

Raw files are only ever read. Each match is inserted in one transaction
together with its `ingestion_log` row, so a match is either complete in the
database or absent. A file already logged with the same SHA-256 and schema
version is skipped. That makes it safe to run again after a stop, and after
collecting more matches it processes only the new files. `--rebuild` deletes
the database and rebuilds it from the raw archive.

Schema version 1 (`services/data/schema.py`, stored in `dataset_info`):

| Table | One row per | Key |
|---|---|---|
| `matches` | match | `match_id` |
| `participants` | player in a match | `match_id, participant_index` |
| `units` | unit on a player's final board | `+ unit_index` |
| `unit_items` | item on a unit (canonical; no item_1..3 columns) | `+ unit_index, item_slot` |
| `traits` | trait Riot lists for a player, inactive ones included | `+ trait_name` |
| `augments` | augment a player picked | `+ augment_slot` |
| `ingestion_log` | raw file processed (`inserted`, `invalid` or `failed`) | `match_id` |

Participants are keyed by their position in Riot's list, not by PUUID. Normal
games with bots give every bot the PUUID `BOT`; those rows have
`is_bot = true`. Riot's identifiers (`character_id`, item and trait names)
are stored as given. Display names come from the patch
tables ([PATCH_KNOWLEDGE.md](PATCH_KNOWLEDGE.md)).

Validation sorts problems into two levels:
- **INVALID** (kept out of the database, reason logged): unparseable JSON, a
  match ID that doesn't match its filename, a checksum that differs from the
  collector's record, no participants, a duplicate non-bot PUUID, a placement
  out of range, or wrong types.
- **WARNING** (inserted and logged): an unknown queue, a lobby that isn't 8
  players, bots, a shared placement, or fields Riot added that we don't
  normalize. Those fields stay available in the raw JSON.

Collection checksums are read from `match_meta/` (current collector) or
`manifest.jsonl` (archives collected before it).

Changing what any table means requires `SCHEMA_VERSION = 2` and a rebuild. A
database built under another version refuses to open.
