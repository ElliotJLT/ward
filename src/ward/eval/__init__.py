"""The eval harness: a synthetic labelled set and a runner that reports
precision, recall, and false-positive rate for the escalate class."""

from __future__ import annotations

from .dataset import Case, load_cases
from .runner import Report, run_eval

__all__ = ["Case", "Report", "load_cases", "run_eval"]
