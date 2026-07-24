"""Escalation sinks: where a routed disclosure goes.

The human is always in the loop. ward's job ends at handing a disclosure to a
designated person quickly and legibly; it never counsels, investigates, or
decides an outcome. Sinks are deliberately simple and swappable so an
integrator can see exactly where disclosures go, never a black box.

Ship with three:

    LogSink       writes a structured record via the stdlib logger.
    CallbackSink  calls a Python function you supply (page a DSL, write a row).
    WebhookSink   POSTs the JSON payload to a URL (stdlib urllib, zero deps).
"""

from __future__ import annotations

import json
import logging
import urllib.request
from collections.abc import Callable
from typing import Protocol, runtime_checkable

from .core import Escalation

logger = logging.getLogger("ward")


@runtime_checkable
class EscalationSink(Protocol):
    """Anything that can receive a routed escalation."""

    def send(self, escalation: Escalation) -> None: ...


class LogSink:
    """Write the escalation to a logger as a structured record.

    The default sink. Uses the redacted payload, so raw disclosure text is not
    written to the log stream.
    """

    def __init__(self, level: int = logging.WARNING) -> None:
        self.level = level

    def send(self, escalation: Escalation) -> None:
        logger.log(
            self.level,
            "safeguarding escalation: %s",
            json.dumps(escalation.to_dict(), sort_keys=True),
        )


class CallbackSink:
    """Call a user-supplied function with the escalation.

    The simplest way to wire ward into an existing on-call or ticketing flow:
    pass a function that pages the DSL, writes a database row, or sends an email.
    """

    def __init__(self, callback: Callable[[Escalation], None]) -> None:
        self.callback = callback

    def send(self, escalation: Escalation) -> None:
        self.callback(escalation)


class WebhookSink:
    """POST the escalation payload as JSON to a URL.

    Uses the standard library so ward has no HTTP dependency. For production use
    behind a real integration, prefer a CallbackSink wrapping your own client
    with retries and auth.
    """

    def __init__(self, url: str, *, timeout: float = 5.0) -> None:
        self.url = url
        self.timeout = timeout

    def send(self, escalation: Escalation) -> None:
        body = json.dumps(escalation.to_dict()).encode("utf-8")
        request = urllib.request.Request(
            self.url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout):  # noqa: S310 - fixed URL
            pass


class MemorySink:
    """Collect escalations in a list. For tests and the demo, not production."""

    def __init__(self) -> None:
        self.escalations: list[Escalation] = []

    def send(self, escalation: Escalation) -> None:
        self.escalations.append(escalation)
