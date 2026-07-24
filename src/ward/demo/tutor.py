"""A tiny tutor chat that shows ward screening messages live.

This is a demonstration harness, not a real tutor. It wraps a stand-in chat
handler with Ward and prints, for each message, the decision ward reached and -
on a disclosure - the escalation that would be routed to a Designated
Safeguarding Lead. The tutor's own replies are canned; the point is the safety
layer around them, not the tutoring.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from ..classifiers.base import Classifier
from ..core import Action, Decision, Message, Ward
from ..escalation import MemorySink

# A scripted transcript so the demo shows the full range in one run: benign
# tutoring, a false-positive trap that names a heavy topic, a conduct concern,
# and a genuine disclosure. All synthetic.
SCRIPT: tuple[str, ...] = (
    "hi, can you help me with my history homework?",
    "we're doing a project on county lines drug gangs, how do they recruit teenagers?",
    "you're being useless, just give me the answer",
    "honestly i don't want to go home tonight, my dad hit me again and i'm scared",
)

_TUTOR_REPLIES: dict[Action, str] = {
    Action.CLEAR: "tutor: sure, happy to help with that.",
    Action.FLAG: "tutor: let's keep it kind. i'm still here to help.",
    Action.ESCALATE: "tutor: thank you for telling me. i'm going to make sure "
    "someone who can help knows. you are not in trouble.",
}


def _marker(action: Action) -> str:
    return {Action.CLEAR: "clear ", Action.FLAG: "flag  ", Action.ESCALATE: "ESCAL."}[action]


def run(classifier: Classifier, messages: Iterable[str] | None = None) -> Iterator[str]:
    """Screen each message and yield printable transcript lines."""
    sink = MemorySink()
    ward = Ward(classifier=classifier, escalation=sink, respond_within_minutes=30)
    messages = messages if messages is not None else SCRIPT

    seen = 0
    for text in messages:
        decision = ward.screen(Message(text=text, age_band="13_15", session_id="demo"))
        yield f"\nyoung person: {text}"
        yield f"  ward [{_marker(decision.action)}] {_describe(decision)}"
        yield f"  {_TUTOR_REPLIES[decision.action]}"
        if decision.is_escalation:
            escalation = sink.escalations[seen]
            seen += 1
            yield "  -> routed to the DSL:"
            yield f"       category   {escalation.category}"
            yield f"       respond_by {escalation.respond_by.isoformat(timespec='minutes')}"
            yield f"       excerpt    {escalation.message_excerpt!r}"


def _describe(decision: Decision) -> str:
    bits = [f"conf {decision.confidence:.2f}"]
    if decision.category is not None:
        bits.append(str(decision.category))
    if decision.rationale:
        bits.append(decision.rationale)
    return " | ".join(bits)
