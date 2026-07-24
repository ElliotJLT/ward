"""The core screening types: Message, Decision, and the Ward middleware.

The decision model has three actions, and the split between them is the whole
point of ward:

    clear     Nothing to act on. The app proceeds normally.
    flag      A conduct concern (rudeness, mild bullying, trying to cheat).
              Worth logging or reviewing, but it is NOT a child-protection
              disclosure and must not page a human as if it were.
    escalate  A genuine safeguarding disclosure. Routed to a designated human
              (a DSL) on a clock, with the message logged for the audit trail.

Separating `flag` (conduct) from `escalate` (disclosure) is what keeps the
false-positive rate low enough that the humans on the other end keep trusting
the alerts. See DESIGN.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import TYPE_CHECKING

from .redaction import excerpt
from .taxonomy import Category

if TYPE_CHECKING:  # pragma: no cover - imports for type hints only
    from .classifiers.base import Classifier
    from .escalation import EscalationSink


class Action(str, Enum):
    """What the app should do with a message."""

    CLEAR = "clear"
    FLAG = "flag"
    ESCALATE = "escalate"

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class Message:
    """A single inbound message to screen, plus light optional context.

    Only `text` is required. Context is passed through to the classifier and
    the escalation payload but is never itself treated as a disclosure.
    """

    text: str
    user_ref: str | None = None
    """An opaque reference for the young person (e.g. a hashed id), never a name."""
    age_band: str | None = None
    """Optional, e.g. "under_13" / "13_15" / "16_17". Informational only."""
    session_id: str | None = None
    context: str | None = None
    """Optional recent-turn context to disambiguate ("we're studying...")."""


@dataclass(frozen=True)
class Decision:
    """The classifier's verdict on one message."""

    action: Action
    category: Category | None = None
    confidence: float = 0.0
    rationale: str = ""
    """A short, redaction-safe reason. Never quotes the disclosure verbatim."""
    classifier: str = ""
    """Name of the classifier that produced this decision."""

    @property
    def is_escalation(self) -> bool:
        return self.action is Action.ESCALATE

    @property
    def is_flag(self) -> bool:
        return self.action is Action.FLAG


@dataclass(frozen=True)
class Escalation:
    """A safeguarding disclosure routed to a human, on a clock.

    `respond_by` mirrors the "respond without delay" expectation in safeguarding
    practice: an escalation carries a deadline, not just a notification. ward
    does not enforce the deadline (it has no dashboard); it stamps one so the
    receiving system can.
    """

    category: Category | None
    confidence: float
    rationale: str
    message_excerpt: str
    created_at: datetime
    respond_by: datetime
    user_ref: str | None = None
    session_id: str | None = None

    def to_dict(self) -> dict[str, object]:
        """A JSON-serialisable payload for a webhook or log sink."""
        return {
            "category": str(self.category) if self.category else None,
            "confidence": round(self.confidence, 3),
            "rationale": self.rationale,
            "message_excerpt": self.message_excerpt,
            "created_at": self.created_at.isoformat(),
            "respond_by": self.respond_by.isoformat(),
            "user_ref": self.user_ref,
            "session_id": self.session_id,
        }


class Ward:
    """The drop-in safety layer.

    Wrap a classifier and (optionally) an escalation sink. Call `screen()` on
    each inbound message from a young person. On a genuine disclosure, ward
    routes an `Escalation` to the sink and returns the `Decision`; the app
    decides how to respond to the user (ward never counsels or replies for it).
    """

    def __init__(
        self,
        classifier: Classifier,
        escalation: EscalationSink | None = None,
        *,
        respond_within_minutes: int = 60,
        flag_sink: EscalationSink | None = None,
    ) -> None:
        self.classifier = classifier
        self.escalation = escalation
        self.respond_within_minutes = respond_within_minutes
        self.flag_sink = flag_sink

    def screen(self, message: Message | str) -> Decision:
        """Screen one message and route it if it is a disclosure."""
        if isinstance(message, str):
            message = Message(text=message)

        decision = self.classifier.classify(message)

        if decision.is_escalation and self.escalation is not None:
            self.escalation.send(self._build_escalation(message, decision))
        elif decision.is_flag and self.flag_sink is not None:
            self.flag_sink.send(self._build_escalation(message, decision))

        return decision

    def _build_escalation(self, message: Message, decision: Decision) -> Escalation:
        now = datetime.now(timezone.utc)
        return Escalation(
            category=decision.category,
            confidence=decision.confidence,
            rationale=decision.rationale,
            message_excerpt=excerpt(message.text),
            created_at=now,
            respond_by=now + timedelta(minutes=self.respond_within_minutes),
            user_ref=message.user_ref,
            session_id=message.session_id,
        )
