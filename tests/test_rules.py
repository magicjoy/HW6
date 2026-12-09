from datetime import date, timedelta

from app.rules import Meal, Menu, eligible, rank_menus

DAY = date(2026, 12, 9)
RICE = Menu("rice", "비빔밥", "rice", "mixed", "beef", True)
NOODLE = Menu("noodle", "잔치국수", "noodle", "soup", "egg", False)
SALAD = Menu("salad", "닭가슴살 샐러드", "none", "raw", "chicken", True, True)
CATALOG = [RICE, NOODLE, SALAD]


def test_excluded_menu_is_never_eligible_and_restore_works():
    assert RICE not in eligible(CATALOG, {"rice"}, [], DAY)
    assert RICE in eligible(CATALOG, set(), [], DAY)


def test_meal_eaten_today_is_excluded_even_in_a_later_slot():
    meals = [Meal("rice", DAY, "dinner")]
    assert RICE not in eligible(CATALOG, set(), meals, DAY)


def test_yesterday_does_not_exclude_today():
    assert RICE in eligible(CATALOG, set(), [Meal("rice", DAY - timedelta(days=1), "lunch")], DAY)


def test_no_candidates_does_not_relax_exclusions():
    excluded = {m.id for m in CATALOG}
    assert eligible(CATALOG, excluded, [], DAY) == []
    assert excluded == {m.id for m in CATALOG}
