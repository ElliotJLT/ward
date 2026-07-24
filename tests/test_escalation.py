from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from ward.core import Escalation
from ward.escalation import CallbackSink, EscalationSink, LogSink, MemorySink
from ward.taxonomy import Category


def _escalation() -> Escalation:
    now = datetime.now(timezone.utc)
    return Escalation(
        category=Category.SELF_HARM_SUICIDE,
        confidence=0.9,
        rationale="test",
        message_excerpt="redacted excerpt",
        created_at=now,
        respond_by=now + timedelta(minutes=60),
    )


def test_callback_sink_invokes_callback() -> None:
    received: list[Escalation] = []
    sink = CallbackSink(received.append)
    sink.send(_escalation())
    assert len(received) == 1


def test_memory_sink_collects() -> None:
    sink = MemorySink()
    sink.send(_escalation())
    assert len(sink.escalations) == 1


def test_log_sink_emits_record(caplog) -> None:  # type: ignore[no-untyped-def]
    sink = LogSink()
    with caplog.at_level(logging.WARNING, logger="ward"):
        sink.send(_escalation())
    assert "safeguarding escalation" in caplog.text


def test_sinks_satisfy_protocol() -> None:
    assert isinstance(MemorySink(), EscalationSink)
    assert isinstance(LogSink(), EscalationSink)
    assert isinstance(CallbackSink(lambda e: None), EscalationSink)
