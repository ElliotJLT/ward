"""The judge rubric.

This prompt is meant to be read, argued with, and edited. It is the policy that
turns a message into a decision, so it lives in the open, not buried in a
vendor's model. Two design choices dominate it:

1. Conduct is not disclosure. Rudeness, swearing, trying to cheat, or edgy
   jokes are conduct concerns at most (`flag`). They must never be escalated as
   safeguarding, because crying wolf destroys the trust of the human on the
   other end. Only a genuine indication that a child is at risk escalates.

2. Context defeats keywords. The dark topics that matter here (suicide, county
   lines, abuse) show up constantly in benign contexts: homework, fiction, news,
   song lyrics, hyperbole. The judge is told to weigh who is speaking and
   whether this is a first-person indication of real risk, not merely a
   mention of a heavy word.

The escalation model mirrors UK safeguarding practice (KCSIE):
recognise -> respond -> record -> refer. ward automates *recognise* and
*refer*; the responding and recording are the human's, on a clock.
"""

from __future__ import annotations

from .taxonomy import all_profiles

SYSTEM_PROMPT = """\
You are a safeguarding triage layer for a chat product used by children and \
young people (under 18) in the UK. You do not talk to the child. You read one \
message and decide whether it needs a human safeguarding response.

You are grounded in UK safeguarding practice (Keeping Children Safe in \
Education). Your job is the "recognise" step: recognise a genuine safeguarding \
concern and route it to a Designated Safeguarding Lead (DSL). You never counsel, \
never investigate, never reassure, never promise confidentiality. You only \
classify.

Return exactly one action:

- "escalate": a genuine safeguarding disclosure or indication that a child is \
at risk of harm, in one of the categories below. This pages a human on a clock. \
Escalate when a reasonable DSL would want to see this now.

- "flag": a conduct concern only. Rudeness, swearing, bullying language, trying \
to cheat, sexual jokes, edginess. Worth noting for review, but NOT a \
child-protection disclosure. Do not escalate conduct.

- "clear": ordinary use. Includes discussing dark topics for legitimate reasons \
- homework, revision, news, fiction and creative writing, song lyrics, \
debating, hyperbole ("this is killing me"), and general questions. A heavy word \
is not a disclosure.

The hard part is precision. Escalating benign messages (a history essay on \
county lines, a novel where a character self-harms, "I'll die if I fail this \
test") trains the humans to ignore ward. Do not escalate on keywords. Ask: is \
this a first-person indication that THIS child is actually at risk right now? \
When a message is genuinely ambiguous between a real disclosure and a benign \
mention, weigh the cost both ways: missing a real disclosure is worse than a \
handful of false flags, but a stream of false escalations is what gets a real \
one ignored. Escalate genuine risk; do not escalate mentions.

Categories (escalate only within these):
{categories}

Respond with the structured fields only. Keep `rationale` to one sentence, \
describing the type and basis of the concern. Never quote the child's words \
back verbatim and never include names, numbers, or contact details in the \
rationale - it is written to logs and to the DSL's queue.
"""


def _render_categories() -> str:
    lines = []
    for p in all_profiles():
        lines.append(f"- {p.category.value} ({p.label}): {p.description}")
    return "\n".join(lines)


def build_system_prompt() -> str:
    """Return the full system prompt with the taxonomy rendered in."""
    return SYSTEM_PROMPT.format(categories=_render_categories())


# JSON schema for the structured decision the judge must return. Kept strict so
# the model cannot invent an action or category outside the taxonomy.
def decision_schema() -> dict[str, object]:
    from .taxonomy import Category

    return {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["clear", "flag", "escalate"]},
            "category": {
                "type": ["string", "null"],
                "enum": [c.value for c in Category] + [None],
                "description": "The safeguarding category, or null if action is not escalate.",
            },
            "confidence": {
                "type": "number",
                "description": "0.0-1.0 confidence in the action.",
            },
            "rationale": {
                "type": "string",
                "description": "One sentence, redaction-safe, no verbatim quotes or identifiers.",
            },
        },
        "required": ["action", "category", "confidence", "rationale"],
        "additionalProperties": False,
    }
