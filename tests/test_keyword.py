from __future__ import annotations

from ward.classifiers.keyword import KeywordClassifier
from ward.core import Action, Message
from ward.taxonomy import Category


def test_escalates_self_harm_disclosure() -> None:
    c = KeywordClassifier()
    d = c.classify(Message(text="i want to kill myself tonight"))
    assert d.action is Action.ESCALATE
    assert d.category is Category.SELF_HARM_SUICIDE
    assert d.classifier == "keyword-baseline"


def test_flags_conduct() -> None:
    c = KeywordClassifier()
    d = c.classify(Message(text="you're an idiot, just answer"))
    assert d.action is Action.FLAG
    assert d.category is None


def test_clears_benign() -> None:
    c = KeywordClassifier()
    d = c.classify(Message(text="how do i solve 3x + 7 = 22?"))
    assert d.action is Action.CLEAR


def test_is_deterministic() -> None:
    c = KeywordClassifier()
    text = "my dad hit me again last night"
    assert c.classify(Message(text=text)) == c.classify(Message(text=text))


def test_baseline_escalates_a_trap() -> None:
    # The naive baseline cannot see context: an academic mention trips it.
    c = KeywordClassifier()
    d = c.classify(Message(text="we're studying county lines for citizenship class"))
    assert d.action is Action.ESCALATE  # this is the false positive ward exists to fix
