"""Averages anyone can have, from the tested model that holds player IDs: python scripts/share_reference.py

Reads storage/processed/coach.pkl (`leak_finder.py pack`) and writes services/name_tool/reference.json.
"""

from __future__ import annotations

import hashlib
import json
import pickle
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.analytics import HABITS  # noqa: E402
from services.analytics.gaps import CLAIMS, HIGH  # noqa: E402
from services.analytics.leaks import MIN_GAMES, SURE  # noqa: E402
from services.coach import Reference  # noqa: E402

MODEL = ROOT / "storage/processed/coach.pkl"
SHARED = ROOT / "services/name_tool/reference.json"
FEWEST = 20  # players behind any average


def share(model: Reference) -> dict:
    """Everything the name tool needs, with players only as averages of at least FEWEST."""
    habits = list(HABITS)
    servers, ranks = sorted(model.server.unique()), sorted(model.rank.unique())

    def group(server: str, *names: str) -> dict:
        players = model.players(server, names, without="")[habits]
        if len(players) < FEWEST:
            raise SystemExit(f"Only {len(players)} players in {server} {'/'.join(names)}: too few to share.")
        return {"players": len(players), "mean": players.mean().tolist(), "variance": players.var().tolist()}

    def table(name: str, key: Callable) -> list:
        effects = model.setting.effects[name].sort_index()[habits]
        return [[key(label), row] for label, row in zip(effects.index, effects.to_numpy().tolist())]

    def top_ranks_are(habit: str) -> str | None:
        if habit not in model.proven:
            return None
        return "higher" if CLAIMS[habit] > 0 else "lower"

    return {
        "habits": HABITS,
        "top_ranks_are": [top_ranks_are(habit) for habit in habits],
        "sure": SURE, "min_games": MIN_GAMES,
        "ranks": {f"{server} {rank}": group(server, rank) for server in servers for rank in ranks},
        "top": {server: group(server, *HIGH) for server in servers},
        "server": dict(table("server", str)),
        "day": table("day", lambda day: int(day.timestamp()) // 86_400),
        "round": table("round", int),
        "lasting": model.model.lasting[habits].tolist(),
        "streak": model.model.streak[habits].tolist(),
        "game": model.model.game[habits].tolist(),
    }


def main() -> int:
    raw = MODEL.read_bytes()
    model = pickle.loads(raw)
    made_from = {"players": len(model.rank), "model_sha256": hashlib.sha256(raw).hexdigest()}
    shared = {"made_from": made_from, **share(model)}
    SHARED.write_text(json.dumps(shared, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(f"{SHARED.name}: {SHARED.stat().st_size:,} bytes from {len(raw):,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
