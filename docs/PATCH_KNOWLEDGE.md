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

The patch is assigned from `matches.game_datetime` (UTC) using a checked-in
calendar file, `data/patch_calendar.csv`:

```
patch,starts_utc,source,confidence
16.18,2026-09-10T00:00:00Z,<where the date came from>,approximate
16.19,2026-09-23T00:00:00Z,...,approximate
16.20,2026-10-07T00:00:00Z,...,approximate
```

The rows above are placeholders. CommunityDragon's folder dates (16.18 on
09-10, 16.19 on 09-23, 16.20 on 10-07) are extraction times, not live release
times, and the data shows they can't stand in for them: `DA_Artifact_Hullcrusher`
is missing from the 16.18 file but appears in matches from 2026-09-18. Before
the calendar is trusted, each start date needs a dated source, such as Riot's
patch notes or the published patch schedule, recorded in the `source` column.

Rules:
- A match gets the latest patch whose `starts_utc` is at or before its start time.
- Matches within 24 hours after a boundary get `patch_confidence = 'boundary'`,
  because regional rollout times differ. Analysis can exclude them.
- A match before the first row, or after a row marked as the last known patch,
  gets a null patch. It is never guessed.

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

## Open decisions (owner)

1. Accept CommunityDragon as the name source?
2. Which source to use for patch start dates?
3. The `boundary` window: 24 hours, or something else?
4. Keep schema version 1 (new tables only), or move to 2?

## Not in scope

The `augments` table stays empty: Set 18 raw records have no augments field
(checked across all 711 files). The `missions` field in raw participants is
not normalized yet; whether it's worth a table is a separate decision.
