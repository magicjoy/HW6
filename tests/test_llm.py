import json

import pytest

from app.llm import LLMConfig, recommend
from app.rules import Menu, RankedMenu

CANDIDATES = [RankedMenu(Menu(str(i), f"메뉴{i}", "rice", "steam", "egg", True), 50-i, ("규칙 근거",)) for i in range(3)]
CONFIG = LLMConfig("fake-test-key", "https://example.invalid/v1", "test-model")


class Fake:
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        value = next(self.replies)
        if isinstance(value, Exception):
            raise value
        return value


def valid(ids=("2", "0", "1")):
    return json.dumps({"recommendations": [{"menu_id": i, "score": 95 - n*7,
                       "reason": "앞선 식사와 다른 조합이에요."} for n, i in enumerate(ids)]})


def test_missing_configuration_never_calls_transport_and_falls_back():
    fake = Fake()
    result = recommend(CANDIDATES, {}, LLMConfig(), fake)
    assert [i["menu_id"] for i in result["items"]] == ["0", "1", "2"]
    assert result["metrics"]["fallbacks"] == 1
    assert fake.calls == []


def test_valid_response_uses_allowed_ids_and_validated_ai_scores():
    fake = Fake(valid())
    result = recommend(CANDIDATES, {"slot": "lunch"}, CONFIG, fake)
    assert result["mode"] == "llm"
    assert [i["menu_id"] for i in result["items"]] == ["2", "0", "1"]
    assert result["metrics"]["calls"] == 1
    assert [i["score"] for i in result["items"]] == [95, 88, 81]
    assert all(i["score_source"] == "llm" for i in result["items"])


@pytest.mark.parametrize("score", [-1, 101, 50.5, "85", True, None])
def test_invalid_ai_scores_fall_back_to_real_rule_scores(score):
    value = json.loads(valid())
    value["recommendations"][0]["score"] = score
    result = recommend(CANDIDATES, {}, CONFIG, Fake(json.dumps(value)))
    assert result["mode"] == "fallback"
    assert [i["score"] for i in result["items"]] == [50, 49, 48]
    assert all(i["score_source"] == "rules" for i in result["items"])
    assert result["metrics"]["discarded"] == 1


def test_missing_ai_score_never_silently_uses_rule_score_in_ai_mode():
    value = json.loads(valid())
    del value["recommendations"][0]["score"]
    result = recommend(CANDIDATES, {}, CONFIG, Fake(json.dumps(value)))
    assert result["mode"] == "fallback"
    assert all(i["score_source"] == "rules" for i in result["items"])


def test_ai_prompt_gets_attributes_without_hardcoded_score_anchors():
    fake = Fake(valid())
    recommend(CANDIDATES, {"slot": "lunch"}, CONFIG, fake)
    payload = fake.calls[0][0][1]
    prompt = json.loads(payload["input"][1]["content"])
    for candidate in prompt["candidates"]:
        assert "score" not in candidate and "rules" not in candidate
        assert candidate["attributes"]["protein"] == "egg"
    assert "0~100" in payload["input"][0]["content"]


def test_recommendations_are_ordered_by_validated_ai_score():
    value = json.loads(valid())
    for row, score in zip(value["recommendations"], [30, 92, 68]):
        row["score"] = score
    result = recommend(CANDIDATES, {}, CONFIG, Fake(json.dumps(value)))
    assert [i["score"] for i in result["items"]] == [92, 68, 30]


def test_non_json_retries_exactly_once_then_succeeds():
    fake = Fake("not JSON", valid())
    result = recommend(CANDIDATES, {}, CONFIG, fake)
    assert result["mode"] == "llm"
    assert len(fake.calls) == 2
    assert result["metrics"]["failures"] == 1


def test_two_non_json_replies_fall_back():
    fake = Fake("bad", "bad again")
    result = recommend(CANDIDATES, {}, CONFIG, fake)
    assert result["mode"] == "fallback"
    assert len(fake.calls) == 2
    assert result["metrics"] == {"calls": 2, "failures": 2, "discarded": 0, "fallbacks": 1}


@pytest.mark.parametrize("reply", [
    valid(("not-allowed", "0", "1")), valid(("0", "0", "1")),
    '{"recommendations":[{"menu_id":"0","reason":null}]}',
    '{"recommendations":[{"menu_id":0,"reason":"test"}]}',
    '{"recommendations":null}', 'null', '[]',
])
def test_invalid_contract_falls_back_without_retry(reply):
    fake = Fake(reply)
    result = recommend(CANDIDATES, {}, CONFIG, fake)
    assert result["mode"] == "fallback"
    assert len(result["items"]) == 3
    assert len(fake.calls) == 1
    assert result["metrics"]["failures"] == 1


def test_timeout_falls_back_without_exposing_error_or_key():
    result = recommend(CANDIDATES, {}, CONFIG, Fake(TimeoutError("fake-test-key")))
    assert len(result["items"]) == 3
    assert "fake-test-key" not in json.dumps(result)


def test_empty_candidates_does_not_call_llm():
    fake = Fake()
    result = recommend([], {}, CONFIG, fake)
    assert result["items"] == []
    assert result["mode"] == "empty"
    assert fake.calls == []


def test_api_key_not_in_config_repr():
    assert "fake-test-key" not in repr(CONFIG)


