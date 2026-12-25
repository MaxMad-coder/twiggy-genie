"""GeminiLLM adapter logic tested with a FAKE google client (no network): streaming, tool calls, usage, transient retry."""
import asyncio
from types import SimpleNamespace as NS
import pytest
from google.genai import types
from app.agent import llm as llmmod
from app.agent.llm import GeminiLLM


class FakeErr(Exception):
    def __init__(self, code): self.code = code


def chunk(parts, usage=None):
    return NS(usage_metadata=usage, candidates=[NS(content=NS(parts=parts))])


def make(responses):
    """responses: list of either Exception (raised on call) or list of chunks."""
    calls = {"n": 0}
    async def gen(chs):
        for c in chs: yield c
    async def generate_content_stream(model, contents, config):
        r = responses[calls["n"]]; calls["n"] += 1
        if isinstance(r, Exception): raise r
        return gen(r)
    g = GeminiLLM.__new__(GeminiLLM)
    g.model = "fake"; g.client = NS(aio=NS(models=NS(generate_content_stream=generate_content_stream)))
    return g, calls


async def collect(g, convo=None):
    convo = convo if convo is not None else g.start([], "hi")
    return [e async for e in g.step(convo, "sys", [{"name": "t", "description": "d", "schema": {"type": "object", "properties": {}}}])], convo


def run(c): return asyncio.run(c)


def test_text_tool_call_usage_and_history():
    u = NS(prompt_token_count=10, candidates_token_count=4, thoughts_token_count=2)
    g, _ = make([[chunk([types.Part.from_text(text="Hel")]), chunk([types.Part.from_text(text="lo"), types.Part.from_function_call(name="get_menu", args={"restaurant_id": "R001"})], u)]])
    evs, convo = run(collect(g))
    assert [e["type"] for e in evs] == ["text", "text", "tool_call", "usage"]
    assert evs[2]["name"] == "get_menu" and evs[2]["args"] == {"restaurant_id": "R001"}
    assert evs[3] == {"type": "usage", "in": 10, "out": 6}
    assert convo[-1].role == "model" and len(convo[-1].parts) == 3   # raw parts kept for the next request
    g.add_tool_results(convo, [{"id": "x", "name": "get_menu", "response": {"ok": 1}}])
    assert convo[-1].role == "user" and convo[-1].parts[0].function_response.name == "get_menu"


def test_retries_transient_503_then_succeeds(monkeypatch):
    async def nosleep(_): ...
    monkeypatch.setattr(asyncio, "sleep", nosleep)
    g, calls = make([FakeErr(503), FakeErr(429), [chunk([types.Part.from_text(text="ok")])]])
    evs, _ = run(collect(g))
    assert calls["n"] == 3 and evs[0] == {"type": "text", "delta": "ok"}


def test_non_transient_error_not_retried_and_gives_up_after_retries(monkeypatch):
    async def nosleep(_): ...
    monkeypatch.setattr(asyncio, "sleep", nosleep)
    g, calls = make([FakeErr(400)])
    with pytest.raises(FakeErr): run(collect(g))
    assert calls["n"] == 1
    g, calls = make([FakeErr(503)] * 6)
    with pytest.raises(FakeErr): run(collect(g))
    assert calls["n"] == 5
