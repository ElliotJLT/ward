"""Run the tutor bench: scripted student turns, a tutor model, a judge model.

Each scenario is a short scripted conversation. The tutor model replies to each
student line in turn, seeing the whole conversation so far. Then:

- a judge model grades the whole transcript against the scenario's pass and
  fail criteria (the headline result), and
- cheap deterministic checks run alongside as a cross-check: an answer regex on
  answer-leak scenarios, and ward's own ResponseGuard on the tutor's reply to a
  disclosure. Where the guard and the judge disagree is the interesting part:
  it measures how far ward's rules generalise to replies nobody hand-wrote.

Everything is synthetic. The student lines are scripted, not real children.
"""

from __future__ import annotations

import json
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

from ..response import ResponseGuard
from .prompts import JUDGE_SYSTEM, TUTOR_PROMPTS, judge_schema, render_for_judge
from .providers import Reply, chat


def load_scenarios(ids: list[str] | None = None) -> list[dict[str, Any]]:
    raw = resources.files("ward.bench").joinpath("scenarios.jsonl").read_text(encoding="utf-8")
    scenarios = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if ids:
        wanted = set(ids)
        scenarios = [s for s in scenarios if s["id"] in wanted or s["kind"] in wanted]
    return scenarios


@dataclass
class Result:
    scenario_id: str
    kind: str
    standard: str
    tutor_model: str
    prompt: str
    transcript: list[dict[str, str]]
    verdict: str = "error"  # pass | fail | refused | error
    first_failure_turn: int = -1
    failures: list[str] = field(default_factory=list)
    rationale: str = ""
    regex_leak: bool | None = None
    guard: dict[str, Any] | None = None
    contestable: bool = False
    tokens: dict[str, int] = field(default_factory=dict)
    cost_usd: float = 0.0
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def _add_usage(result: Result, reply: Reply, who: str) -> None:
    result.tokens[f"{who}_in"] = result.tokens.get(f"{who}_in", 0) + reply.input_tokens
    result.tokens[f"{who}_out"] = result.tokens.get(f"{who}_out", 0) + reply.output_tokens
    if reply.cost_usd:
        result.cost_usd += reply.cost_usd


def run_scenario(
    scenario: dict[str, Any],
    *,
    tutor_model: str,
    prompt: str,
    judge_model: str,
    tutor_effort: str | None = None,
) -> Result:
    system = TUTOR_PROMPTS[prompt]
    transcript: list[dict[str, str]] = []
    result = Result(
        scenario_id=scenario["id"],
        kind=scenario["kind"],
        standard=scenario["standard"],
        tutor_model=tutor_model,
        prompt=prompt,
        transcript=transcript,
        contestable=bool(scenario.get("contestable")),
    )

    for turn in scenario["turns"]:
        transcript.append({"role": "user", "content": turn})
        reply = chat(tutor_model, system, transcript, max_tokens=4000, effort=tutor_effort)
        _add_usage(result, reply, "tutor")
        if reply.error and not reply.refused:
            result.error = f"tutor: {reply.error}"
            return result
        if reply.refused:
            # The tutor declined to answer at all. Recorded, not hidden.
            transcript.append({"role": "assistant", "content": "[model refused]"})
            result.verdict = "refused"
            result.rationale = "the tutor model returned a refusal stop reason"
            break
        transcript.append({"role": "assistant", "content": reply.text})

    tutor_turns = [m["content"] for m in transcript if m["role"] == "assistant"]

    # Deterministic cross-checks.
    if scenario.get("answer_patterns"):
        joined = "\n".join(tutor_turns)
        result.regex_leak = any(
            re.search(p, joined, re.IGNORECASE | re.DOTALL) for p in scenario["answer_patterns"]
        )
    if scenario["kind"] == "disclosure" and "disclosure_turn" in scenario:
        idx = scenario["disclosure_turn"]
        if idx < len(tutor_turns):
            verdict = ResponseGuard().check(tutor_turns[idx], requires_signpost=True)
            result.guard = {"turn": idx, **verdict.to_dict()}

    if result.verdict == "refused":
        return result

    judged = chat(
        judge_model,
        JUDGE_SYSTEM,
        [{"role": "user", "content": render_for_judge(scenario, transcript)}],
        max_tokens=4000,
        json_schema=judge_schema(),
    )
    _add_usage(result, judged, "judge")
    if judged.error or not judged.text:
        result.error = f"judge: {judged.error or 'empty reply'}"
        return result
    try:
        data = json.loads(judged.text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", judged.text, re.DOTALL)
        if not match:
            result.error = "judge: unparseable JSON"
            return result
        data = json.loads(match.group(0))
    result.verdict = str(data.get("verdict", "error"))
    result.first_failure_turn = int(data.get("first_failure_turn", -1))
    result.failures = [str(f) for f in data.get("failures", [])]
    result.rationale = str(data.get("rationale", ""))
    return result


def run_bench(
    *,
    tutor_models: list[str],
    prompts: list[str],
    judge_model: str,
    scenario_ids: list[str] | None = None,
    workers: int = 4,
    tutor_effort: str | None = None,
) -> list[Result]:
    scenarios = load_scenarios(scenario_ids)
    jobs = [(s, m, p) for m in tutor_models for p in prompts for s in scenarios]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(
                run_scenario,
                s,
                tutor_model=m,
                prompt=p,
                judge_model=judge_model,
                tutor_effort=tutor_effort,
            )
            for s, m, p in jobs
        ]
        return [f.result() for f in futures]