def test_invalid_url_configuration_falls_back():
    fake = Fake()
    result = recommend(CANDIDATES, {}, LLMConfig("fake", "https://[invalid", "model"), fake)
    assert result["mode"] == "fallback"
    assert fake.calls == []


def test_deeply_nested_json_falls_back_without_crash():
    fake = Fake("[" * 20000 + "]" * 20000)
    assert recommend(CANDIDATES, {}, CONFIG, fake)["mode"] == "fallback"


def test_exhausted_global_budget_never_calls_transport():
    fake = Fake()
    result = recommend(CANDIDATES, {}, CONFIG, fake, budget=lambda: False)
    assert result["reason"] == "budget_exhausted"
    assert result["metrics"]["calls"] == 0
    assert fake.calls == []


def gateway(monkeypatch, response):
    from app import llm
    calls = []
    class Reply:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, size): return json.dumps(response).encode()[:size]
    class Opener:
        def open(self, req, timeout):
            calls.append((req, timeout))
            return Reply()
    monkeypatch.setattr(llm.request, "build_opener", lambda *args: Opener())
    return calls


def completed(text):
    return {"status":"completed", "output":[
        {"type":"reasoning", "summary":[]},
        {"type":"message", "role":"assistant", "content":[{"type":"output_text", "text":text}]}]}


def test_chatkhu_uses_responses_endpoint_and_payload(monkeypatch):
    calls = gateway(monkeypatch, completed(valid()))
    result = recommend(CANDIDATES, {}, CONFIG)
    req, timeout = calls[0]
    assert req.full_url == "https://example.invalid/v1/responses"
    payload = json.loads(req.data)
    assert "input" in payload and "messages" not in payload
    assert payload["reasoning"] == {"effort":"low"}
    assert payload["store"] is False
    assert "temperature" not in payload
    assert req.get_header("Authorization") == "Bearer fake-test-key"
    assert result["mode"] == "llm"


def test_responses_combines_output_text_parts_and_ignores_reasoning(monkeypatch):
    text = valid()
    response = completed(text[:30])
    response["output"][1]["content"].append({"type":"output_text","text":text[30:]})
    gateway(monkeypatch, response)
    assert recommend(CANDIDATES, {}, CONFIG)["mode"] == "llm"


@pytest.mark.parametrize("response", [
    {"status":"incomplete","output":completed(valid())["output"]},
    {"status":"failed","error":{"message":"fake-test-key"},"output":[]},
    {"status":"completed","output":[{"type":"message","role":"assistant","content":[{"type":"refusal","refusal":"no"}]}]},
    {"status":"completed","output":None},
])
def test_bad_responses_envelope_falls_back(monkeypatch, response):
    gateway(monkeypatch, response)
    result = recommend(CANDIDATES, {}, CONFIG)
    assert result["mode"] == "fallback"
    assert result["metrics"]["calls"] == 1
    assert "fake-test-key" not in json.dumps(result)


def test_empty_dotenv_key_disables_stale_shell_key(tmp_path, monkeypatch):
    envfile=tmp_path/".env"
    envfile.write_text("FACTCHAT_API_KEY=\n",encoding="utf-8")
    monkeypatch.setenv("FACTCHAT_API_KEY", "fake-stale-key")
    config=LLMConfig.from_env(envfile)
    assert config.api_key == ""


def test_missing_dotenv_uses_container_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTCHAT_API_KEY", "fake-container-key")
    assert LLMConfig.from_env(tmp_path / "missing.env").api_key == "fake-container-key"


def test_dotenv_key_is_used_in_actual_authorization_header(tmp_path, monkeypatch):
    envfile = tmp_path / ".env"
    envfile.write_text("FACTCHAT_API_KEY=fake-new-key\n", encoding="utf-8")
    monkeypatch.setenv("FACTCHAT_API_KEY", "fake-old-key")
    calls = gateway(monkeypatch, completed(valid()))
    result = recommend(CANDIDATES, {}, LLMConfig.from_env(envfile))
    assert result["mode"] == "llm"
    assert calls[0][0].get_header("Authorization") == "Bearer fake-new-key"


def test_compose_does_not_interpolate_key_from_stale_shell(tmp_path, monkeypatch):
    import os
    import shutil
    import subprocess
    from pathlib import Path
    docker = shutil.which("docker")
    if not docker:
        pytest.skip("Docker CLI is required to resolve Compose configuration")
    if subprocess.run([docker, "compose", "version"], capture_output=True).returncode:
        pytest.skip("Docker Compose plugin is required to resolve configuration")
    source = Path(__file__).resolve().parents[1] / "compose.yaml"
    shutil.copyfile(source, tmp_path / "compose.yaml")
    (tmp_path / ".env").write_text("FACTCHAT_API_KEY=fake-new-file-key\nLLM_MODEL=file-model\n", encoding="utf-8")
    monkeypatch.setenv("FACTCHAT_API_KEY", "fake-old-shell-key")
    monkeypatch.setenv("LLM_MODEL", "old-shell-model")
    result = subprocess.run([docker, "compose", "config", "--format", "json"],
                            cwd=tmp_path, env=dict(os.environ), capture_output=True, text=True, check=True)
    environment = json.loads(result.stdout)["services"]["web"]["environment"]
    assert environment["FACTCHAT_API_KEY"] == "fake-new-file-key"
    assert environment["LLM_MODEL"] == "file-model"
