"""Browser ownership, token economy, import trust and menu integration contracts."""
import json
from datetime import date

import pytest

from app.llm import LLMConfig
from app.web import create_app


def approved(name):
    return {"accepted": True, "menu": {"name": name, "staple": "rice", "method": "stirfried",
            "protein": "egg", "vegetables": True, "breakfast": True, "description": "채소를 곁들인 메뉴"}}


class Model:
    def __init__(self):
        self.calls = []
        self.reject = False
        self.fail = False
        self.bad = False
        self.plan = []

    def __call__(self, config, payload, timeout):
        context = json.loads(payload["input"][1]["content"])
        self.calls.append(context)
        if self.fail:
            raise TimeoutError("fake-secret-must-not-leak")
        if self.bad:
            return "not JSON"
        if context["task"] == "merge_duplicates":
            return json.dumps({"merges": self.plan})
        return json.dumps({"accepted": False} if self.reject else approved(context["name"]))


@pytest.fixture
def setup(tmp_path):
    model = Model()
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path), "SECRET_KEY": "test-only",
                      "TODAY": lambda: date(2026, 12, 9), "LLM_HOURLY_BUDGET": 100,
                      "LLM_CONFIG": LLMConfig("fake-key", "https://example.invalid/v1", "fake-model"),
                      "LLM_TRANSPORT": model})
    return app, model


def send(client, route, value):
    token = client.get("/api/state").json["csrf_token"]
    return client.post(route, json=value, headers={"X-CSRF-Token": token})


def add(client, name):
    return send(client, "/api/menus", {"name": name})


def custom(client):
    return [m for m in client.get("/api/menus").json["catalog"] if m["id"].startswith("custom-")]


def test_full_catalog_and_addition_survive_cookie_and_restart(setup):
    app, model = setup
    first, other = app.test_client(), app.test_client()
    assert len(first.get("/api/menus").json["catalog"]) == 32
    response = add(first, "새우 볶음밥")
    assert response.status_code == 201
    mid = response.json["menu"]["id"]
    assert len(model.calls) == 1
    assert len(custom(first)) == 1 and custom(other) == []
    restarted = create_app(dict(app.config)).test_client()
    restarted.set_cookie("meal_session", first.get_cookie("meal_session").value)
    assert custom(restarted)[0]["id"] == mid
    r = send(first, "/api/meals", {"date": "2026-12-09", "slot": "breakfast", "menu_id": mid})
    assert r.status_code == 200
    assert send(other, "/api/meals", {"date": "2026-12-09", "slot": "breakfast", "menu_id": mid}).status_code == 400


def test_builtin_custom_and_normalized_duplicates_never_spend_tokens(setup):
    app, model = setup
    c = app.test_client()
    for name in ["비빔밥", " 비빔 밥 "]:
        assert add(c, name).status_code == 409
    assert model.calls == []
    assert add(c, "새우 볶음밥").status_code == 201
    assert add(c, "새우볶음밥").status_code == 409
    assert len(model.calls) == 1


def test_semantic_rejection_cached_per_browser_but_timeout_is_not(setup):
    app, model = setup
    c = app.test_client()
    model.reject = True
    assert add(c, "우주 자동차").status_code == 422
    assert add(c, "우주자동차").status_code == 422
    assert len(model.calls) == 1
    assert custom(c) == []
    model.reject = False
    model.fail = True
    r = add(c, "새우 볶음밥")
    assert r.status_code == 503 and "fake-secret" not in r.get_data(as_text=True)
    model.fail = False
    assert add(c, "새우 볶음밥").status_code == 201
    other = app.test_client()
    model.reject = True
    assert add(other, "우주자동차").status_code == 422
    assert len(model.calls) == 4


def test_custom_menus_participate_in_ranking_and_exclusions(setup):
    app, _ = setup
    c = app.test_client()
    mid = add(c, "새우 볶음밥").json["menu"]["id"]
    app.config["LLM_ENABLED"] = False
    response = send(c, "/api/recommendations", {"date": "2026-12-09", "slot": "breakfast"})
    assert response.json["eligible_count"] == 33
    token = c.get("/api/state").json["csrf_token"]
    assert c.put("/api/exclusions/" + mid, json={"excluded": True}, headers={"X-CSRF-Token": token}).status_code == 200
    response = send(c, "/api/recommendations", {"date": "2026-12-09", "slot": "breakfast"})
    assert response.json["eligible_count"] == 32
    assert mid not in [r["menu_id"] for r in response.json["items"]]


