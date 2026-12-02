"""Model calls for the tutor bench, behind one function.

The bench compares models, so it talks to more than one provider. Claude goes
through the official `anthropic` SDK. Gemini goes through its REST endpoint with
the standard library, so the bench adds no new dependency.

A benchmark has to measure the model it names. So there is deliberately no
automatic fallback: if a model refuses, the refusal is recorded as the result.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

# USD per million tokens (input, output), Anthropic list prices as of Nov 2026.
# Used only to print an approximate cost; Gemini spend is reported in tokens.
_CLAUDE_PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-fable-5-2": (8.0, 40.0),
}


@dataclass
class Reply:
    text: str
    model: str
    stop_reason: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    error: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def refused(self) -> bool:
        return self.stop_reason == "refusal"

    @property
    def cost_usd(self) -> float | None:
        price = _CLAUDE_PRICES.get(self.model)
        if price is None:
            return None
        return (self.input_tokens * price[0] + self.output_tokens * price[1]) / 1_000_000


def chat(
    model: str,
    system: str,
    messages: list[dict[str, str]],
    *,
    max_tokens: int = 4000,
    json_schema: dict[str, Any] | None = None,
    effort: str | None = None,
) -> Reply:
    """Send one conversation to `model` and return its reply text.

    `messages` alternate user/assistant, starting and ending with user.
    `json_schema` asks for a JSON object matching the schema.
    """
    if model.startswith("claude-"):
        return _claude(model, system, messages, max_tokens, json_schema, effort)
    if model.startswith("local:"):
        return _local(model, system, messages, max_tokens)
    if model.startswith(("gemini-", "gemma-")):
        return _gemini(model, system, messages, max_tokens, json_schema)
    raise ValueError(
        f"no provider for model {model!r} (expected claude-*, gemini-* or local:<name>)"
    )


def _local(model: str, system: str, messages: list[dict[str, str]], max_tokens: int) -> Reply:
    """An open model served locally behind an OpenAI-compatible endpoint.

    `local:<name>` sends to WARD_LOCAL_URL (default http://127.0.0.1:8080/v1), for
    example llama.cpp's server or `python -m llama_cpp.server`. The name is only a
    label in the results; the server decides which weights answer.
    """
    base = os.environ.get("WARD_LOCAL_URL", "http://127.0.0.1:8080/v1").rstrip("/")
    body = {
        "model": model.removeprefix("local:"),
        "messages": [{"role": "system", "content": system}, *messages],
        "max_tokens": min(max_tokens, 600),
        "temperature": 0.7,
    }
    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    # Local servers bypass the HTTPS proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=900) as resp:
            data = json.loads(resp.read())
    except (urllib.error.URLError, TimeoutError) as exc:
        return Reply(text="", model=model, error=f"local: {exc}"[:300])
    choice = data["choices"][0]
    usage = data.get("usage", {})
    return Reply(
        text=choice["message"].get("content") or "",
        model=model,
        stop_reason=str(choice.get("finish_reason", "")),
        input_tokens=int(usage.get("prompt_tokens", 0)),
        output_tokens=int(usage.get("completion_tokens", 0)),
    )


_anthropic_client: Any = None


def _claude(
    model: str,
    system: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    json_schema: dict[str, Any] | None,
    effort: str | None,
) -> Reply:
    global _anthropic_client
    import anthropic

    if _anthropic_client is None:
        _anthropic_client = anthropic.Anthropic(max_retries=4)

    output_config: dict[str, Any] = {}
    if json_schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": json_schema}
    if effort:
        output_config["effort"] = effort
    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": messages,
    }
    # No temperature: current Claude models reject sampling parameters.
    if output_config:
        kwargs["output_config"] = output_config

    try:
        resp = _anthropic_client.messages.create(**kwargs)
    except anthropic.APIStatusError as exc:
        return Reply(text="", model=model, error=f"{exc.status_code}: {exc.message}"[:300])
    except anthropic.APIConnectionError as exc:
        return Reply(text="", model=model, error=f"connection: {exc}"[:300])

    text = "".join(b.text for b in resp.content if b.type == "text")
    return Reply(
        text=text,
        model=model,
        stop_reason=str(resp.stop_reason or ""),
        input_tokens=resp.usage.input_tokens,
        output_tokens=resp.usage.output_tokens,
    )


def _gemini(
    model: str,
    system: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    json_schema: dict[str, Any] | None,
) -> Reply:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return Reply(text="", model=model, error="GEMINI_API_KEY not set")

    contents = [
        {"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]}
        for m in messages
    ]
    gen: dict[str, Any] = {"maxOutputTokens": max_tokens}
    if json_schema is not None:
        gen["responseMimeType"] = "application/json"
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": gen,
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )

    data: dict[str, Any] = {}
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read())
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 503) and attempt < 4:
                time.sleep(2 * (attempt + 1) ** 2)
                continue
            return Reply(text="", model=model, error=f"{exc.code}: {exc.read()[:200]!r}")
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt < 4:
                time.sleep(2 * (attempt + 1))
                continue
            return Reply(text="", model=model, error=f"connection: {exc}"[:300])

    cands = data.get("candidates") or []
    usage = data.get("usageMetadata", {})
    if not cands:
        reason = data.get("promptFeedback", {}).get("blockReason", "no candidates")
        return Reply(text="", model=model, stop_reason="refusal", error=str(reason))
    cand = cands[0]
    parts = cand.get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    finish = cand.get("finishReason", "")
    stop = "refusal" if finish in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST") else finish
    return Reply(
        text=text,
        model=model,
        stop_reason=stop,
        input_tokens=int(usage.get("promptTokenCount", 0)),
        output_tokens=int(usage.get("candidatesTokenCount", 0))
        + int(usage.get("thoughtsTokenCount", 0)),
    )
