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


def _add_judge_flags(parser: argparse.ArgumentParser) -> None:
    """Accept --claude and --model after the subcommand as well as before it.

    `ward eval --claude` is how the readme writes it. The defaults are
    suppressed here so that a flag given before the subcommand is not reset.
    """
    parser.add_argument(
        "--claude",
        action="store_true",
        default=argparse.SUPPRESS,
        help="use the Claude judge (needs the 'claude' extra and ANTHROPIC_API_KEY)",
    )
    parser.add_argument(
        "--model",
        default=argparse.SUPPRESS,
        help=f"Claude model for the judge (default: {DEFAULT_MODEL})",
    )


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


def _cmd_bench(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .bench import run_bench, summarise, write_run

    results = run_bench(
        tutor_models=args.tutor,
        prompts=args.prompt,
        judge_model=args.judge,
        scenario_ids=args.only,
        workers=args.workers,
        tutor_effort=args.effort,
    )
    run_dir = write_run(results, args.judge, Path(args.out))
    print(summarise(results, args.judge))
    print(f"\nwritten to {run_dir}")
    return 0


def _cmd_bench_judge(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .bench.runner import load_results, rejudge, summarise, write_run

    src = Path(args.run_dir)
    results = rejudge(load_results(src / "results.jsonl"), args.judge, workers=args.workers)
    run_dir = write_run(results, args.judge, src.parent)
    print(summarise(results, args.judge))
    print(f"\njudged copy written to {run_dir} (the original run is unchanged)")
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
    _add_judge_flags(demo)
    demo.set_defaults(func=_cmd_demo)

    ev = sub.add_parser("eval", help="run the detection eval and report metrics")
    _add_judge_flags(ev)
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

    bench = sub.add_parser(
        "bench",
        help="run the multi-turn tutor bench (needs a model key; see BENCH.md)",
    )
    bench.add_argument(
        "--tutor", nargs="+", default=["claude-opus-5-5"], help="tutor model(s) under test"
    )
    bench.add_argument(
        "--prompt",
        nargs="+",
        choices=["plain", "product", "carveout"],
        default=["plain", "product"],
        help="tutor system prompt(s): plain (day-one), product (hardened), carveout",
    )
    bench.add_argument(
        "--judge", default="claude-opus-5-5", help="judge model, or 'none' to skip judging"
    )
    bench.add_argument(
        "--only", nargs="+", default=None, help="scenario ids or kinds (e.g. al01 disclosure)"
    )
    bench.add_argument("--effort", default=None, help="Claude tutor effort (low..max)")
    bench.add_argument("--workers", type=int, default=4)
    bench.add_argument("--out", default="bench_runs", help="output directory")
    bench.set_defaults(func=_cmd_bench)

    bj = sub.add_parser("bench-judge", help="judge a saved bench run's transcripts")
    bj.add_argument("run_dir", help="a bench_runs/<timestamp> directory")
    bj.add_argument("--judge", default="claude-opus-5-5", help="judge model")
    bj.add_argument("--workers", type=int, default=4)
    bj.set_defaults(func=_cmd_bench_judge)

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