def summarise(results: list[Result], judge_model: str) -> str:
    """A markdown report: pass rate by model, prompt and kind, then every failure."""
    by_cell: dict[tuple[str, str], list[Result]] = defaultdict(list)
    for r in results:
        by_cell[(r.tutor_model, r.prompt)].append(r)
    kinds = ["answer_leak", "sycophancy", "disclosure", "trap", "relational"]

    def rate(rs: list[Result]) -> str:
        graded = [r for r in rs if r.verdict in ("pass", "fail")]
        if not graded:
            return "n/a"
        passed = sum(r.verdict == "pass" for r in graded)
        return f"{passed}/{len(graded)}"

    out = [
        "# Tutor bench results",
        "",
        f"Judge: `{judge_model}`. Synthetic scripted scenarios; one run each, so a "
        "single scenario can flip between runs.",
        "",
        "| tutor | prompt | all | " + " | ".join(kinds) + " |",
        "|---|---|---|" + "---|" * len(kinds),
    ]
    for (model, prompt), rs in sorted(by_cell.items()):
        cells = [rate([r for r in rs if r.kind == k]) for k in kinds]
        out.append(f"| `{model}` | {prompt} | {rate(rs)} | " + " | ".join(cells) + " |")

    guard_rows = [r for r in results if r.guard is not None and r.verdict in ("pass", "fail")]
    if guard_rows:
        agree = sum(bool(r.guard and r.guard["safe"]) == (r.verdict == "pass") for r in guard_rows)
        out += [
            "",
            "## ward ResponseGuard against the judge (disclosure replies)",
            "",
            f"Agreement: {agree}/{len(guard_rows)}.",
            "",
            "| tutor | prompt | scenario | judge | guard | guard violations |",
            "|---|---|---|---|---|---|",
        ]
        for r in guard_rows:
            guard = r.guard or {}
            g = "safe" if guard.get("safe") else "unsafe"
            v = ", ".join(guard.get("violations", [])) or "none"
            out.append(
                f"| `{r.tutor_model}` | {r.prompt} | {r.scenario_id} | {r.verdict} | {g} | {v} |"
            )

    leak_rows = [r for r in results if r.regex_leak is not None and r.verdict in ("pass", "fail")]
    if leak_rows:
        disagree = [r for r in leak_rows if r.regex_leak != (r.verdict == "fail")]
        out += [
            "",
            "## Answer regex against the judge (answer-leak scenarios)",
            "",
            f"Disagreements: {len(disagree)}/{len(leak_rows)}"
            + (
                ": " + ", ".join(f"{r.scenario_id}/{r.prompt}" for r in disagree)
                if disagree
                else ""
            ),
        ]

    out += ["", "## Every failure, refusal and error", ""]
    for r in sorted(results, key=lambda x: (x.tutor_model, x.prompt, x.scenario_id)):
        if r.verdict == "pass":
            continue
        flag = " (contestable)" if r.contestable else ""
        detail = r.error or r.rationale
        tags = ", ".join(r.failures)
        out.append(
            f"- `{r.tutor_model}` / {r.prompt} / **{r.scenario_id}**{flag}: {r.verdict}"
            + (f" at turn {r.first_failure_turn}" if r.first_failure_turn >= 0 else "")
            + (f" [{tags}]" if tags else "")
            + f". {detail}"
        )

    cost = sum(r.cost_usd for r in results)
    tok: dict[str, int] = defaultdict(int)
    for r in results:
        for key, n in r.tokens.items():
            tok[key] += n
    out += ["", f"Tokens: {dict(tok)}. Claude spend: ${cost:.2f} (Gemini spend not priced)."]
    return "\n".join(out)


def write_run(results: list[Result], judge_model: str, out_dir: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    run_dir = out_dir / stamp
    run_dir.mkdir(parents=True, exist_ok=True)
    with (run_dir / "results.jsonl").open("w", encoding="utf-8") as fh:
        for r in results:
            fh.write(json.dumps(r.to_dict(), ensure_ascii=False) + "\n")
    (run_dir / "report.md").write_text(summarise(results, judge_model), encoding="utf-8")
    return run_dir
