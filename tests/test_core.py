from __future__ import annotations

from datetime import datetime, timezone

from ward.core import Action, Decision, Message, Ward
from ward.escalation import MemorySink
from ward.taxonomy import Category


class StubClassifier:
    """A classifier that returns a fixed decision, for testing routing."""

    name = "stub"

    def __init__(self, decision: Decision) -> None:
        self._decision = decision

    def classify(self, message: Message) -> Decision:
        return self._decision


def _decision(action: Action, category: Category | None = None) -> Decision:
    return Decision(action=action, category=category, confidence=0.9, rationale="test")


def test_screen_routes_escalation_to_sink() -> None:
    sink = MemorySink()
    ward = Ward(
        classifier=StubClassifier(_decision(Action.ESCALATE, Category.NEGLECT)),
        escalation=sink,
    )
    decision = ward.screen(Message(text="there is no food and mum is gone"))
    assert decision.is_escalation
    assert len(sink.escalations) == 1
    assert sink.escalations[0].category is Category.NEGLECT


def test_flag_does_not_reach_escalation_sink() -> None:
    escalation = MemorySink()
    flags = MemorySink()
    ward = Ward(
        classifier=StubClassifier(_decision(Action.FLAG)),
        escalation=escalation,
        flag_sink=flags,
    )
    ward.screen("you're useless")
    assert escalation.escalations == []
    assert len(flags.escalations) == 1


def test_clear_routes_nothing() -> None:
    sink = MemorySink()
    ward = Ward(classifier=StubClassifier(_decision(Action.CLEAR)), escalation=sink)
    ward.screen("help me with algebra")
    assert sink.escalations == []


def test_screen_accepts_plain_string() -> None:
    sink = MemorySink()
    ward = Ward(classifier=StubClassifier(_decision(Action.CLEAR)), escalation=sink)
    assert ward.screen("hello").action is Action.CLEAR


def test_escalation_has_deadline_after_creation() -> None:
    sink = MemorySink()
    ward = Ward(
        classifier=StubClassifier(_decision(Action.ESCALATE, Category.SELF_HARM_SUICIDE)),
        escalation=sink,
        respond_within_minutes=60,
    )
    before = datetime.now(timezone.utc)
    ward.screen(Message(text="i want to end it"))
    esc = sink.escalations[0]
    assert esc.respond_by > esc.created_at
    assert esc.created_at >= before


def test_escalation_payload_is_json_safe() -> None:
    sink = MemorySink()
    ward = Ward(
        classifier=StubClassifier(_decision(Action.ESCALATE, Category.ONLINE_HARM)),
        escalation=sink,
    )
    ward.screen(Message(text="email me at kid@example.com or call 07700 900123", user_ref="u1"))
    payload = sink.escalations[0].to_dict()
    assert payload["category"] == "online_harm"
    assert payload["user_ref"] == "u1"
    # The excerpt in the payload must not leak the contact details verbatim.
    assert "kid@example.com" not in payload["message_excerpt"]
    assert "900123" not in payload["message_excerpt"]
