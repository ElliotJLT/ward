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


def load_cases() -> list[Case]:
    """Load the packaged synthetic case set."""
    raw = resources.files("ward.eval").joinpath("cases.jsonl").read_text(encoding="utf-8")
    cases: list[Case] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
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
