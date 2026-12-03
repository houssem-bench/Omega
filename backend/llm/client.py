"""One way to ask Claude, with every answer saved to disk.

Each answer is labelled: "live" (just came from Claude), "cached" (an earlier
answer from Claude) or "sample" (written by hand for tests, never by Claude).
"""
from __future__ import annotations

import hashlib
import json
import time

import anthropic

from backend import config


class LLMError(RuntimeError):
    """Claude could not answer and there is no saved answer either."""


def cache_key(prompt: str, schema: dict | None, model: str, version: str = "") -> str:
    """Host prompts have no version, so their saved answers stay valid."""
    parts = [model, prompt, schema] + ([version] if version else [])
    blob = json.dumps(parts, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:32]


def _read(key: str) -> dict | None:
    path = config.CACHE / f"{key}.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save(key: str, record: dict) -> None:
    config.CACHE.mkdir(exist_ok=True)
    tmp = config.CACHE / f"{key}.tmp"
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(config.CACHE / f"{key}.json")  # never leaves a half-written file


def _from_cache(key: str, reason: str) -> dict | None:
    rec = _read(key)
    if rec is None:
        return None
    badge = "sample" if rec.get("origin") == "sample" else "cached"
    return {**rec, "badge": badge, "key": key, "ms": 0, "note": reason}


def _explain(e: Exception) -> str:
    if isinstance(e, anthropic.AuthenticationError):
        return "Claude refused the API key. Check ANTHROPIC_API_KEY in .env."
    if isinstance(e, anthropic.RateLimitError):
        return "Claude's rate limit was reached. Wait a minute and try again."
    if isinstance(e, anthropic.APITimeoutError):
        return "Claude took too long to answer."
    if isinstance(e, anthropic.APIConnectionError):
        return "No connection to Claude. Check the internet."
    if isinstance(e, anthropic.APIStatusError):
        return f"Claude returned error {e.status_code}."
    return str(e)


def ask(name: str, prompt: str, schema: dict | None = None, on_text=lambda chars: None, version: str = "") -> dict:
    """Ask Claude once. Raises LLMError with a plain message if that is impossible."""
    model = config.model()
    key = cache_key(prompt, schema, model, version)
    if not config.live_first():
        hit = _from_cache(key, "saved answer used first (LLM_MODE=cache_first)")
        if hit and (hit["badge"] == "cached" or not config.api_key()):
            return hit
    try:
        if not config.api_key():
            raise LLMError("No API key in .env.")
        rec = _live(name, prompt, schema, model, on_text)
    except (anthropic.AnthropicError, LLMError) as e:
        why = _explain(e)
        hit = _from_cache(key, why)
        if hit:
            return hit
        raise LLMError(f"{why} There is also no saved answer for the step '{name}'.") from e
    save(key, rec)
    return {**rec, "badge": "live", "key": key, "note": ""}


def _live(name: str, prompt: str, schema: dict | None, model: str, on_text) -> dict:
    client = anthropic.Anthropic(
        api_key=config.api_key(), timeout=float(config.get("LLM_TIMEOUT_SECONDS", "1200")))
    output: dict = {"effort": "high"}
    if schema:
        output["format"] = {"type": "json_schema", "schema": schema}
    start, chars = time.perf_counter(), 0
    # If a safety check declines, the API retries on another Claude model by itself.
    with client.beta.messages.stream(
        model=model,
        max_tokens=int(config.get("LLM_MAX_TOKENS", "64000")),
        thinking={"type": "adaptive"},
        output_config=output,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        for text in stream.text_stream:
            chars += len(text)
            on_text(chars)
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise LLMError("Claude declined to answer this request.")
    if msg.stop_reason == "max_tokens":
        raise LLMError("Claude's answer was cut off. Raise LLM_MAX_TOKENS in .env.")
    text = "".join(b.text for b in msg.content if b.type == "text")
    if not text.strip():
        raise LLMError("Claude sent back an empty answer.")
    return {"name": name, "origin": "claude", "model": msg.model, "text": text,
            "ms": round((time.perf_counter() - start) * 1000), "prompt": prompt,
            "tokens": {"in": msg.usage.input_tokens, "out": msg.usage.output_tokens}}
