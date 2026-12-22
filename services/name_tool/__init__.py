"""Riot name -> how that player's final boards differ from others of their rank.

    lookup.py        Riot name -> rank and one short row per ranked game
    report.py        those rows -> what they can support saying
    reference.json   averages of the study's players, without the players (scripts/share_reference.py)

The only package this needs is riotwatcher. The maths is that of services/coach, which is what the
study tested, and a test holds the two to the same answers.
"""

from .lookup import LookupFailed, find_player
from .report import load_reference, player_report

__all__ = ["LookupFailed", "find_player", "load_reference", "player_report"]
