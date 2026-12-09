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
    """Eligibility contract; implemented in its test-first cycle."""
    return list(catalog)


def rank_menus(catalog, excluded, meals, day, slot):
    """Scoring contract; implemented in its test-first cycle."""
    return [RankedMenu(m, 50, ()) for m in eligible(catalog, excluded, meals, day)]
