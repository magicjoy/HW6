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


def test_non_ascii_csrf_is_403_not_server_error(app):
    c = app.test_client()
    state(c)
    r = c.post("/api/meals", json={}, headers={"X-CSRF-Token": "é"})
    assert r.status_code == 403


def test_edit_moves_record_by_identity_without_leaving_old_copy(app):
    c = app.test_client()
    assert meal(c).status_code == 200
    rid = state(c)["meals"][0]["id"]
    r = mutate(c, "PATCH", f"/api/meals/{rid}", {"date": DAY, "slot": "lunch", "menu_id": "salad"})
    assert r.status_code == 200
    rows = state(c)["meals"]
    assert len(rows) == 1 and rows[0]["slot"] == "lunch" and rows[0]["id"] == rid


def test_edit_conflict_does_not_overwrite_or_delete_either_record(app):
    c = app.test_client()
    assert meal(c).status_code == 200
    assert meal(c, "salad", "lunch").status_code == 200
    rid = next(r["id"] for r in state(c)["meals"] if r["slot"] == "breakfast")
    r = mutate(c, "PATCH", f"/api/meals/{rid}", {"date": DAY, "slot": "lunch", "menu_id": "kimbap"})
    assert r.status_code == 409
    assert {r["menu_id"] for r in state(c)["meals"]} == {"bibimbap", "salad"}


def test_other_browser_cannot_edit_record(app):
    a, b = app.test_client(), app.test_client()
    assert meal(a).status_code == 200
    rid = state(a)["meals"][0]["id"]
    assert mutate(b, "PATCH", f"/api/meals/{rid}", {"date": DAY, "slot": "lunch", "menu_id": "salad"}).status_code == 404


def test_global_llm_budget_survives_restart_and_new_browser(app):
    import json
    calls = []
    def fake(config, payload, timeout):
        calls.append(1)
        prompt = json.loads(payload["input"][1]["content"])
        return json.dumps({"recommendations": [{"menu_id": c["menu_id"], "score": 87, "reason": "다른 조합"} for c in prompt["candidates"][:3]]})
    app.config.update(LLM_ENABLED=True, LLM_HOURLY_BUDGET=1, LLM_TRANSPORT=fake,
                      LLM_CONFIG=__import__("app.llm", fromlist=["LLMConfig"]).LLMConfig("fake", "https://example.invalid/v1", "model"))
    a = app.test_client()
    assert mutate(a, "POST", "/api/recommendations", {"date": DAY, "slot": "lunch"}).json["mode"] == "llm"
    b = create_app(dict(app.config)).test_client()
    result = mutate(b, "POST", "/api/recommendations", {"date": DAY, "slot": "lunch"})
    assert result.status_code == 200 and result.json["mode"] == "fallback"
    assert result.json["reason"] == "budget_exhausted"
    assert len(calls) == 1


def test_local_dotenv_enables_llm_without_exporting_environment(tmp_path, monkeypatch):
    import json
    for key in ("FACTCHAT_API_KEY", "LLM_BASE_URL", "LLM_MODEL"):
        monkeypatch.delenv(key, raising=False)
    envfile = tmp_path / ".env"
    envfile.write_text('FACTCHAT_API_KEY=fake-from-file\nLLM_MODEL=file-model\n', encoding="utf-8")
    seen = []
    def fake(config, payload, timeout):
        seen.append(config)
        prompt = json.loads(payload["input"][1]["content"])
        return json.dumps({"recommendations":[{"menu_id":c["menu_id"],"score":87,"reason":"다른 조합"} for c in prompt["candidates"][:3]]})
    app = create_app({"TESTING":True,"DATA_DIR":str(tmp_path/"db"),"ENV_FILE":str(envfile),
                      "SECRET_KEY":"test-only", "LLM_TRANSPORT":fake})
    c = app.test_client()
    assert state(c)["llm_configured"] is True
    r = mutate(c,"POST","/api/recommendations",{"date":DAY,"slot":"lunch"})
    assert r.json["mode"] == "llm"
    assert seen[0].api_key == "fake-from-file"
    assert seen[0].base_url == "https://factchat-cloud.mindlogic.ai/v1/gateway"
    assert seen[0].model == "file-model"
    import os
    assert os.getenv("FACTCHAT_API_KEY") is None


