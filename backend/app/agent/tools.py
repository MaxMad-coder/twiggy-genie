"""Tool access for the agent. Both backends call the SAME 8 MCP tools:
 - InProcessTools: dispatches through the FastMCP server object (same registered tools, schemas, auth contextvar)
 - HttpTools: a real MCP client over Streamable HTTP + bearer token (used by the eval script against a live URL)."""
import json
from contextlib import AsyncExitStack
from typing import Any
from ..mcp_server import server as mcpmod


def _unwrap(res) -> dict:
    """Normalise a CallToolResult/FastMCP return into {'ok': bool, 'data'|'error'}."""
    if isinstance(res, tuple):  # (content, structured)
        content, structured = res
        return {"ok": True, "data": structured if structured is not None else _text(content)}
    if hasattr(res, "isError"):
        if res.isError:
            return {"ok": False, "error": _err(_text(res.content))}
        return {"ok": True, "data": res.structuredContent if res.structuredContent is not None else _text(res.content)}
    return {"ok": True, "data": res}


def _text(content) -> str:
    return "".join(getattr(b, "text", "") for b in content or [])


def _err(text: str) -> dict:
    try:
        return json.loads(text).get("error", {"message": text})
    except Exception:
        return {"code": "tool_error", "message": text}


class InProcessTools:
    def __init__(self, user_id: int):
        self.user_id = user_id

    async def list_tools(self) -> list[dict]:
        return [{"name": t.name, "description": t.description or "", "schema": t.inputSchema}
                for t in await mcpmod.mcp.list_tools()]

    async def call(self, name: str, args: dict) -> dict:
        tok = mcpmod._user_id.set(self.user_id)
        try:
            return _unwrap(await mcpmod.mcp.call_tool(name, args))
        except Exception as e:  # ToolError / validation errors surface as tool errors, not crashes
            return {"ok": False, "error": _err(str(e))}
        finally:
            mcpmod._user_id.reset(tok)

    async def aclose(self): ...


class HttpTools:
    def __init__(self, url: str, token: str):
        self.url, self.token, self._stack, self._s = url, token, None, None

    async def _open(self):
        if self._s:
            return
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
        self._stack = AsyncExitStack()
        r, w, _ = await self._stack.enter_async_context(
            streamablehttp_client(self.url, headers={"Authorization": f"Bearer {self.token}"}))
        self._s = await self._stack.enter_async_context(ClientSession(r, w))
        await self._s.initialize()

    async def list_tools(self) -> list[dict]:
        await self._open()
        return [{"name": t.name, "description": t.description or "", "schema": t.inputSchema}
                for t in (await self._s.list_tools()).tools]

    async def call(self, name: str, args: dict) -> dict:
        await self._open()
        try:
            return _unwrap(await self._s.call_tool(name, args))
        except Exception as e:
            return {"ok": False, "error": _err(str(e))}

    async def aclose(self):
        if self._stack:
            await self._stack.aclose()
