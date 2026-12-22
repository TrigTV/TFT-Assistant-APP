# TFT Match Data Pipeline

Collects Teamfight Tactics matches from Riot's API, keeps every raw response, and
turns them into a checked DuckDB database that is ready to analyze.

This is a command-line pipeline in Python. There is no app or web page yet.

```
Riot API  ->  client with retries  ->  raw JSON archive  ->  validate  ->  DuckDB + Parquet
              and rate limits          (never edited)                          |
                                       patch dates and display names  ---------+
```

## What it handles

- **Stopping halfway.** Ctrl+C, a crash or an expired key loses nothing. The same
  command picks up where it stopped, and no match is downloaded twice.
- **Bad data.** A broken or altered file never reaches the tables. It is logged
  with the reason, and smaller oddities are loaded with a warning.
- **Half-written matches.** Each match loads in one transaction, so it is either
  complete or absent. The whole database can be rebuilt from the raw files.
- **Missing patch numbers.** Riot's Set 18 match data does not say which patch was
  played. The pipeline works it out from the match date and marks how sure it is.

On 22 December 2026 my local database held 3,547 matches, 28,201 player results
and 236,586 units. The match data itself is not in this repository.

## Try it

You need Python 3.10 or newer and a free key from the
[Riot developer portal](https://developer.riotgames.com). Development keys expire
every 24 hours.

```
python -m pip install -r requirements.txt
cp .env.example .env                                  # then set RIOT_API_KEY

python scripts/riot_smoke_test.py "GameName#TAG"      # is the key working?
python scripts/collect_high_elo.py --players 5 --matches-per-player 5
python scripts/build_database.py
python scripts/validate_database.py                   # exit code 0 = passed

python scripts/fetch_patch_data.py                    # patch names, about 24 MB each
python scripts/build_patch_tables.py
```

## Tests

```
python -m unittest discover -s tests -t .
```

107 tests, no key or connection needed. They run the real client against made-up
Riot responses, and build real DuckDB files in temporary folders.

## Where things are

| Folder | What it holds |
|---|---|
| `services/riot/` | Riot client, match collector and raw archive ([how collecting works](docs/COLLECTING.md)) |
| `services/data/` | Parser, validator and DuckDB schema ([tables and checks](docs/DATABASE.md)) |
| `services/patches/` | Patch calendar and display names ([how patches are assigned](docs/PATCH_KNOWLEDGE.md)) |
| `scripts/` | The commands above |
| `tests/` | One folder per service, plus the made-up responses |

## License

[MIT](LICENSE)

This project is not endorsed by Riot Games and does not reflect the views or
opinions of Riot Games or anyone officially involved in producing or managing Riot
Games properties. Riot Games and all associated properties are trademarks or
registered trademarks of Riot Games, Inc.
