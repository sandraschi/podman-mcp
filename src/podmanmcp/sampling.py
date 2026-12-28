"""OpenAI-compatible sampling handler (lives in podmanmcp so stdio bundles stay self-contained)."""

from __future__ import annotations

from typing import Any

import httpx

from podmanmcp.sampling_config import SamplingConfig


def _text(content: Any) -> str:
    """Text of a sampling message; content can be one block or a list of blocks."""
    blocks = content if isinstance(content, list) else [content]
    return "\n".join(block.text for block in blocks if getattr(block, "text", None))


class PodmanSamplingHandler:
    """Answer MCP sampling requests with Ollama / LM Studio. Text only, no tool calls.

    FastMCP calls handler(messages, params, context) and accepts plain text back.
    """

    def __init__(self, config: SamplingConfig) -> None:
        self.config = config

    async def __call__(self, messages: list[Any], params: Any, context: Any) -> str:
        del context
        chat = [{"role": message.role, "content": _text(message.content)} for message in messages]
        if params.systemPrompt:
            chat.insert(0, {"role": "system", "content": params.systemPrompt})
        payload: dict[str, Any] = {"model": self.config.model, "messages": chat, "max_tokens": params.maxTokens}

        headers: dict[str, str] = {}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        async with httpx.AsyncClient(base_url=self.config.base_url, headers=headers, timeout=120.0) as client:
            response = await client.post("/chat/completions", json=payload)
            if response.status_code == 404:
                raise RuntimeError(
                    f"{self.config.base_url} does not have the model '{self.config.model}'; "
                    "set PODMAN_MCP_SAMPLING_MODEL to a model that is installed there"
                )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"] or ""
