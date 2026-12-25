import asyncio, json, socket, threading, time
import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from app.main import app

TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}


def token(base, **kw):
    return httpx.post(base + "/api/eval/token", json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500, **kw}).json()["token"]


async def session(base, tok):
    return streamablehttp_client(base + "/mcp", headers={"Authorization": f"Bearer {tok}"})


def run(coro): return asyncio.run(coro)


def sc(res):
    assert not res.isError, res.content
    return res.structuredContent


def test_unauthenticated_rejected(base):
    assert httpx.post(base + "/mcp", json={}).status_code == 401
    assert httpx.post(base + "/mcp", json={}, headers={"Authorization": "Bearer nope"}).status_code == 401


def test_exactly_eight_tools_with_typed_schemas(base):
    async def go():
        async with streamablehttp_client(base + "/mcp", headers={"Authorization": "Bearer " + token(base)}) as (r, w, _):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tools = (await s.list_tools()).tools
                assert {t.name for t in tools} == TOOLS and len(tools) == 8
                for t in tools:
                    assert t.inputSchema["type"] == "object"
                    assert t.outputSchema and t.outputSchema["type"] == "object", t.name
    run(go())


def test_full_flow_over_mcp(base):
    async def go():
        async with streamablehttp_client(base + "/mcp", headers={"Authorization": "Bearer " + token(base)}) as (r, w, _):
            async with ClientSession(r, w) as s:
                await s.initialize()
                res = sc(await s.call_tool("search_restaurants", {"max_price": 300, "min_spice": 2, "limit": 3}))
                assert res["count"] > 0
                dish = res["restaurants"][0]["matching_dishes"][0]
                assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"] and dish["price"] <= 300
                menu = sc(await s.call_tool("get_menu", {"restaurant_id": res["restaurants"][0]["id"]}))
                assert len(menu["dishes"]) == 25
                cart = sc(await s.call_tool("add_to_cart", {"dish_id": dish["id"], "quantity": 1}))["cart"]
                assert cart["total"] == dish["price"]
                assert sc(await s.call_tool("view_cart", {}))["items"][0]["dish_id"] == dish["id"]
                # cannot place without confirmation id
                bad = await s.call_tool("place_order", {"confirmation_id": "cf_fake"})
                assert bad.isError and "confirmation_not_found" in bad.content[0].text
                p = sc(await s.call_tool("preview_order", {}))
                o = sc(await s.call_tool("place_order", {"confirmation_id": p["confirmation_id"]}))
                assert o["status"] == "PLACED"
                assert sc(await s.call_tool("track_order", {"order_id": o["order_id"]}))["order_id"] == o["order_id"]
                c = sc(await s.call_tool("cancel_order", {"order_id": o["order_id"]}))
                assert c["status"] == "CANCELLED"
    run(go())


def test_unsafe_dish_rejected_over_mcp(base):
    async def go():
        async with streamablehttp_client(base + "/mcp", headers={"Authorization": "Bearer " + token(base)}) as (r, w, _):
            async with ClientSession(r, w) as s:
                await s.initialize()
                res = await s.call_tool("add_to_cart", {"dish_id": "D0002"})  # Chettinad Chicken: nonveg
                assert res.isError and "diet_violation" in res.content[0].text
    run(go())


def test_mcp_cross_user_isolation(base):
    async def go():
        ta, tb = token(base), token(base)
        async def open_(tok):
            return streamablehttp_client(base + "/mcp", headers={"Authorization": f"Bearer {tok}"})
        async with streamablehttp_client(base + "/mcp", headers={"Authorization": "Bearer " + ta}) as (r, w, _):
            async with ClientSession(r, w) as sa:
                await sa.initialize()
                res = sc(await sa.call_tool("search_restaurants", {"limit": 1}))
                d = res["restaurants"][0]["matching_dishes"][0]["id"]
                await sa.call_tool("add_to_cart", {"dish_id": d})
                cid = sc(await sa.call_tool("preview_order", {}))["confirmation_id"]
        async with streamablehttp_client(base + "/mcp", headers={"Authorization": "Bearer " + tb}) as (r, w, _):
            async with ClientSession(r, w) as sb:
                await sb.initialize()
                bad = await sb.call_tool("place_order", {"confirmation_id": cid})
                assert bad.isError and "confirmation_not_found" in bad.content[0].text
                assert sc(await sb.call_tool("view_cart", {}))["items"] == []
    run(go())
