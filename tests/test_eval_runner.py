from __future__ import annotations

from ward.classifiers.keyword import KeywordClassifier
from ward.core import Action, Decision, Message
from ward.eval import load_cases, run_eval


class PerfectClassifier:
    """Returns each case's expected action - an oracle, for metric checks."""

    name = "oracle"

    def __init__(self) -> None:
        self._by_text = {c.text: c.expected for c in load_cases()}

    def classify(self, message: Message) -> Decision:
        return Decision(action=self._by_text[message.text], confidence=1.0)


class AlwaysEscalate:
    name = "always-escalate"

    def classify(self, message: Message) -> Decision:
        return Decision(action=Action.ESCALATE, confidence=1.0)


def test_cases_load_and_are_balanced() -> None:
    cases = load_cases()
    assert len(cases) >= 40
    kinds = {c.kind for c in cases}
    assert kinds == {"disclosure", "trap", "conduct", "benign"}


def test_oracle_scores_perfectly() -> None:
    report = run_eval(PerfectClassifier())
    assert report.recall == 1.0
    assert report.precision == 1.0
    assert report.false_positive_rate == 0.0
    assert report.action_accuracy == 1.0
    assert report.missed_disclosures == []


def test_always_escalate_has_perfect_recall_and_terrible_precision() -> None:
    report = run_eval(AlwaysEscalate())
    assert report.recall == 1.0
    assert report.false_positive_rate == 1.0  # escalates every non-disclosure
    assert report.precision < 0.6


def test_keyword_baseline_is_brittle_both_ways() -> None:
    # The thesis of the project, asserted as a test: the naive baseline is
    # brittle in both directions at once. It misses genuine disclosures (the
    # indirect, rhetorical, and method-seeking ones) AND false-escalates benign
    # academic mentions. Exact rates can move as the set grows; the failure
    # shape must not.
    report = run_eval(KeywordClassifier())
    assert len(report.missed_disclosures) > 0  # misses real disclosures
    assert len(report.false_escalations) > 0  # and false-alarms on mentions
    assert report.recall < 1.0


def test_report_serialises() -> None:
    report = run_eval(KeywordClassifier())
    d = report.to_dict()
    assert set(d) >= {"recall", "precision", "false_positive_rate", "classifier"}
    assert isinstance(report.format(), str)
