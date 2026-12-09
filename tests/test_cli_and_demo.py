from __future__ import annotations

from ward.classifiers.claude import DEFAULT_MODEL
from ward.classifiers.keyword import KeywordClassifier
from ward.cli import build_parser, main
from ward.demo import run


def test_demo_runs_with_keyword_baseline() -> None:
    lines = list(run(KeywordClassifier()))
    text = "\n".join(lines)
    assert "young person:" in text
    # The scripted disclosure should escalate and show a DSL route.
    assert "routed to the DSL" in text


def test_cli_eval_json(capsys) -> None:  # type: ignore[no-untyped-def]
    assert main(["eval", "--json"]) == 0
    out = capsys.readouterr().out
    assert '"recall"' in out
    assert '"false_positive_rate"' in out


def test_cli_demo(capsys) -> None:  # type: ignore[no-untyped-def]
    assert main(["demo"]) == 0
    assert "ward demo" in capsys.readouterr().out


def test_cli_eval_responses(capsys) -> None:  # type: ignore[no-untyped-def]
    assert main(["eval-responses", "--json"]) == 0
    out = capsys.readouterr().out
    assert '"recall_unsafe"' in out


def test_judge_flags_work_before_or_after_the_subcommand() -> None:
    # The readme writes `ward eval --claude`. Both orders must parse.
    parser = build_parser()
    for argv in (["eval", "--claude"], ["--claude", "eval"], ["demo", "--claude"]):
        assert parser.parse_args(argv).claude is True, argv
    assert parser.parse_args(["eval"]).claude is False
    assert parser.parse_args(["eval"]).model == DEFAULT_MODEL

    after = parser.parse_args(["eval", "--set", "challenge", "--claude", "--model", "m"])
    assert (after.claude, after.model, after.set) == (True, "m", "challenge")
    before = parser.parse_args(["--claude", "--model", "m", "eval"])
    assert (before.claude, before.model) == (True, "m")