def test_fifth_addition_merges_duplicate_and_preserves_meals_exclusions_alias(setup):
    app, model = setup
    c = app.test_client()
    mid = add(c, "달걀 볶음밥").json["menu"]["id"]
    send(c, "/api/meals", {"date": "2026-12-09", "slot": "breakfast", "menu_id": mid})
    token = c.get("/api/state").json["csrf_token"]
    c.put("/api/exclusions/"+mid, json={"excluded": True}, headers={"X-CSRF-Token": token})
    for name in ["떡국", "떡볶이", "냉면"]:
        assert add(c, name).status_code == 201
    model.plan = [{"source_id": mid, "target_id": "omelet"}]
    result = add(c, "라면")
    assert result.status_code == 201
    assert result.json["cleanup"]["status"] == "done"
    assert len(model.calls) == 6
    s = c.get("/api/state").json
    assert s["meals"][0]["menu_id"] == "omelet" and "omelet" in s["excluded"]
    assert mid not in [m["id"] for m in s["catalog"]]
    assert add(c, "달걀볶음밥").status_code == 409
    assert len(model.calls) == 6


@pytest.mark.parametrize("plan", [
    [{"source_id": "bibimbap", "target_id": "omelet"}],
    [{"source_id": "custom-unknown", "target_id": "omelet"}],
])
def test_invalid_cleanup_plan_never_deletes_builtin_or_unknown_menu(setup, plan):
    app, model = setup
    c = app.test_client()
    model.plan = plan
    for name in ["떡국", "떡볶이", "냉면", "라면", "새우 볶음밥"]:
        result = add(c, name)
        assert result.status_code == 201
    assert result.json["cleanup"]["status"] == "pending"
    assert len(c.get("/api/menus").json["catalog"]) == 37


def test_cleanup_retry_only_when_pending_and_per_five_additions(setup):
    app, model = setup
    c = app.test_client()
    assert send(c, "/api/menus/cleanup", {}).status_code == 200
    assert model.calls == []
    for n in range(5):
        if n == 4:
            model.bad = True
            # Only fail cleanup, not the per-menu validation.
            original = model.__call__
            def transport(config, payload, timeout):
                context = json.loads(payload["input"][1]["content"])
                if context["task"] == "merge_duplicates":
                    model.calls.append(context)
                    return "broken"
                model.bad = False
                return original(config, payload, timeout)
            app.config["LLM_TRANSPORT"] = transport
        assert add(c, f"테스트 요리{n}").status_code == 201
    assert c.get("/api/menus").json["cleanup_pending"] is True
    app.config["LLM_TRANSPORT"] = model
    assert send(c, "/api/menus/cleanup", {}).json["status"] == "done"
    assert c.get("/api/menus").json["cleanup_pending"] is False
    calls = len(model.calls)
    assert send(c, "/api/menus/cleanup", {}).status_code == 200
    assert len(model.calls) == calls


def test_export_import_round_trip_revalidates_names_and_excludes_rejection_cache(setup):
    app, model = setup
    a, b = app.test_client(), app.test_client()
    add(a, "새우 볶음밥")
    model.reject = True
    add(a, "자동차 바퀴")
    model.reject = False
    response = a.get("/api/menus/export")
    assert response.status_code == 200 and "attachment" in response.headers["Content-Disposition"]
    exported = response.json
    assert exported == {"format": "hw6-menus", "version": 1, "menus": [{"name": "새우 볶음밥"}]}
    check = send(b, "/api/menus/import-check", exported)
    assert check.status_code == 200
    before = len(model.calls)
    for name in check.json["names"]:
        assert add(b, name).status_code == 201
    assert len(model.calls) == before + 1
    assert custom(b)[0]["name"] == custom(a)[0]["name"]


@pytest.mark.parametrize("value", [
    {}, {"format": "hw6-menus", "version": 2, "menus": []},
    {"format": "hw6-menus", "version": 1, "menus": [None]},
    {"format": "hw6-menus", "version": 1, "menus": [{"name": "   "}]},
    {"format": "hw6-menus", "version": 1, "menus": [{"name": "요리"}] * 101},
])
def test_import_malformed_files_rejected_before_any_model_call(setup, value):
    app, model = setup
    assert send(app.test_client(), "/api/menus/import-check", value).status_code == 400
    assert model.calls == []


def test_invalid_validation_response_or_missing_model_never_saves_menu(setup):
    app, model = setup
    c = app.test_client()
    model.bad = True
    assert add(c, "떡국").status_code == 503
    app.config["LLM_ENABLED"] = False
    assert add(c, "떡국").status_code == 503
    assert custom(c) == []


def test_csrf_protects_add_cleanup_and_import(setup):
    app, model = setup
    c = app.test_client()
    for route in ["/api/menus", "/api/menus/cleanup", "/api/menus/import-check"]:
        assert c.post(route, json={"name": "떡국"}).status_code == 403
    assert model.calls == []


def test_canonical_builtin_duplicate_is_not_added(setup):
    app, model = setup
    def canonical(config, payload, timeout):
        model.calls.append(payload)
        return json.dumps(approved("비빔밥"))
    app.config["LLM_TRANSPORT"] = canonical
    c = app.test_client()
    assert add(c, "비빔밥 정식").status_code == 409
    assert add(c, "비빔밥정식").status_code == 409
    assert len(model.calls) == 1 and custom(c) == []


