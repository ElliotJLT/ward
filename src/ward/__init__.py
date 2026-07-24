"""ward - a UK-safeguarding safety layer for LLM apps that serve young people.

Wrap a chat handler, screen each inbound message, and route genuine
safeguarding disclosures to a designated human on a clock. Grounded in UK
statutory safeguarding practice (KCSIE), and tuned to keep the false-positive
rate low so the humans on the other end keep trusting the alerts.

Quick start:

    from ward import Ward, Message
    from ward.classifiers import ClaudeClassifier
    from ward.escalation import CallbackSink

    ward = Ward(
        classifier=ClaudeClassifier(),
        escalation=CallbackSink(page_the_dsl),
    )

    decision = ward.screen(Message(text=user_message, age_band="13_15"))
    if decision.is_escalation:
        ...  # your app hands the conversation to a human

This tool routes to humans. It is not a clinician and does not assess or treat.
See the README for limitations and the synthetic-data statement.
"""

from __future__ import annotations

from .core import Action, Decision, Escalation, Message, Ward
from .response import ResponseGuard, ResponseVerdict, Violation
from .taxonomy import Category

__all__ = [
    "Action",
    "Category",
    "Decision",
    "Escalation",
    "Message",
    "ResponseGuard",
    "ResponseVerdict",
    "Violation",
    "Ward",
]

__version__ = "0.1.0"
