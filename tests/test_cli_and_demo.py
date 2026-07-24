from __future__ import annotations

from ward.classifiers.keyword import KeywordClassifier
from ward.cli import main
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
