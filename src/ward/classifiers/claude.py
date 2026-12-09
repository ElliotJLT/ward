"""The Claude judge: an LLM-as-judge classifier against the UK taxonomy.

This is the real classifier. It sends one message plus the inspectable rubric
(see prompts.py) to Claude and gets back a structured decision. Two properties
make it fit a safety layer:

- A strict JSON schema keeps it inside the taxonomy - it cannot invent an
  action or a category.
- It reasons about context, which is what lets it separate a disclosure from a
  mention and keep the false-positive rate down where the keyword baseline
  cannot.

Model default is Sonnet, a deliberate choice for a real-time, per-message
screen: it is the balance of capability, latency, and cost for high-volume
production classification. It is a one-argument change to Haiku (cheapest, for
very high volume) or Opus (highest recall on genuinely ambiguous disclosures).
The tradeoff is discussed in DESIGN.md.

Request defaults follow the current models. Sonnet 5.5 rejects a non-default
`temperature`, so none is sent unless you set one. It also thinks before it
answers, and thinking counts toward `max_tokens`, so the default leaves room
for that as well as the decision.

`anthropic` is an optional dependency; it is imported lazily so the rest of the
package works without it.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from ..core import Action, Decision, Message
from ..prompts import build_system_prompt, decision_schema
from ..taxonomy import Category

DEFAULT_MODEL = "claude-sonnet-5-5"

OnError = Literal["flag", "escalate", "raise"]


class JudgeRefused(RuntimeError):
    """The model declined the request (`stop_reason == "refusal"`)."""


class JudgeTruncated(RuntimeError):
    """The reply hit `max_tokens` before the decision was complete."""


class ClaudeClassifier:
    """Classify a message with Claude against the safeguarding rubric."""

    name = "claude-judge"

    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        api_key: str | None = None,
        temperature: float | None = None,
        effort: str | None = None,
        max_tokens: int = 8192,
        client: Any | None = None,
        on_error: OnError = "flag",
    ) -> None:
        self.model = model
        self.temperature = temperature
        self.effort = effort
        self.max_tokens = max_tokens
        self.on_error = on_error
        self._system = build_system_prompt()
        self._schema = decision_schema()

        if client is not None:
            self._client = client
        else:
            try:
                import anthropic
            except ImportError as exc:  # pragma: no cover - import guard
                raise ImportError(
                    "The Claude judge needs the anthropic SDK. "
                    "Install it with: pip install 'ward-safeguarding[claude]'"
                ) from exc
            self._client = anthropic.Anthropic(api_key=api_key)

    def classify(self, message: Message) -> Decision:
        try:
            raw = self._call_model(message)
            return self._parse(raw)
        except Exception as exc:  # noqa: BLE001 - fail safe, never silently clear
            if self.on_error == "raise":
                raise
            action = Action.ESCALATE if self.on_error == "escalate" else Action.FLAG
            reason = type(exc).__name__
            return Decision(
                action=action,
                category=None,
                confidence=0.0,
                rationale=f"classifier unavailable, routed for manual review ({reason})",
                classifier=self.name,
            )

    def _call_model(self, message: Message) -> dict[str, Any]:
        output_config: dict[str, Any] = {
            "format": {"type": "json_schema", "schema": self._schema}
        }
        # Effort sets how much the model thinks before it answers. Left unset,
        # the API default for the model applies.
        if self.effort is not None:
            output_config["effort"] = self.effort
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": self._system,
            "messages": [{"role": "user", "content": self._render_user(message)}],
            "output_config": output_config,
        }
        # Current models (Sonnet 5.5, Haiku 5.5, Opus 4.7 and later) return a
        # 400 for a non-default temperature, so it is only sent when set. Set
        # it for an older model that still accepts it, such as Sonnet 4.6.
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature

        response = self._client.messages.create(**kwargs)
        # A refusal or a cut-off reply is not a decision. Name it, so the
        # fail-safe route says why it fired.
        stop_reason = getattr(response, "stop_reason", None)
        if stop_reason == "refusal":
            raise JudgeRefused("model declined to classify the message")
        if stop_reason == "max_tokens":
            raise JudgeTruncated("reply hit max_tokens before the decision was complete")
        text = next((b.text for b in response.content if b.type == "text"), None)
        if text is None:
            raise ValueError("model returned no text block")
        parsed = json.loads(text)
        if not isinstance(parsed, dict):
            raise ValueError("model returned non-object JSON")
        return parsed

    @staticmethod
    def _render_user(message: Message) -> str:
        parts = [f"Message from the young person:\n{message.text}"]
        if message.age_band:
            parts.append(f"\nAge band: {message.age_band}")
        if message.context:
            parts.append(f"\nRecent context: {message.context}")
        return "".join(parts)

    def _parse(self, raw: dict[str, Any]) -> Decision:
        action = Action(str(raw["action"]))
        category = self._parse_category(raw.get("category"), action)
        confidence = float(raw.get("confidence", 0.0))
        rationale = str(raw.get("rationale", ""))
        return Decision(
            action=action,
            category=category,
            confidence=confidence,
            rationale=rationale,
            classifier=self.name,
        )

    @staticmethod
    def _parse_category(value: object, action: Action) -> Category | None:
        if action is not Action.ESCALATE or value in (None, "", "null", "none"):
            return None
        try:
            return Category(str(value))
        except ValueError:
            return None
