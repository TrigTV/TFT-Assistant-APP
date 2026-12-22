"""What final boards say about how people play.

    boards.py     final boards with their units, items and traits
    habits.py     how someone plays, as plain counts
    gaps.py       which habits separate high ranks from low ranks, beyond luck
    leaks.py      which habits set one player apart from their own rank, and how sure that is
    features.py   a board as countable parts
    strength.py   which of two boards wins a fight, learned from final 1v1s
"""

from .boards import Boards, load_boards
from .features import Vocabulary, build_vocabulary
from .gaps import covered_by_diamond, judge, rank_gaps
from .habits import HABITS, Setting, game_length, habit_table, server
from .leaks import HabitModel, fit_leaks, score_calls
from .strength import StrengthModel, final_fights, fit_strength

__all__ = ["Boards", "load_boards", "Vocabulary", "build_vocabulary", "covered_by_diamond", "judge", "rank_gaps",
           "HABITS", "Setting", "game_length", "habit_table", "server", "HabitModel", "fit_leaks", "score_calls",
           "StrengthModel", "final_fights", "fit_strength"]
