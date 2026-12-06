from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from backend.generation import llm


@pytest.fixture
def completions(monkeypatch):
    client = MagicMock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(
            finish_reason="stop", message=SimpleNamespace(content="Answer"),
        )],
    )
    monkeypatch.setattr(llm, "get_openai_client", lambda: client)
    return client.chat.completions.create


def test_default_reasoning_model_uses_supported_parameters(monkeypatch, completions):
    monkeypatch.setattr(llm.settings, "LLM_MODEL", "gpt-6-luna")
    monkeypatch.setattr(llm.settings, "LLM_REASONING_EFFORT", "low")
    monkeypatch.setattr(llm.settings, "LLM_MAX_COMPLETION_TOKENS", 1536)

    assert llm.generate_response("Question", "Instructions") == "Answer"

    completions.assert_called_once_with(
        model="gpt-6-luna",
        messages=[
            {"role": "system", "content": "Instructions"},
            {"role": "user", "content": "Question"},
        ],
        reasoning_effort="low",
        max_completion_tokens=1536,
    )


def test_legacy_model_preserves_temperature_and_token_limit(completions):
    assert llm.generate_response(
        "Score the answer", model="legacy-chat-model", temperature=0.0, max_tokens=50,
    ) == "Answer"

    completions.assert_called_once_with(
        model="legacy-chat-model",
        messages=[{"role": "user", "content": "Score the answer"}],
        temperature=0.0,
        max_tokens=50,
    )


def test_completion_at_token_limit_is_rejected(completions):
    completions.return_value.choices[0].finish_reason = "length"

    with pytest.raises(RuntimeError, match="reached the completion token limit"):
        llm.generate_response("Question")
