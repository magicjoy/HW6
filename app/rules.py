"""Pure domain types and recommendation contracts (no I/O)."""
from dataclasses import dataclass
from datetime import date

SLOTS = ("breakfast", "lunch", "dinner")


@dataclass(frozen=True)
class Menu:
    id: str
    name: str
    staple: str
    method: str
    protein: str
    vegetables: bool
    breakfast: bool = False
    emoji: str = "🍽️"
    description: str = ""


@dataclass(frozen=True)
class Meal:
    menu_id: str
    day: date
    slot: str


@dataclass(frozen=True)
class RankedMenu:
    menu: Menu
    score: int
    reasons: tuple[str, ...]


def eligible(catalog, excluded, meals, day):
    """Never silently relax the user's exclusions or repeat a same-day meal."""
    eaten = {m.menu_id for m in meals if m.day == day}
    return [m for m in catalog if m.id not in excluded and m.id not in eaten]


def rank_menus(catalog, excluded, meals, day, slot):
    """Scoring contract; implemented in its test-first cycle."""
    return [RankedMenu(m, 50, ()) for m in eligible(catalog, excluded, meals, day)]
