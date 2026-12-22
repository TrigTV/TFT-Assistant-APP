# Milestone 4: Patch knowledge (design)

Status: design draft, 2026-10-18. Nothing here is implemented yet.

## Problem

Riot's IDs (`DA_Amumu18`, `DA_18_Yorick`, `DA_BlueBuff`) are stored as given.
Analysis and any user-facing output need display names, and each match needs a
patch so that results from different balance states aren't mixed.

Two facts from the current data (711 matches, Set 18, 2026-09-17 to 10-08)
shape the design:

1. **The patch is not in the match.** Every match reports `game_version` as
   `TFT Unreal Version ?.?.?.?`, so `patch_from_version` returns null for all of
   them. The patch has to be inferred from the match date.
2. **IDs are not uniformly formatted.** `DA_Amumu18` and `DA_18_Yorick` are both
   Set 18 units. Names can't be derived from the ID string; they need a lookup.

## Source of names: CommunityDragon

`https://raw.communitydragon.org/<patch>/cdragon/tft/en_us.json` (about 24 MB
per patch) has `items`, `setData` and `sets`. The `setData` entry with
`mutator == "TFTSet18"` lists champions and traits by `apiName` and `name`.
Items are a flat list with the same fields.

Coverage checked against our database on 2026-10-18:

| Patch file | Units | Items | Traits |
|---|---|---|---|
| 16.18 | 66/66 | 138/139 (missing `DA_Artifact_Hullcrusher`) | 36/36 |
| 16.19 | 66/66 | 139/139 | 36/36 |
| 16.20 | 66/66 | 139/139 | 36/36 |

CommunityDragon is a community project, not Riot. Treat it as a reference that
can be wrong, and keep the downloaded file and its hash with the data.

## Patch calendar

**Implemented** in `services/patches/calendar.py` (tests in `tests/patches/`).
The patch is assigned from `matches.game_creation` (UTC, match start) using the
checked-in calendar `data/patch_calendar.csv`:

```
patch,client_version,released_on,source,drop_evidence,label_confidence
18.4,16.20,2026-10-07,<Riot's patch schedule>,,inferred
19.2,16.24,2026-12-15,<Riot's patch schedule>,,inferred
```

- `patch` is the TFT patch-notes label; `client_version` is the game client
  version CommunityDragon uses for its folders. The owner says the live patch
  is 18.4 as of 2026-10-18. The 18.x to 16.x pairing is inferred from the
  two-week cadence and CommunityDragon's latest folder (16.20, 2026-10-07),
  hence `label_confidence = inferred`.
- `released_on` is the Pacific date the patch went live, usually a Wednesday.
  `source` is Riot's published schedule since 2026-12-22; it lists planned dates,
  not proof that a patch shipped. 19.1 was planned for December 1, but ranked
  games were still Set 18 early on December 2, so its row says December 2.
- CommunityDragon had no Set 19 names in any folder on 2026-12-22 (16.24 is its
  newest), so Set 19 IDs stay raw and the 18.7 to 19.2 client versions are guesses.
- `drop_evidence` records what showed the patch dropped: server downtime or a
  Riot routine-maintenance notice, with its time. Empty until observed.
- CommunityDragon folder dates are extraction times and are not used as
  release dates: `DA_Artifact_Hullcrusher` is missing from the 16.18 file but
  appears in matches from 2026-09-18.

Rules:
- A patch goes live at 00:00 Pacific on `released_on`. A match gets the latest
  patch that started at or before the match's start.
- Matches in the first 24 hours of a patch get confidence `boundary`, because
  rollout and maintenance times vary. Analysis can exclude them.
- Before the first row, or more than 14 days after the latest release (a
  newer patch has probably shipped but isn't recorded yet), the patch is null
  with a reason. It is never guessed. **Add each new patch as a calendar row
  on its release Wednesday.**

Result on the current database (2026-10-18): 18.2: 19 matches, 18.3: 630,
18.4: 62. All 62 matches on 18.4 are `boundary`, because collection ran within
a day of the patch.

## Name lookup

- Names come from the CommunityDragon file of the match's assigned patch. If
  an ID is missing there, fall back to the nearest later patch file and record
  that fallback.
- IDs with no name anywhere stay as raw IDs and are counted in the validation
  report. Nothing is dropped.

## Storage

New reference tables are added. Existing tables keep their meaning, so this
stays schema version 1 unless review decides otherwise:

| Table | One row per | Columns |
|---|---|---|
| `patches` | calendar row | `patch, starts_utc, source, confidence` |
| `ref_units` | unit per patch | `patch, character_id, name, cost, traits` |
| `ref_items` | item per patch | `patch, item_id, name` |
| `ref_traits` | trait per patch | `patch, trait_name, name, breakpoints` |
| `match_patch` | match | `match_id, patch, patch_confidence` |

`match_patch` is separate from `matches.patch`, which stays "what Riot said"
(null today), so inferred and reported values are never mixed.

Downloaded CommunityDragon files are kept under `storage/raw/cdragon/<patch>/`
with a SHA-256, in the same way as the raw match archive.

## Validation additions

- Every match has a `match_patch` row (patch may be null, but only with a reason).
- Name coverage per table and patch: matched, matched by fallback, unmatched.
- Every calendar row has a non-empty `source`.

## Decisions

Decided 2026-10-18 by the owner:
- Patch dates: the Wednesday drop day, with "Patch notes (placeholder)" as the
  source and drop evidence (downtime or maintenance notice) noted when seen.
- Schema version 1 while testing.

- CommunityDragon as the name source.
- A 24-hour `boundary` window.

## Status (2026-10-18)

Implemented: calendar (`services/patches/calendar.py`), names
(`services/patches/names.py`) and the patch tables (`services/patches/build.py`).
Run order after collecting or rebuilding:

```
python scripts/fetch_patch_data.py     # once per new calendar row
python scripts/build_patch_tables.py
```

Result on the current database: every unit (66), item (139) and trait (36)
is named for 18.2, 18.3 and 18.4. One 18.2 item (`DA_Artifact_Hullcrusher`)
comes from the 18.3 file. `build_database.py` does not call the patch build
yet, and the validation additions below are not implemented.

## Not in scope

The `augments` table stays empty: Set 18 raw records have no augments field
(checked across all 711 files). The `missions` field in raw participants is
not normalized yet; whether it's worth a table is a separate decision.
