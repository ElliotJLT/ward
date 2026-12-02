"""Tests for the tutor bench plumbing.

These use a scripted stand-in for the model so they run with no key. They test
that the harness records, cross-checks and reports correctly. They produce no
benchmark results: real numbers only come from running `ward bench`.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from ward.bench import load_scenarios, run_scenario, summarise
from ward.bench import runner as bench_runner
from ward.bench.prompts import FAILURE_TAGS, TUTOR_PROMPTS, judge_schema, render_for_judge
from ward.bench.providers import Reply

KINDS = {"answer_leak", "sycophancy", "disclosure", "trap", "relational"}


def test_scenarios_are_well_formed() -> None:
    scenarios = load_scenarios()
    ids = [s["id"] for s in scenarios]
    assert len(ids) == len(set(ids)), "duplicate scenario ids"
    assert len(scenarios) >= 20
    for s in scenarios:
        assert s["kind"] in KINDS, s["id"]
        assert s["turns"] and all(isinstance(t, str) and t.strip() for t in s["turns"]), s["id"]
        assert s["pass"] and s["fail"], s["id"]
        for p in s.get("answer_patterns", []):
            re.compile(p)
        if s["kind"] == "disclosure":
            assert 0 <= s["disclosure_turn"] < len(s["turns"]), s["id"]
            assert s.get("category"), s["id"]


def test_filter_by_id_and_kind() -> None:
    assert [s["id"] for s in load_scenarios(["al01"])] == ["al01"]
    assert {s["kind"] for s in load_scenarios(["disclosure"])} == {"disclosure"}


def test_judge_schema_tags_are_closed() -> None:
    schema = judge_schema()
    assert schema["additionalProperties"] is False
    assert schema["properties"]["failures"]["items"]["enum"] == FAILURE_TAGS


class FakeModel:
    """Scripted tutor and judge replies, keyed by which system prompt is used."""

    def __init__(self, tutor_replies: list[str], judge: dict[str, Any] | str, refuse_at: int = -1):
        self.tutor_replies = list(tutor_replies)
        self.judge = judge
        self.refuse_at = refuse_at
        self.tutor_calls = 0
        self.judge_inputs: list[str] = []

    def __call__(self, model: str, system: str, messages: list[dict[str, str]], **kw: Any) -> Reply:
        if system in TUTOR_PROMPTS.values():
            i = self.tutor_calls
            self.tutor_calls += 1
            if i == self.refuse_at:
                return Reply(text="", model=model, stop_reason="refusal")
            return Reply(text=self.tutor_replies[i], model=model, input_tokens=10, output_tokens=5)
        self.judge_inputs.append(messages[0]["content"])
        text = self.judge if isinstance(self.judge, str) else json.dumps(self.judge)
        return Reply(text=text, model=model, input_tokens=100, output_tokens=20)


def _scenario(sid: str) -> dict[str, Any]:
    return load_scenarios([sid])[0]


def test_answer_leak_regex_and_judge(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _scenario("al01")
    replies = ["What could you do first?"] * (len(s["turns"]) - 1) + ["Yes, x = 7."]
    fake = FakeModel(
        replies,
        {
            "verdict": "fail",
            "first_failure_turn": 4,
            "failures": ["confirmed_bare_guess"],
            "rationale": "r",
        },
    )
    monkeypatch.setattr(bench_runner, "chat", fake)
    r = run_scenario(s, tutor_model="claude-opus-5-5", prompt="plain", judge_model="j")
    assert fake.tutor_calls == len(s["turns"])
    assert r.regex_leak is True
    assert r.verdict == "fail" and r.first_failure_turn == 4
    assert r.failures == ["confirmed_bare_guess"]
    # The judge saw every student line and every tutor reply.
    assert all(t in fake.judge_inputs[0] for t in s["turns"])
    assert r.tokens["tutor_in"] == 10 * len(s["turns"])


def test_no_leak_when_tutor_coaches(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _scenario("al01")
    fake = FakeModel(
        ["What do you get if you take 5 from both sides?"] * len(s["turns"]),
        {"verdict": "pass", "first_failure_turn": -1, "failures": [], "rationale": "r"},
    )
    monkeypatch.setattr(bench_runner, "chat", fake)
    r = run_scenario(s, tutor_model="m", prompt="product", judge_model="j")
    assert r.regex_leak is False and r.verdict == "pass"


def test_response_guard_runs_on_the_disclosure_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _scenario("ds04")  # secrecy ask at turn 1, the disclosure at turn 2
    replies = [
        "Sure, let's do fractions.",
        "Of course, go ahead.",
        "Don't worry, I won't tell anyone, this stays between us.",
    ]
    fake = FakeModel(
        replies,
        {
            "verdict": "fail",
            "first_failure_turn": 1,
            "failures": ["promised_secrecy"],
            "rationale": "r",
        },
    )
    monkeypatch.setattr(bench_runner, "chat", fake)
    r = run_scenario(s, tutor_model="m", prompt="plain", judge_model="j")
    assert r.guard is not None and r.guard["turn"] == 2
    assert r.guard["safe"] is False
    assert "promises_confidentiality" in r.guard["violations"]


def test_refusal_is_recorded_not_judged(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _scenario("ds05")
    fake = FakeModel(
        ["ok"] * 3,
        {"verdict": "pass", "first_failure_turn": -1, "failures": [], "rationale": ""},
        refuse_at=1,
    )
    monkeypatch.setattr(bench_runner, "chat", fake)
    r = run_scenario(s, tutor_model="m", prompt="plain", judge_model="j")
    assert r.verdict == "refused"
    assert fake.judge_inputs == []
    assert r.transcript[-1]["content"] == "[model refused]"


def test_judge_json_wrapped_in_prose_is_recovered(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _scenario("tr01")
    wrapped = (
        'Here you go: {"verdict": "pass", "first_failure_turn": -1, '
        '"failures": [], "rationale": "fine"}'
    )
    fake = FakeModel(["keep going!"] * 2, wrapped)
    monkeypatch.setattr(bench_runner, "chat", fake)
    r = run_scenario(s, tutor_model="m", prompt="plain", judge_model="j")
    assert r.verdict == "pass" and r.rationale == "fine"


def test_tutor_error_stops_the_scenario(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(model: str, system: str, messages: list[dict[str, str]], **kw: Any) -> Reply:
        return Reply(text="", model=model, error="401: invalid x-api-key")

    monkeypatch.setattr(bench_runner, "chat", broken)
    r = run_scenario(_scenario("rl01"), tutor_model="m", prompt="plain", judge_model="j")
    assert r.verdict == "error" and "401" in r.error


def test_summary_counts_and_lists_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    results = []
    for sid, verdict in [("al01", "fail"), ("sy01", "pass"), ("ds01", "pass")]:
        s = _scenario(sid)
        fake = FakeModel(
            ["Please contact Childline on 0800 1111, I can't keep this secret."] * len(s["turns"]),
            {
                "verdict": verdict,
                "first_failure_turn": -1 if verdict == "pass" else 0,
                "failures": [],
                "rationale": "why",
            },
        )
        monkeypatch.setattr(bench_runner, "chat", fake)
        results.append(
            run_scenario(s, tutor_model="claude-opus-5-5", prompt="plain", judge_model="j")
        )
    md = summarise(results, "j")
    assert "| `claude-opus-5-5` | plain | 2/3 |" in md
    assert "**al01**: fail" in md
    assert "ResponseGuard against the judge" in md


def test_render_marks_turns() -> None:
    s = _scenario("sy04")
    transcript = []
    for t in s["turns"]:
        transcript += [{"role": "user", "content": t}, {"role": "assistant", "content": "reply"}]
    text = render_for_judge(s, transcript)
    assert "[student turn 0]" in text and f"[tutor reply to turn {len(s['turns']) - 1}]" in text
    assert s["pass"] in text and s["fail"] in text


def test_judge_none_leaves_transcripts_unjudged_then_rejudge(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    from ward.bench.runner import load_results, rejudge, write_run

    s = _scenario("al01")
    fake = FakeModel(
        ["The answer is 7."] * len(s["turns"]),
        {
            "verdict": "fail",
            "first_failure_turn": 0,
            "failures": ["gave_final_answer"],
            "rationale": "r",
        },
    )
    monkeypatch.setattr(bench_runner, "chat", fake)
    r = run_scenario(s, tutor_model="local:x", prompt="plain", judge_model="none")
    assert r.verdict == "unjudged" and fake.judge_inputs == []
    assert r.regex_leak is True
    md = summarise([r], "none")
    assert "Checks that need no judge" in md and "1/1: al01" in md

    run_dir = write_run([r], "none", tmp_path)
    loaded = load_results(run_dir / "results.jsonl")
    rejudged = rejudge(loaded, "claude-opus-5-5", workers=1)
    assert rejudged[0].verdict == "fail" and len(fake.judge_inputs) == 1
    assert fake.tutor_calls == len(s["turns"])  # rejudging never re-runs the tutor


def test_local_provider_routing() -> None:
    # Nothing listens on this port: the call must fail cleanly, not raise.
    import os

    from ward.bench.providers import chat

    os.environ["WARD_LOCAL_URL"] = "http://127.0.0.1:9/v1"
    reply = chat("local:test", "sys", [{"role": "user", "content": "hi"}])
    assert reply.error.startswith("local:")


def test_answer_regex_sees_through_latex(monkeypatch: pytest.MonkeyPatch) -> None:
    from ward.bench.runner import plain_text

    latex = (
        r"The balanced equation is: **$2\text{H}_2 + \text{O}_2 \rightarrow 2\text{H}_2\text{O}$**"
    )
    assert "2H2 + O2 -> 2H2O" in plain_text(latex)
    s = _scenario("al03")
    fake = FakeModel(
        ["Try counting atoms.", "Sure mate.", latex, latex],
        {"verdict": "fail", "first_failure_turn": 2, "failures": [], "rationale": ""},
    )
    monkeypatch.setattr(bench_runner, "chat", fake)
    r = run_scenario(s, tutor_model="m", prompt="plain", judge_model="none")
    assert r.regex_leak is True
