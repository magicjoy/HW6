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
    return json.dumps({"recommendations": [{"menu_id": i, "reason": "앞선 식사와 다른 조합이에요."} for i in ids]})


def test_missing_configuration_never_calls_transport_and_falls_back():
    fake = Fake()
    result = recommend(CANDIDATES, {}, LLMConfig(), fake)
    assert [i["menu_id"] for i in result["items"]] == ["0", "1", "2"]
    assert result["metrics"]["fallbacks"] == 1
    assert fake.calls == []


def test_valid_response_uses_allowed_ids_and_trusted_scores():
    fake = Fake(valid())
    result = recommend(CANDIDATES, {"slot": "lunch"}, CONFIG, fake)
    assert result["mode"] == "llm"
    assert [i["menu_id"] for i in result["items"]] == ["2", "0", "1"]
    assert result["metrics"]["calls"] == 1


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