@pytest.mark.parametrize("change", [
    {"vegetables": "true"}, {"staple": "unknown"}, {"name": ""}, {"description": "x"*161},
])
def test_untrusted_model_attributes_never_enter_catalog(setup, change):
    app, _ = setup
    def invalid(config, payload, timeout):
        value = approved("떡국")
        value["menu"].update(change)
        return json.dumps(value)
    app.config["LLM_TRANSPORT"] = invalid
    c = app.test_client()
    assert add(c, "떡국").status_code == 503
    assert custom(c) == []


def test_budget_exhaustion_does_not_cache_or_add(setup):
    app, model = setup
    app.config["LLM_HOURLY_BUDGET"] = 0
    c = app.test_client()
    assert add(c, "떡국").status_code == 503
    assert custom(c) == [] and model.calls == []
    app.config["LLM_HOURLY_BUDGET"] = 100
    assert add(c, "떡국").status_code == 201


def test_merge_plan_is_atomic_if_later_entry_invalid(setup):
    app, model = setup
    c = app.test_client()
    mid = add(c, "새우 볶음밥").json["menu"]["id"]
    model.plan = [{"source_id": mid, "target_id": "bibimbap"},
                  {"source_id": "omelet", "target_id": "bibimbap"}]
    for name in ["냉면", "라면", "떡국", "떡볶이"]:
        assert add(c, name).status_code == 201
    assert mid in [m["id"] for m in custom(c)]
    assert c.get("/api/menus").json["cleanup_pending"] is True


@pytest.mark.parametrize("mutation", ["save_meal", "edit_meal", "set_excluded"])
def test_cleanup_cannot_delete_id_between_validation_and_write(setup, monkeypatch, mutation):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    app, model = setup
    c = app.test_client()
    mid = add(c, "새우 볶음밥").json["menu"]["id"]
    for name in ["떡국", "떡볶이", "냉면"]:
        add(c, name)
    send(c, "/api/meals", {"date": "2026-12-09", "slot": "breakfast", "menu_id": mid})
    s = c.get("/api/state").json
    record_id = s["meals"][0]["id"]
    cookie = c.get_cookie("meal_session").value
    entered, resume = Event(), Event()
    store = app.extensions["store"]
    original = getattr(store, mutation)
    def paused(*args, **kwargs):
        entered.set()
        assert resume.wait(5)
        return original(*args, **kwargs)
    monkeypatch.setattr(store, mutation, paused)
    def mutate():
        client = app.test_client()
        client.set_cookie("meal_session", cookie)
        headers = {"X-CSRF-Token": s["csrf_token"]}
        if mutation == "set_excluded":
            return client.put("/api/exclusions/" + mid, json={"excluded": True}, headers=headers)
        data = {"date": "2026-12-09", "slot": "breakfast", "menu_id": mid}
        return client.open("/api/meals" if mutation == "save_meal" else f"/api/meals/{record_id}",
                           method="POST" if mutation == "save_meal" else "PATCH", json=data, headers=headers)
    model.plan = [{"source_id": mid, "target_id": "omelet"}]
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(mutate)
        try:
            assert entered.wait(5)
            blocked = c.post("/api/menus", json={"name": "라면"}, headers={"X-CSRF-Token": s["csrf_token"]})
        finally:
            resume.set()
        assert future.result().status_code == 200
    assert blocked.status_code == 409
    assert add(c, "라면").status_code == 201
    result = c.get("/api/state").json
    assert all(r["menu_id"] in {m["id"] for m in result["catalog"]} for r in result["meals"])
    assert result["meals"][0]["menu_id"] == "omelet"
    assert all(mid in {m["id"] for m in result["catalog"]} for mid in result["excluded"])


def test_state_snapshot_waits_for_same_browser_cleanup(setup):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    app, model = setup
    c = app.test_client()
    for name in ["새우 볶음밥", "떡국", "떡볶이", "냉면"]:
        add(c, name)
    s = c.get("/api/state").json
    cookie = c.get_cookie("meal_session").value
    entered, resume = Event(), Event()
    def transport(config, payload, timeout):
        if json.loads(payload["input"][1]["content"])["task"] == "merge_duplicates":
            entered.set()
            assert resume.wait(5)
        return model(config, payload, timeout)
    app.config["LLM_TRANSPORT"] = transport
    def fifth():
        client = app.test_client()
        client.set_cookie("meal_session", cookie)
        return client.post("/api/menus", json={"name": "라면"}, headers={"X-CSRF-Token": s["csrf_token"]})
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(fifth)
        try:
            assert entered.wait(5)
            status = c.get("/api/state").status_code
            catalog_status = c.get("/api/menus").status_code
        finally:
            resume.set()
        assert future.result().status_code == 201
    assert status == catalog_status == 409
    assert c.get("/api/state").status_code == 200


def test_local_preview_cookie_name_can_be_separated_from_docker(tmp_path, monkeypatch):
    monkeypatch.setenv("SESSION_COOKIE_NAME", "meal_preview_session")
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path), "SECRET_KEY": "preview-only", "LLM_ENABLED": False})
    c = app.test_client()
    assert c.get("/api/state").status_code == 200
    assert c.get_cookie("meal_preview_session") is not None
    assert c.get_cookie("meal_session") is None
