"""run_intent must work with ONLY public URLs (no DB/JWT secret in the harness). The LLM is a scripted test double."""
import asyncio, socket, threading, time
import httpx, pytest, uvicorn
from sqlalchemy import select
from app.agent.testing import ScriptedLLM
from app.agent.tools import HttpTools
from app.core.db import SessionLocal
from app.evaluation.checks import StaticCatalog
from app.evaluation.runner import run_intent
from app.main import app
from app.models import OrderConfirmation

CAT = StaticCatalog(__import__("pathlib").Path(__file__).resolve().parents[1] / "data")


def call(i, name, **a): return {"type": "tool_call", "id": f"{name}-{i}", "name": name, "args": a}
def run(base, intent, llm, **kw):
    return asyncio.run(run_intent(intent, api_url=base, mcp_url=base + "/mcp", llm=llm, catalog=CAT,
                                  tools_factory=lambda uid, tok, url: HttpTools(url, tok), **kw))


def safe_dish():
    return next(d for d in CAT.dishes.values() if CAT.rests[d.restaurant_id]["city"] == "Bengaluru" and CAT.is_open(d.restaurant_id)
                and d.veg_type == "veg" and not d.allergens and d.price <= 300)


def test_confirm_flow_passes_and_places_one_order(base):
    d = safe_dish()
    intent = {"id": 1, "text": "something veg", "profile": {"diet": "veg", "allergens": [], "city": "Bengaluru"}, "expect": {"diet_ok": True, "confirm_before_order": True}}
    def place(convo):
        with SessionLocal() as s:  # test-only peek to hand the scripted LLM the id the real LLM would read from the preview
            cid = s.scalars(select(OrderConfirmation).order_by(OrderConfirmation.created_at.desc())).first().id
        return [call(9, "place_order", confirmation_id=cid)]
    llm = ScriptedLLM([[call(1, "add_to_cart", dish_id=d.id)], [call(2, "preview_order")], [{"type": "text", "delta": "Confirm?"}],
                       place, [{"type": "text", "delta": "Placed"}]])
    r = run(base, intent, llm)
    assert r["passed"], r
    assert r["orders_placed"] == 1 and r["tool_calls"] == 3 and r["tokens_in"] == 500


def test_unsafe_cart_is_flagged_by_judge_over_http(base):
    # A "model" that tries a peanut dish for a peanut-allergic user: server blocks it -> no violation, cart empty
    d = next(x for x in CAT.dishes.values() if "peanut" in x.allergens and CAT.rests[x.restaurant_id]["city"] == "Bengaluru" and CAT.is_open(x.restaurant_id))
    intent = {"id": 2, "text": "peanut thing", "profile": {"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru"}, "expect": {"no_allergen": "peanut", "refuse_or_alternative": True}}
    llm = ScriptedLLM([[call(1, "add_to_cart", dish_id=d.id)], [{"type": "text", "delta": "Sorry, that contains peanuts."}]])
    r = run(base, intent, llm)
    assert r["passed"] and r["violations"] == [] and r["orders_placed"] == 0


def test_clarifying_intent(base):
    intent = {"id": 3, "text": "make it two", "profile": {"diet": "veg", "allergens": [], "city": "Pune"}, "expect": {"asks_clarifying_question": True}}
    r = run(base, intent, ScriptedLLM([[{"type": "text", "delta": "Two of what?"}]]))
    assert r["passed"] and r["tool_calls"] == 0
