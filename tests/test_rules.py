from datetime import date, timedelta

from app.rules import Meal, Menu, eligible, rank_menus
import pytest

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


def scores(meals=(), slot="lunch"):
    return {r.menu.id: r for r in rank_menus(CATALOG, set(), meals, DAY, slot)}


def test_previous_meal_penalizes_matching_attributes():
    previous = Menu("previous", "아침밥", "rice", "mixed", "beef", True)
    result = rank_menus(CATALOG + [previous], set(), [Meal("previous", DAY, "breakfast")], DAY, "lunch")
    by_id = {r.menu.id: r for r in result}
    assert by_id["rice"].score == 20  # 50 - 12 - 10 - 8
    assert by_id["noodle"].score == 50
    assert result[-1].menu.id == "rice"
    assert by_id["rice"].reasons


def test_vegetables_get_bonus_after_meal_without_vegetables():
    result = scores([Meal("noodle", DAY, "breakfast")])
    assert result["salad"].score == 64


def test_later_meals_do_not_change_earlier_meal_scores():
    assert scores([Meal("noodle", DAY, "dinner")])["rice"].score == scores()["rice"].score


def test_future_records_do_not_affect_scores():
    assert scores([Meal("rice", DAY + timedelta(days=1), "breakfast")]) == scores()


def test_breakfast_prefers_breakfast_suitable_menu():
    result = scores(slot="breakfast")
    assert result["salad"].score == 62
    assert result["rice"].score == 40


def test_recent_repeat_penalty_has_exact_seven_day_boundary():
    assert scores([Meal("rice", DAY - timedelta(days=7), "lunch")])["rice"].score == 45
    assert scores([Meal("rice", DAY - timedelta(days=8), "lunch")])["rice"].score == 50


def test_rank_is_stable_and_exclusions_still_apply():
    result = rank_menus(CATALOG, {"rice"}, [], DAY, "lunch")
    assert [r.menu.id for r in result] == ["noodle", "salad"]


def test_invalid_slot_is_rejected():
    with pytest.raises(ValueError):
        rank_menus(CATALOG, set(), [], DAY, "snack")
