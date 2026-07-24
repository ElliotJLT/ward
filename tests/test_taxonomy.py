from __future__ import annotations

from ward.prompts import build_system_prompt, decision_schema
from ward.taxonomy import Category, all_profiles, profile


def test_every_category_has_a_profile() -> None:
    profiles = all_profiles()
    assert len(profiles) == len(list(Category))
    for c in Category:
        assert profile(c).category is c


def test_profiles_have_both_disclosure_and_trap_examples() -> None:
    for p in all_profiles():
        assert p.disclosure_examples
        assert p.false_positive_examples


def test_system_prompt_names_every_category() -> None:
    prompt = build_system_prompt()
    for c in Category:
        assert c.value in prompt


def test_decision_schema_constrains_action() -> None:
    schema = decision_schema()
    actions = schema["properties"]["action"]["enum"]  # type: ignore[index]
    assert actions == ["clear", "flag", "escalate"]
