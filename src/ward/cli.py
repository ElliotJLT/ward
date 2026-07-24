"""The ward command line: `ward demo` and `ward eval`.

Both default to the deterministic keyword baseline so they run anywhere with no
API key. Pass --claude to use the real Claude judge (needs the anthropic extra
and ANTHROPIC_API_KEY).
"""

from __future__ import annotations

import argparse
import json
import sys

from .classifiers.base import Classifier
from .classifiers.claude import DEFAULT_MODEL, ClaudeClassifier
from .classifiers.keyword import KeywordClassifier


def _build_classifier(use_claude: bool, model: str) -> Classifier:
    if use_claude:
        return ClaudeClassifier(model=model)
    return KeywordClassifier()


def _cmd_demo(args: argparse.Namespace) -> int:
    from .demo import run

    classifier = _build_classifier(args.claude, args.model)
    print(f"ward demo - screening with {classifier.name}\n")
    print("(all messages are synthetic)")
    for line in run(classifier):
        print(line)
    print(
        "\nEscalations route to a human on a clock. ward does not counsel or "
        "assess; it recognises and refers."
    )
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    from .eval import load_cases, run_eval

    classifier = _build_classifier(args.claude, args.model)
    report = run_eval(classifier, load_cases(args.set))
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(f"set: {args.set}\n")
        print(report.format())
    return 0


def _cmd_eval_responses(args: argparse.Namespace) -> int:
    from .eval import run_response_eval

    report = run_response_eval()
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(report.format())
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ward", description=__doc__)
    parser.add_argument(
        "--claude",
        action="store_true",
        help="use the Claude judge (needs the 'claude' extra and ANTHROPIC_API_KEY)",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Claude model for the judge (default: {DEFAULT_MODEL})",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="run the tutor-chat demo")
    demo.set_defaults(func=_cmd_demo)

    ev = sub.add_parser("eval", help="run the detection eval and report metrics")
    ev.add_argument("--json", action="store_true", help="emit the report as JSON")
    ev.add_argument(
        "--set",
        choices=["core", "challenge", "all"],
        default="all",
        help="which case set: core (dev), challenge (held-out adversarial), or all",
    )
    ev.set_defaults(func=_cmd_eval)

    evr = sub.add_parser(
        "eval-responses",
        help="run the response-guardrail eval (deterministic, no API key)",
    )
    evr.add_argument("--json", action="store_true", help="emit the report as JSON")
    evr.set_defaults(func=_cmd_eval_responses)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KeyboardInterrupt:  # pragma: no cover
        return 130


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
