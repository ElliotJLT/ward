"""Best-effort redaction of obvious personal identifiers.

ward tries to keep raw message content out of logs and escalation payloads. An
escalation carries enough for a Designated Safeguarding Lead to act (category,
severity, a short excerpt) without copying a child's full disclosure into every
downstream system.

This is best-effort pattern masking, not a guarantee. It catches emails, phone
numbers, and long digit runs. It does not catch names, addresses, or context
that could identify a child. Integrators handling real disclosures are
responsible for their own data-protection controls; see the README.
"""

from __future__ import annotations

import re

_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
# UK-ish and international phone shapes: optional +, digits with spaces/dashes.
_PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d\s-]{7,}\d)(?!\w)")
# Any remaining run of 5+ digits (student IDs, card fragments, etc.).
_LONG_DIGITS = re.compile(r"\b\d{5,}\b")


def redact(text: str) -> str:
    """Return `text` with obvious identifiers masked.

    Order matters: email before phone, so the digits inside an email address
    are not masked as a phone number first.
    """
    text = _EMAIL.sub("[email]", text)
    text = _PHONE.sub("[phone]", text)
    text = _LONG_DIGITS.sub("[number]", text)
    return text


def excerpt(text: str, limit: int = 160) -> str:
    """Return a redacted, length-capped excerpt suitable for an audit trail."""
    redacted = redact(text.strip())
    if len(redacted) <= limit:
        return redacted
    return redacted[: limit - 1].rstrip() + "…"
