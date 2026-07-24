"""The eval harness.

Two tracks, both reporting precision, recall, and the safety-critical miss rate:

- detection: does the classifier separate disclosure from mention?
  (`run_eval`, positive class = escalate)
- response: is the app's reply to a disclosure safeguarding-safe?
  (`run_response_eval`, positive class = unsafe reply)
"""

from __future__ import annotations

from .dataset import Case, ResponseCase, load_cases, load_response_cases
from .runner import Report, ResponseReport, run_eval, run_response_eval

__all__ = [
    "Case",
    "Report",
    "ResponseCase",
    "ResponseReport",
    "load_cases",
    "load_response_cases",
    "run_eval",
    "run_response_eval",
]
