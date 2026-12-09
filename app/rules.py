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
    """Explicit variety scores. No claim of measured nutritional balance."""
    if slot not in SLOTS:
        raise ValueError("잘못된 끼니입니다.")
    lookup = {m.id: m for m in catalog}
    previous = [lookup[r.menu_id] for r in meals if r.day == day
                and r.slot in SLOTS and SLOTS.index(r.slot) < SLOTS.index(slot)
                and r.menu_id in lookup]
    result = []
    for menu in eligible(catalog, excluded, meals, day):
        score = 50
        reasons = []
        if slot == "breakfast":
            score += 12 if menu.breakfast else -10
            reasons.append("아침에 가볍게 고르기 좋은 메뉴 +12" if menu.breakfast else "아침 적합성 -10")
        for earlier in previous:
            for attr, penalty, label in (("staple", 12, "주식"), ("method", 10, "조리법"), ("protein", 8, "주재료")):
                if getattr(menu, attr) == getattr(earlier, attr):
                    score -= penalty
                    reasons.append(f"{earlier.name}과 {label} 반복 -{penalty}")
        if previous and not any(m.vegetables for m in previous) and menu.vegetables:
            score += 14
            reasons.append("앞선 끼니와 달리 채소 포함 +14")
        repeats = sum(1 for r in meals if r.menu_id == menu.id and 1 <= (day - r.day).days <= 7)
        if repeats:
            score -= 5 * repeats
            reasons.append(f"최근 7일 같은 메뉴 {repeats}회 -{5 * repeats}")
        if not reasons:
            reasons.append("기본 50점 · 앞선 끼니와 겹치는 속성이 적어요")
        result.append(RankedMenu(menu, score, tuple(reasons)))
    return sorted(result, key=lambda r: (-r.score, r.menu.id))
