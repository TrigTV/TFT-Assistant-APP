# TFT Match Data Pipeline

Collects Teamfight Tactics matches from Riot's API, keeps every raw response, and
turns them into a checked DuckDB database. A study built on it asks how final
boards differ between ranks, and a small local tool compares one player with others of
their rank.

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

On 22 December 2026 my local database held 23,216 matches, 184,923 player results
and 1,546,490 units. The match data itself is not in this repository.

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

## How final boards differ between ranks

Eight differences between the final boards of Gold and Platinum games and those of
Master, Grandmaster and Challenger games held on new players in North America, Europe
West and Korea. In Gold and Platinum games, for example, players end with more unspent
gold, more items on one-star units, fewer two-star 4-cost units and fewer active traits.
The claims and the rules for testing them were fixed before the test games were read, and
the test was run once.

These are averages, not a measure of skill. They don't prove that copying a habit raises
a rank, and top players had also played far more games. The method, every result and what
failed are in [docs/LEAK_FINDER.md](docs/LEAK_FINDER.md).

## The name tool

Takes a Riot name, reads up to 60 of that player's ranked games and shows how their final
boards differ from others of their rank. It gives a verdict only after 20 games and at 98%
confidence. On 216 new players its verdicts were right 90% of the time (95% range 83 to
96), and about a third of players got one after 20 games.

It runs without the steps above. It needs one package and your own Riot key, and no
training: what the study learned is in a 17 KB file of averages, with no player in it.

```
python -m pip install riotwatcher==3.3.1
cp .env.example .env                                  # then set RIOT_API_KEY
python apps/api/server.py                             # then open http://127.0.0.1:8770
```

It covers Set 19, from Gold up, in North America, Europe West and Korea. The page is only
open to your own computer. A new player takes up to 63 requests to Riot. After that only
nine numbers, the day and the last round are kept for each game.

## Tests

```
python -m unittest discover -s tests -t .
```

147 tests, no key or connection needed. They run the real client against made-up
Riot responses, and build real DuckDB files in temporary folders.

## Where things are

| Folder | What it holds |
|---|---|
| `services/riot/` | Riot client, match collector and raw archive ([how collecting works](docs/COLLECTING.md)) |
| `services/data/` | Parser, validator and DuckDB schema ([tables and checks](docs/DATABASE.md)) |
| `services/patches/` | Patch calendar and display names ([how patches are assigned](docs/PATCH_KNOWLEDGE.md)) |
| `services/analytics/` | The study: habits, rank gaps and the one-player model ([method and results](docs/LEAK_FINDER.md)) |
| `services/coach/` | The one-player report as the study tested it |
| `services/name_tool/`, `apps/` | The name tool |
| `scripts/` | The commands for all of this |
| `tests/` | One folder per service, plus the made-up responses |

## License

[MIT](LICENSE)

This project is not endorsed by Riot Games and does not reflect the views or
opinions of Riot Games or anyone officially involved in producing or managing Riot
Games properties. Riot Games and all associated properties are trademarks or
registered trademarks of Riot Games, Inc.
