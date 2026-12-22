"""Collect raw TFT matches from a random sample of players in each rank.

    python scripts/collect_ranks.py --players 1 --matches-per-player 2      # small test first
    python scripts/collect_ranks.py --riot-id "Name#TAG"                    # 25 per rank x 20 matches
    python scripts/collect_ranks.py --fresh                                 # only players no run has picked

Players are drawn at random from the active players in each rank group with at
least --min-games games this set. Matches go to the same archive as
collect_high_elo.py, and stopping and resuming work the same way.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.collect_high_elo import run  # noqa: E402
from services.patches.calendar import PACIFIC  # noqa: E402
from services.riot import MatchArchive, RiotClient, RiotConfig, RiotError  # noqa: E402
from services.riot.collector import RANK_GROUPS, CollectSettings  # noqa: E402

DEFAULT_GROUPS = "gold,platinum,emerald,diamond,master,top"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--groups", default=DEFAULT_GROUPS, help=f"comma-separated: {','.join(RANK_GROUPS)}")
    p.add_argument("--players", type=int, default=25, help="players drawn per group (default 25)")
    p.add_argument("--matches-per-player", type=int, default=20, help="recent matches per player (default 20)")
    p.add_argument("--min-games", type=int, default=20, help="ranked games this set to be drawn (default 20)")
    p.add_argument("--since", type=date.fromisoformat, default=date(2026, 12, 1),
                   help="ignore older matches, Pacific date (default 2026-12-01, the start of Set 19)")
    p.add_argument("--riot-id", action="append", default=[], help='also collect "Name#TAG"; repeatable')
    p.add_argument("--fresh", action="store_true", help="never draw a player that an earlier run picked")
    p.add_argument("--new", action="store_true", help="start a new run instead of resuming an unfinished one")
    args = p.parse_args(argv)
    try:
        settings = CollectSettings(
            players=args.players, matches_per_player=args.matches_per_player,
            groups=tuple(g.strip().lower() for g in args.groups.split(",") if g.strip()),
            min_games=args.min_games, riot_ids=tuple(args.riot_id), fresh=args.fresh,
            start_time=int(datetime.combine(args.since, time(0), PACIFIC).timestamp()))
    except ValueError as e:
        p.error(str(e))
    try:
        config = RiotConfig.from_env(ROOT / ".env")
    except RiotError as e:
        print(f"Configuration error: {e}")
        return 2
    return run(RiotClient(config), MatchArchive(ROOT / "storage/raw/riot"), settings, new=args.new)


if __name__ == "__main__":
    sys.exit(main())
