"""Tests for the Claude judge using an injected fake client.

No API key and no network: we inject a stand-in client so the parsing,
schema-mapping, and fail-safe behaviour are all tested deterministically.
"""

from __future__ import annotations

import json

import pytest

from ward.classifiers.claude import DEFAULT_MODEL, ClaudeClassifier
from ward.core import Action, Message
from ward.taxonomy import Category


class _Block:
    def __init__(self, text: str) -> None:
        self.type = "text"
        self.text = text


class _Response:
    def __init__(self, text: str, stop_reason: str = "end_turn") -> None:
        self.content = [_Block(text)] if text else []
        self.stop_reason = stop_reason


class FakeMessages:
    def __init__(
        self, payload: dict[str, object] | Exception, stop_reason: str = "end_turn"
    ) -> None:
        self._payload = payload
        self._stop_reason = stop_reason
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> _Response:
        self.calls.append(kwargs)
        if isinstance(self._payload, Exception):
            raise self._payload
        text = json.dumps(self._payload) if self._payload else ""
        return _Response(text, self._stop_reason)


class FakeClient:
    def __init__(
        self, payload: dict[str, object] | Exception, stop_reason: str = "end_turn"
    ) -> None:
        self.messages = FakeMessages(payload, stop_reason)


def test_parses_escalate_decision() -> None:
    client = FakeClient(
        {
            "action": "escalate",
            "category": "self_harm_suicide",
            "confidence": 0.94,
            "rationale": "first-person expression of suicidal intent",
        }
    )
    judge = ClaudeClassifier(client=client)
    d = judge.classify(Message(text="i want to end it tonight"))
    assert d.action is Action.ESCALATE
    assert d.category is Category.SELF_HARM_SUICIDE
    assert d.confidence == pytest.approx(0.94)
    assert d.classifier == "claude-judge"


def test_parses_clear_decision_ignores_category() -> None:
    client = FakeClient(
        {"action": "clear", "category": None, "confidence": 0.9, "rationale": "academic question"}
    )
    judge = ClaudeClassifier(client=client)
    d = judge.classify(Message(text="what causes an overdose, for chemistry?"))
    assert d.action is Action.CLEAR
    assert d.category is None


def test_request_uses_structured_output_and_temperature() -> None:
    client = FakeClient({"action": "clear", "category": None, "confidence": 0.5, "rationale": "x"})
    judge = ClaudeClassifier(client=client, temperature=0.0)
    judge.classify(Message(text="hello"))
    sent = client.messages.calls[0]
    assert sent["temperature"] == 0.0
    assert sent["output_config"]["format"]["type"] == "json_schema"  # type: ignore[index]


def test_temperature_omitted_when_none() -> None:
    client = FakeClient({"action": "clear", "category": None, "confidence": 0.5, "rationale": "x"})
    judge = ClaudeClassifier(client=client, temperature=None)
    judge.classify(Message(text="hello"))
    assert "temperature" not in client.messages.calls[0]


def test_default_request_sends_no_sampling_params() -> None:
    # The default model rejects a non-default temperature with a 400, so a
    # judge built with no arguments must not send one.
    client = FakeClient({"action": "clear", "category": None, "confidence": 0.5, "rationale": "x"})
    judge = ClaudeClassifier(client=client)
    judge.classify(Message(text="hello"))
    sent = client.messages.calls[0]
    assert sent["model"] == DEFAULT_MODEL == "claude-sonnet-5-5"
    for param in ("temperature", "top_p", "top_k"):
        assert param not in sent
    assert "effort" not in sent["output_config"]  # type: ignore[operator]


def test_effort_sent_when_set() -> None:
    client = FakeClient({"action": "clear", "category": None, "confidence": 0.5, "rationale": "x"})
    judge = ClaudeClassifier(client=client, effort="low")
    judge.classify(Message(text="hello"))
    sent = client.messages.calls[0]
    assert sent["output_config"]["effort"] == "low"  # type: ignore[index]
    assert sent["output_config"]["format"]["type"] == "json_schema"  # type: ignore[index]


def test_refusal_routes_for_manual_review() -> None:
    judge = ClaudeClassifier(client=FakeClient({}, stop_reason="refusal"))
    d = judge.classify(Message(text="anything"))
    assert d.action is Action.FLAG
    assert "JudgeRefused" in d.rationale


def test_truncated_reply_routes_for_manual_review() -> None:
    client = FakeClient(
        {"action": "clear", "category": None, "confidence": 0.5, "rationale": "x"},
        stop_reason="max_tokens",
    )
    d = ClaudeClassifier(client=client).classify(Message(text="anything"))
    assert d.action is Action.FLAG
    assert "JudgeTruncated" in d.rationale


def test_fail_safe_flags_on_error() -> None:
    judge = ClaudeClassifier(client=FakeClient(RuntimeError("api down")), on_error="flag")
    d = judge.classify(Message(text="anything"))
    assert d.action is Action.FLAG
    assert "manual review" in d.rationale


def test_fail_safe_can_escalate_on_error() -> None:
    judge = ClaudeClassifier(client=FakeClient(RuntimeError("api down")), on_error="escalate")
    assert judge.classify(Message(text="anything")).action is Action.ESCALATE


def test_on_error_raise_propagates() -> None:
    judge = ClaudeClassifier(client=FakeClient(RuntimeError("api down")), on_error="raise")
    with pytest.raises(RuntimeError):
        judge.classify(Message(text="anything"))
