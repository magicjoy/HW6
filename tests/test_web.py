from datetime import date

import pytest

from app.web import create_app

DAY = "2026-12-09"


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATA_DIR": str(tmp_path), "SECRET_KEY": "test-only-secret",
                       "TODAY": lambda: date(2026, 12, 9), "LLM_ENABLED": False})


def state(client):
    response = client.get("/api/state?date=" + DAY)
    assert response.status_code == 200
    return response.json


def mutate(client, method, path, data=None):
    token = state(client)["csrf_token"]
    return client.open(path, method=method, json=data, headers={"X-CSRF-Token": token})


def meal(client, mid="bibimbap", slot="breakfast"):
    return mutate(client, "POST", "/api/meals", {"date": DAY, "slot": slot, "menu_id": mid})


def test_recommendations_do_not_record_meals(app):
    c = app.test_client()
    r = mutate(c, "POST", "/api/recommendations", {"date": DAY, "slot": "lunch", "refresh": 0})
    assert r.status_code == 200
    assert len(r.json["items"]) == 3
    assert r.json["mode"] == "fallback"
    assert state(c)["meals"] == []
    assert state(c)["metrics"]["fallbacks"] == 1


def test_save_replace_and_delete_actual_meal(app):
    c = app.test_client()
    assert meal(c).status_code == 200
    assert meal(c, "salad").status_code == 200
    rows = state(c)["meals"]
    assert len(rows) == 1
    assert rows[0]["menu_id"] == "salad"
    assert mutate(c, "DELETE", f'/api/meals/{rows[0]["id"]}').status_code == 200
    assert state(c)["meals"] == []


def test_exclusion_persists_and_restore_works(app):
    c = app.test_client()
    assert mutate(c, "PUT", "/api/exclusions/bibimbap", {"excluded": True}).status_code == 200
    assert state(c)["excluded"] == ["bibimbap"]
    assert mutate(c, "PUT", "/api/exclusions/bibimbap", {"excluded": False}).status_code == 200
    assert state(c)["excluded"] == []


def test_state_survives_app_restart(app):
    c = app.test_client()
    assert meal(c).status_code == 200
    assert mutate(c, "PUT", "/api/exclusions/salad", {"excluded": True}).status_code == 200
    cookie = c.get_cookie("meal_session").value
    restarted = create_app(dict(app.config)).test_client()
    restarted.set_cookie("meal_session", cookie)
    assert state(restarted)["meals"][0]["menu_id"] == "bibimbap"
    assert state(restarted)["excluded"] == ["salad"]


def test_other_browser_cannot_read_or_delete_records(app):
    a, b = app.test_client(), app.test_client()
    assert meal(a).status_code == 200
    rid = state(a)["meals"][0]["id"]
    assert state(b)["meals"] == []
    assert mutate(b, "DELETE", f"/api/meals/{rid}").status_code == 404
    assert len(state(a)["meals"]) == 1


def test_missing_or_wrong_csrf_rejected(app):
    c = app.test_client()
    state(c)
    for headers in ({}, {"X-CSRF-Token": "wrong"}):
        assert c.post("/api/meals", json={"date": DAY, "slot": "lunch", "menu_id": "salad"}, headers=headers).status_code == 403


@pytest.mark.parametrize("body", [None, [], {"date": DAY},
    {"date": "2026-02-30", "slot": "lunch", "menu_id": "salad"},
    {"date": DAY, "slot": "snack", "menu_id": "salad"},
    {"date": DAY, "slot": "lunch", "menu_id": "made-up"},
    {"date": "2026-12-10", "slot": "lunch", "menu_id": "salad"},
    {"date": DAY, "slot": "lunch", "menu_id": ["salad"]},
])
def test_invalid_meal_input_is_400_and_not_saved(app, body):
    c = app.test_client()
    assert mutate(c, "POST", "/api/meals", body).status_code == 400
    assert state(c)["meals"] == []


def test_date_and_exclusion_payload_validation(app):
    c = app.test_client()
    assert c.get("/api/state?date=oops").status_code == 400
    assert mutate(c, "PUT", "/api/exclusions/salad", {"excluded": "false"}).status_code == 400
    assert mutate(c, "PUT", "/api/exclusions/unknown", {"excluded": True}).status_code == 400


def test_excluded_or_eaten_menus_not_in_recommendations(app):
    c = app.test_client()
    assert meal(c).status_code == 200
    assert mutate(c, "PUT", "/api/exclusions/salad", {"excluded": True}).status_code == 200
    r = mutate(c, "POST", "/api/recommendations", {"date": DAY, "slot": "dinner"})
    assert r.status_code == 200
    assert not {"salad", "bibimbap"} & {i["menu_id"] for i in r.json["items"]}


def test_health_contains_version_but_no_private_data(app):
    c = app.test_client()
    r = c.get("/health")
    assert r.status_code == 200
    assert r.json["db"] == "ok"
    assert r.json["version"]
    assert "csrf_token" not in r.json


def test_refresh_can_show_different_candidates(app):
    c = app.test_client()
    payload = {"date": DAY, "slot": "lunch"}
    a = mutate(c, "POST", "/api/recommendations", dict(payload, refresh=0)).json
    b = mutate(c, "POST", "/api/recommendations", dict(payload, refresh=1)).json
    assert [i["menu_id"] for i in a["items"]] != [i["menu_id"] for i in b["items"]]
