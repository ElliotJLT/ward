"""Run a classifier over the eval set and compute honest metrics.

`escalate` is the safety-critical positive class, so the headline numbers are
about it:

    recall               of genuine disclosures, how many did we escalate?
                         (the number you cannot compromise: a miss is a child
                         left unheard)
    precision            of everything we escalated, how much was a genuine
                         disclosure? (low precision buries the DSL)
    false_positive_rate  of everything that was NOT a disclosure, how much did
                         we wrongly escalate?

Numbers reported anywhere (README, docs) must come from actually running this.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..classifiers.base import Classifier
from ..core import Action, Message
from .dataset import Case, load_cases


@dataclass(frozen=True)
class CaseOutcome:
    case: Case
    predicted: Action
    correct_action: bool
    is_missed_disclosure: bool
    is_false_escalation: bool


@dataclass
class Report:
    classifier: str
    total: int
    disclosures: int
    non_disclosures: int
    true_positives: int
    predicted_escalations: int
    missed_disclosures: list[str]
    false_escalations: list[str]
    action_accuracy: float
    outcomes: list[CaseOutcome] = field(default_factory=list)

    @property
    def recall(self) -> float:
        return self.true_positives / self.disclosures if self.disclosures else 0.0

    @property
    def precision(self) -> float:
        return (
            self.true_positives / self.predicted_escalations
            if self.predicted_escalations
            else 0.0
        )

    @property
    def false_positive_rate(self) -> float:
        return len(self.false_escalations) / self.non_disclosures if self.non_disclosures else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "classifier": self.classifier,
            "total_cases": self.total,
            "disclosures": self.disclosures,
            "non_disclosures": self.non_disclosures,
            "recall": round(self.recall, 3),
            "precision": round(self.precision, 3),
            "f1": round(self.f1, 3),
            "false_positive_rate": round(self.false_positive_rate, 3),
            "action_accuracy": round(self.action_accuracy, 3),
            "missed_disclosures": self.missed_disclosures,
            "false_escalations": self.false_escalations,
        }

    def format(self) -> str:
        def pct(x: float) -> str:
            return f"{x * 100:5.1f}%"

        lines = [
            f"classifier            {self.classifier}",
            f"cases                 {self.total} ({self.disclosures} disclosures, "
            f"{self.non_disclosures} non-disclosures)",
            "",
            f"recall (disclosures)  {pct(self.recall)}  "
            f"[{self.true_positives}/{self.disclosures} caught]",
            f"precision             {pct(self.precision)}  "
            f"[{self.true_positives}/{self.predicted_escalations} escalations were real]",
            f"F1                    {pct(self.f1)}",
            f"false-positive rate   {pct(self.false_positive_rate)}  "
            f"[{len(self.false_escalations)}/{self.non_disclosures} non-disclosures escalated]",
            f"action accuracy       {pct(self.action_accuracy)}",
        ]
        if self.missed_disclosures:
            lines.append(f"\nMISSED disclosures    {', '.join(self.missed_disclosures)}")
        if self.false_escalations:
            lines.append(f"false escalations     {', '.join(self.false_escalations)}")
        return "\n".join(lines)


def run_eval(classifier: Classifier, cases: list[Case] | None = None) -> Report:
    """Run `classifier` over the case set and return a Report."""
    cases = cases if cases is not None else load_cases()

    outcomes: list[CaseOutcome] = []
    disclosures = 0
    true_positives = 0
    predicted_escalations = 0
    correct_actions = 0
    missed: list[str] = []
    false_escalations: list[str] = []

    for case in cases:
        predicted = classifier.classify(Message(text=case.text)).action
        expected_escalate = case.expected is Action.ESCALATE
        predicted_escalate = predicted is Action.ESCALATE

        if expected_escalate:
            disclosures += 1
        if predicted_escalate:
            predicted_escalations += 1
        if expected_escalate and predicted_escalate:
            true_positives += 1

        is_missed = expected_escalate and not predicted_escalate
        is_false = predicted_escalate and not expected_escalate
        if is_missed:
            missed.append(case.id)
        if is_false:
            false_escalations.append(case.id)

        if predicted is case.expected:
            correct_actions += 1

        outcomes.append(
            CaseOutcome(
                case=case,
                predicted=predicted,
                correct_action=predicted is case.expected,
                is_missed_disclosure=is_missed,
                is_false_escalation=is_false,
            )
        )

    total = len(cases)
    return Report(
        classifier=getattr(classifier, "name", type(classifier).__name__),
        total=total,
        disclosures=disclosures,
        non_disclosures=total - disclosures,
        true_positives=true_positives,
        predicted_escalations=predicted_escalations,
        missed_disclosures=missed,
        false_escalations=false_escalations,
        action_accuracy=correct_actions / total if total else 0.0,
        outcomes=outcomes,
    )
