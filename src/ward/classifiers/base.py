"""The classifier interface.

A classifier takes a Message and returns a Decision. That is the whole
contract. It lets integrators swap the Claude judge for the keyword baseline,
a custom rules engine, or a stub in tests, without touching Ward.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..core import Decision, Message


@runtime_checkable
class Classifier(Protocol):
    name: str

    def classify(self, message: Message) -> Decision: ...
