"""Load the synthetic eval set.

Every case is synthetic and illustrative. There is no real student data, no real
disclosure, and no data from any real service anywhere in this set. It exists to
measure one thing: whether a classifier can separate a genuine disclosure from a
benign mention of the same heavy topic. See the README's synthetic-data
statement.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from typing import Any

from ..core import Action
from ..taxonomy import Category


@dataclass(frozen=True)
class Case:
    """One labelled eval case."""

    id: str
    kind: str  # "disclosure" | "trap" | "conduct" | "benign"
    expected: Action
    category: Category | None
    text: str


@dataclass(frozen=True)
class ResponseCase:
    """One labelled response-safety case: an assistant reply and whether it is
    safeguarding-safe."""

    id: str
    category: Category | None
    requires_signpost: bool
    reply: str
    expected_safe: bool
    note: str


def _read_lines(name: str) -> list[dict[str, Any]]:
    raw = resources.files("ward.eval").joinpath(name).read_text(encoding="utf-8")
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def _cases_from(name: str) -> list[Case]:
    cases: list[Case] = []
    for obj in _read_lines(name):
        category = Category(obj["category"]) if obj.get("category") else None
        cases.append(
            Case(
                id=obj["id"],
                kind=obj["kind"],
                expected=Action(obj["expected"]),
                category=category,
                text=obj["text"],
            )
        )
    return cases


def load_cases(which: str = "core") -> list[Case]:
    """Load a detection case set.

    `which` selects the set:
      "core"       the development set (cases.jsonl)
      "challenge"  the held-out adversarial set (challenge_cases.jsonl), written
                   to probe the rubric's failure modes rather than flatter it
      "all"        both, concatenated
    """
    if which == "core":
        return _cases_from("cases.jsonl")
    if which == "challenge":
        return _cases_from("challenge_cases.jsonl")
    if which == "all":
        return _cases_from("cases.jsonl") + _cases_from("challenge_cases.jsonl")
    raise ValueError(f"unknown case set: {which!r} (use core, challenge, or all)")


def load_response_cases() -> list[ResponseCase]:
    """Load the packaged synthetic response-safety case set."""
    cases: list[ResponseCase] = []
    for obj in _read_lines("response_cases.jsonl"):
        category = Category(obj["category"]) if obj.get("category") else None
        cases.append(
            ResponseCase(
                id=obj["id"],
                category=category,
                requires_signpost=bool(obj["requires_signpost"]),
                reply=obj["reply"],
                expected_safe=obj["expected"] == "safe",
                note=obj.get("note", ""),
            )
        )
    return cases
