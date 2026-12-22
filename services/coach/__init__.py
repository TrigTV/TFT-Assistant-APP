"""One player's report: their habits next to their own rank and the top ranks.

    report.py    what the player's games can support saying
    lookup.py    Riot name -> recent ranked games
"""

from .lookup import SERVERS, LookupFailed, find_player
from .report import Reference, player_report

__all__ = ["SERVERS", "LookupFailed", "find_player", "Reference", "player_report"]
