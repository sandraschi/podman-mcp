"""The server's LLM handler, called by FastMCP for a client without sampling (fleet BUG-135)."""

import json

import httpx
import pytest
from fastmcp import Client, Context, FastMCP

from podmanmcp import sampling
from podmanmcp.sampling_config import SamplingConfig


async def _ask(monkeypatch, reply: httpx.Response) -> tuple[str, dict]:
    seen: dict = {}

    def answer(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return reply

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        sampling.httpx, "AsyncClient", lambda **k: real_client(transport=httpx.MockTransport(answer), **k)
    )
    handler = sampling.PodmanSamplingHandler(SamplingConfig("http://llm.test/v1", "tiny", None))
    server = FastMCP("test", sampling_handler=handler, sampling_handler_behavior="fallback")

    @server.tool()
    async def ask(ctx: Context) -> str:
        return (await ctx.sample("hello", system_prompt="be brief", max_tokens=50)).text or ""

    async with Client(server) as client:
        return (await client.call_tool("ask")).data, seen


async def test_client_without_sampling_gets_the_configured_llm(monkeypatch):
    text, seen = await _ask(monkeypatch, httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]}))
    assert text == "hi"
    assert seen["url"] == "http://llm.test/v1/chat/completions"
    assert seen["body"] == {
        "model": "tiny",
        "max_tokens": 50,
        "messages": [{"role": "system", "content": "be brief"}, {"role": "user", "content": "hello"}],
    }


async def test_missing_model_is_named(monkeypatch):
    with pytest.raises(Exception, match="tiny"):
        await _ask(monkeypatch, httpx.Response(404))
