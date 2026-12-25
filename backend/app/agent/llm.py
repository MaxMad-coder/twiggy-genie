"""LLM adapters. Interface:
   start(history, user_text) -> convo        (provider-specific opaque conversation)
   step(convo, system, tools) -> async iter of {'type':'text','delta'} | {'type':'tool_call','id','name','args'} | {'type':'usage','in','out'}
   add_tool_results(convo, [{'id','name','response'}])"""
from typing import Any, AsyncIterator, Protocol
from ..core.config import get_settings


class LLM(Protocol):
    def start(self, history: list[dict], user_text: str) -> Any: ...
    def step(self, convo: Any, system: str, tools: list[dict]) -> AsyncIterator[dict]: ...
    def add_tool_results(self, convo: Any, results: list[dict]) -> None: ...


class GeminiLLM:
    """Gemini via google-genai with native function calling and streaming.
    NOTE: could not be exercised from the build sandbox (network blocked) — verify with scripts/smoke_llm.py."""

    def __init__(self, api_key: str | None = None, model: str | None = None):
        from google import genai
        s = get_settings()
        key = api_key or s.gemini_api_key
        if not key:
            raise RuntimeError("GEMINI_API_KEY not configured")
        self.client = genai.Client(api_key=key)
        self.model = model or s.gemini_model

    def start(self, history, user_text):
        from google.genai import types
        contents = [types.Content(role="user" if m["role"] == "user" else "model",
                                  parts=[types.Part.from_text(text=m["content"])]) for m in history if m["content"]]
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_text)]))
        return contents

    async def step(self, convo, system, tools):
        from google.genai import types
        decls = [types.FunctionDeclaration(name=t["name"], description=t["description"],
                                           parameters_json_schema=t["schema"]) for t in tools]
        cfg = types.GenerateContentConfig(system_instruction=system, tools=[types.Tool(function_declarations=decls)],
                                          automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                                          temperature=0.2)
        import asyncio
        attempt = 0
        while True:  # retry transient API errors (429/500/503/504) before any output was produced
            parts, usage, n, started = [], None, 0, False
            try:
                stream = await self.client.aio.models.generate_content_stream(model=self.model, contents=convo, config=cfg)
                async for ev in self._consume(stream, parts):
                    started = True
                    if ev["type"] == "usage_raw":
                        usage = ev["usage"]
                    else:
                        yield ev
                break
            except Exception as e:
                code = getattr(e, "code", None) or getattr(e, "status_code", None)
                if started or attempt >= 4 or code not in (429, 500, 503, 504):
                    raise
                await asyncio.sleep([2, 5, 10, 20][attempt]); attempt += 1
        if parts:
            convo.append(types.Content(role="model", parts=parts))
        if usage:
            yield {"type": "usage", "in": usage.prompt_token_count or 0, "out": (usage.candidates_token_count or 0) +
                   (getattr(usage, "thoughts_token_count", 0) or 0)}

    async def _consume(self, stream, parts):
        n, usage = 0, None
        async for chunk in stream:
            if chunk.usage_metadata:
                usage = chunk.usage_metadata
            for cand in chunk.candidates or []:
                for p in (cand.content.parts if cand.content and cand.content.parts else []):
                    parts.append(p)  # keep raw parts (incl. thought signatures) for the next request
                    if p.function_call:
                        n += 1
                        yield {"type": "tool_call", "id": f"{p.function_call.name}-{n}", "name": p.function_call.name,
                               "args": dict(p.function_call.args or {})}
                    elif p.text and not getattr(p, "thought", False):
                        yield {"type": "text", "delta": p.text}
        yield {"type": "usage_raw", "usage": usage}

    def add_tool_results(self, convo, results):
        from google.genai import types
        convo.append(types.Content(role="user", parts=[
            types.Part.from_function_response(name=r["name"], response={"result": r["response"]}) for r in results]))