def test_dotenv_settings_override_stale_shell_and_key_never_reaches_browser(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTCHAT_API_KEY", "fake-shell-key")
    monkeypatch.setenv("LLM_MODEL", "shell-model")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    envfile=tmp_path/".env"
    envfile.write_text("FACTCHAT_API_KEY=fake-file-key\nLLM_MODEL=file-model\n",encoding="utf-8")
    seen=[]
    def fake(config,payload,timeout):
        seen.append(config)
        raise TimeoutError("fake-shell-key")
    app=create_app({"TESTING":True,"DATA_DIR":str(tmp_path/"db"),"ENV_FILE":str(envfile),
                    "SECRET_KEY":"test-only", "LLM_TRANSPORT":fake})
    c=app.test_client()
    r=mutate(c,"POST","/api/recommendations",{"date":DAY,"slot":"lunch"})
    assert seen[0].api_key=="fake-file-key" and seen[0].model=="file-model"
    assert "fake-shell-key" not in r.get_data(as_text=True)
    assert "fake-file-key" not in r.get_data(as_text=True)


def test_api_displays_ai_score_instead_of_overwriting_with_rule_baseline(app):
    import json
    from app.llm import LLMConfig
    app.config.update(LLM_ENABLED=True, LLM_CONFIG=LLMConfig("fake", "https://example.invalid/v1", "model"))
    seen = []
    def fake(config, payload, timeout):
        prompt = json.loads(payload["input"][1]["content"])
        seen.append(prompt)
        return json.dumps({"recommendations": [{"menu_id": row["menu_id"], "score": score,
                            "reason": "앞선 식사와 조리법과 재료가 달라요"}
                           for row, score in zip(prompt["candidates"], [91, 84, 76])]})
    app.config["LLM_TRANSPORT"] = fake
    c = app.test_client()
    meal(c, "toast", "breakfast")
    send_day = {"date": DAY, "slot": "lunch"}
    result = mutate(c, "POST", "/api/recommendations", send_day).json
    assert result["mode"] == "llm"
    assert [i["score"] for i in result["items"]] == [91, 84, 76]
    assert all(i["score_source"] == "llm" for i in result["items"])
    assert all("기본 50점" not in " ".join(i["rules"]) for i in result["items"])
    history = seen[0]["context"]["meal_history"]
    assert history[0]["name"] == "계란 토스트"
    assert history[0]["attributes"]["protein"] == "egg"


def test_ai_scoring_history_includes_recent_days_but_not_later_slots_or_other_browser(app):
    import json
    from app.llm import LLMConfig
    app.config.update(LLM_ENABLED=True, LLM_CONFIG=LLMConfig("fake", "https://example.invalid/v1", "model"))
    seen = []
    def fake(config, payload, timeout):
        p = json.loads(payload["input"][1]["content"])
        seen.append(p["context"]["meal_history"])
        return json.dumps({"recommendations":[{"menu_id":m["menu_id"],"score":82,"reason":"다른 조합"} for m in p["candidates"][:3]]})
    app.config["LLM_TRANSPORT"] = fake
    a, b = app.test_client(), app.test_client()
    mutate(a, "POST", "/api/meals", {"date":"2026-12-08", "slot":"dinner", "menu_id":"pho"})
    meal(a, "toast", "breakfast")
    meal(a, "burger", "dinner")
    meal(b, "pizza", "breakfast")
    assert mutate(a, "POST", "/api/recommendations", {"date":DAY,"slot":"lunch"}).json["mode"] == "llm"
    assert {m["name"] for m in seen[0]} == {"소고기 쌀국수", "계란 토스트"}


def test_api_rule_score_and_source_are_preserved_when_ai_fails(app):
    c = app.test_client()
    result = mutate(c, "POST", "/api/recommendations", {"date":DAY,"slot":"breakfast"}).json
    assert result["mode"] == "fallback"
    assert all(i["score_source"] == "rules" for i in result["items"])
    assert all(i["score"] == 62 for i in result["items"])
