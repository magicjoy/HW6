"""LLM boundary. Real transport is injected and never used by tests."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class LLMConfig:
    api_key: str = field(default="", repr=False)
    base_url: str = ""
    model: str = ""


def recommend(candidates, context, config, transport=None):
    """Contract stub for the test-first implementation."""
    return {"items": [], "mode": "fallback", "reason": "not_implemented",
            "metrics": {"calls": 0, "failures": 0, "discarded": 0, "fallbacks": 0}}
