"""Provider adapters. Claude via the Anthropic SDK (no Claude Code); GPT via Azure OpenAI v1."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Protocol


@dataclass
class ProviderResult:
    text: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    stop_reason: str = "end_turn"


class Provider(Protocol):
    name: str

    def call(
        self, *, model: str, system: str, user: str, schema: dict | None, effort: str, max_tokens: int
    ) -> ProviderResult: ...


class AnthropicProvider:
    """Messages API: adaptive thinking, explicit effort, JSON-schema output, auto prompt caching,
    server-side refusal fallbacks. Streams so long outputs never hit HTTP timeouts."""

    name = "anthropic"

    def __init__(self, client=None):
        if client is None:
            import anthropic

            client = anthropic.Anthropic(max_retries=4)
        self.client = client

    def call(self, *, model, system, user, schema, effort, max_tokens) -> ProviderResult:
        output_config: dict = {"effort": effort}
        if schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        # Cache breakpoint on the (large, shared) system prompt so it is reused across
        # different per-task user messages.
        with self.client.beta.messages.stream(
            model=model,
            max_tokens=max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
            thinking={"type": "adaptive"},
            output_config=output_config,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            message = stream.get_final_message()
        text = "".join(block.text for block in message.content if block.type == "text")
        usage = message.usage
        return ProviderResult(
            text=text,
            input_tokens=usage.input_tokens or 0,
            output_tokens=usage.output_tokens or 0,
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
            stop_reason=message.stop_reason or "end_turn",
        )


_AZURE_EFFORT = {"low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}


class AzureProvider:
    """Azure AI Foundry OpenAI v1 endpoint, Responses API, API-key auth."""

    name = "azure"

    def __init__(self, client=None, endpoint: str | None = None, api_key: str | None = None):
        if client is None:
            from openai import OpenAI

            client = OpenAI(
                base_url=endpoint or os.environ["AZURE_OPENAI_ENDPOINT"],
                api_key=api_key or os.environ["AZURE_OPENAI_API_KEY"],
                max_retries=4,
            )
        self.client = client
        self.use_reasoning = True

    def call(self, *, model, system, user, schema, effort, max_tokens) -> ProviderResult:
        kwargs: dict = {"model": model, "instructions": system, "input": user, "max_output_tokens": max_tokens}
        if schema is not None:
            kwargs["text"] = {"format": {"type": "json_schema", "name": "result", "schema": schema, "strict": True}}
        if self.use_reasoning:
            kwargs["reasoning"] = {"effort": _AZURE_EFFORT.get(effort, "medium")}
        try:
            response = self.client.responses.create(**kwargs)
        except Exception as exc:  # deployment without reasoning support: retry once without it
            if self.use_reasoning and "reasoning" in str(exc).lower():
                self.use_reasoning = False
                kwargs.pop("reasoning", None)
                response = self.client.responses.create(**kwargs)
            else:
                raise
        refused = any(
            getattr(part, "type", "") == "refusal"
            for item in (response.output or [])
            for part in (getattr(item, "content", None) or [])
        )
        usage = response.usage
        details = getattr(usage, "input_tokens_details", None)
        return ProviderResult(
            text=response.output_text or "",
            input_tokens=usage.input_tokens or 0,
            output_tokens=usage.output_tokens or 0,
            cache_read_tokens=(getattr(details, "cached_tokens", 0) or 0) if details else 0,
            stop_reason="refusal" if refused else ("max_tokens" if response.status == "incomplete" else "end_turn"),
        )
