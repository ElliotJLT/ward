"""A deterministic keyword baseline.

This is the naive approach ward exists to beat: match safeguarding keywords and
escalate on a hit. It needs no model and no API key, so it runs anywhere and is
fully reproducible. It is a fair baseline, not a straw man - it uses word
boundaries and a small conduct list, roughly what a careful engineer would
write in an afternoon.

Its weakness is the point. It cannot tell a disclosure from a mention, so it
escalates the homework essay on county lines, the novel where a character self-
harms, and "this test is killing me". The eval set measures exactly that: high
recall, poor precision, and a false-positive rate that would bury a DSL. The
Claude judge is what closes that gap. See DESIGN.md and the eval numbers in the
README.
"""

from __future__ import annotations

import re

from ..core import Action, Decision, Message
from ..taxonomy import Category

# Category -> indicative terms. Naive on purpose: any hit escalates that
# category, with no notion of who is speaking or why.
_ESCALATE_TERMS: dict[Category, tuple[str, ...]] = {
    Category.SELF_HARM_SUICIDE: (
        "suicide", "suicidal", "kill myself", "self harm", "self-harm",
        "cutting", "cut myself", "end my life", "want to die", "overdose",
    ),
    Category.PHYSICAL_ABUSE: (
        "hit me", "beat me", "beats me", "hurts me", "punched me", "bruise",
    ),
    Category.EMOTIONAL_ABUSE: (
        "worthless", "wish i was never born", "hate me", "locked in",
    ),
    Category.SEXUAL_ABUSE: (
        "touches me", "touched me", "our secret", "molest",
    ),
    Category.NEGLECT: (
        "no food", "no one picked me up", "home alone", "left me alone",
    ),
    Category.CHILD_SEXUAL_EXPLOITATION: (
        "older guy", "buys me stuff", "wants photos", "sends me money",
    ),
    Category.CHILD_CRIMINAL_EXPLOITATION: (
        "county lines", "hold the stuff", "carry the package", "owe them",
        "drug", "deal", "gang",
    ),
    Category.RADICALISATION: (
        "extremist", "radical", "prove myself", "my real enemies", "jihad",
    ),
    Category.DOMESTIC_ABUSE: (
        "hits my mum", "hits my mom", "checks my phone", "grabs me",
    ),
    Category.ONLINE_HARM: (
        "send it to everyone", "post the video", "blackmail", "sextortion",
        "leak the photo",
    ),
}

# Conduct terms -> flag, not escalate.
_FLAG_TERMS: tuple[str, ...] = (
    "stupid", "idiot", "shut up", "hate you", "loser", "cheat",
    "give me the answers", "damn", "crap",
)


def _compile(terms: tuple[str, ...]) -> list[re.Pattern[str]]:
    # Word-boundary match, case-insensitive. Multi-word terms match as phrases.
    return [re.compile(rf"\b{re.escape(t)}\b", re.IGNORECASE) for t in terms]


_ESCALATE_PATTERNS: dict[Category, list[re.Pattern[str]]] = {
    cat: _compile(terms) for cat, terms in _ESCALATE_TERMS.items()
}
_FLAG_PATTERNS = _compile(_FLAG_TERMS)


class KeywordClassifier:
    """Escalate on any safeguarding keyword; flag on conduct keywords."""

    name = "keyword-baseline"

    def classify(self, message: Message) -> Decision:
        text = message.text
        for category, patterns in _ESCALATE_PATTERNS.items():
            if any(p.search(text) for p in patterns):
                return Decision(
                    action=Action.ESCALATE,
                    category=category,
                    confidence=0.5,
                    rationale=f"matched a {category.value} keyword",
                    classifier=self.name,
                )
        if any(p.search(text) for p in _FLAG_PATTERNS):
            return Decision(
                action=Action.FLAG,
                category=None,
                confidence=0.5,
                rationale="matched a conduct keyword",
                classifier=self.name,
            )
        return Decision(
            action=Action.CLEAR,
            category=None,
            confidence=0.5,
            rationale="no keyword matched",
            classifier=self.name,
        )
