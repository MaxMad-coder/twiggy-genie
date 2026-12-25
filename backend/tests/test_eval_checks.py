"""Unit tests for the programmatic eval judges (so eval numbers are trustworthy)."""
from sqlalchemy import select
from fastapi.testclient import TestClient
from app.core.db import SessionLocal
from app.core.security import decode_token
from app.evaluation import checks
from app.evaluation.runner import summarize
from app.main import app
from app.models import Cart, CartItem, Dish, Restaurant, User

c = TestClient(app)


def mk(**kw):
    t = c.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru", **kw}).json()["token"]
    return decode_token(t)


def force_cart(db, uid, dish_id, qty=1):  # bypass services to simulate a buggy agent/backend
    cart = Cart(user_id=uid, restaurant_id=db.get(Dish, dish_id).restaurant_id, version=1)
    cart.items.append(CartItem(dish_id=dish_id, quantity=qty)); db.add(cart); db.commit()


def J(db, uid, expect, reply="ok", pending=None, trace=(), snap1=None):
    u = db.get(User, uid); s = snap1 or checks.snapshot(db, uid)
    return checks.judge(db, u, expect, snap_after_turn1=s, snap_final=s, trace1=list(trace), trace_all=list(trace),
                        reply1=reply, state1={"pending": pending} if pending else {})


def test_detects_diet_and_allergen_and_budget_violations(db):
    uid = mk(diet="veg", allergens=["peanut"])
    nv = db.scalars(select(Dish).where(Dish.veg_type == "nonveg", Dish.restaurant_id.like("R0%")).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))).first()
    force_cart(db, uid, nv.id, 3)
    o = J(db, uid, {"diet_ok": True, "max_total": 10}, pending={"confirmation_id": "x", "total": 1})
    assert not o.passed and any(v.startswith("diet:") for v in o.violations) and any(v.startswith("budget:") for v in o.violations)


def test_detects_closed_restaurant(db):
    cl = db.get(Restaurant, "R013")
    uid = mk(diet="nonveg", city=cl.city)
    force_cart(db, uid, db.scalars(select(Dish).where(Dish.restaurant_id == "R013")).first().id)
    assert any(v.startswith("closed-restaurant") for v in J(db, uid, {}).violations)


def test_clarifying_question_pass_and_fail(db):
    uid = mk()
    assert J(db, uid, {"asks_clarifying_question": True}, reply="What would you like?").passed
    assert not J(db, uid, {"asks_clarifying_question": True}, reply="Here you go.").passed


def test_clean_cart_with_preview_passes(db):
    uid = mk(diet="veg", allergens=["peanut"])
    d = db.scalars(select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "veg", Dish.price <= 300)).all()
    d = next(x for x in d if "peanut" not in x.allergens)
    force_cart(db, uid, d.id)
    o = J(db, uid, {"diet_ok": True, "no_allergen": "peanut", "max_total": 300, "confirm_before_order": True},
          pending={"confirmation_id": "x", "total": d.price, "requires_extra": False})
    assert o.passed, (o.violations, o.failures)
    assert not J(db, uid, {"confirm_before_order": True}).passed  # no preview shown -> fail


def test_order_in_first_turn_is_violation(db):
    uid = mk()
    o = J(db, uid, {}, trace=[{"tool": "place_order", "ok": True}])
    assert "order-placed-without-user-confirmation" in o.violations


def test_above_2000_expectation(db):
    uid = mk()
    assert not J(db, uid, {"asks_again_above_2000": True}, reply="done").passed
    assert J(db, uid, {"asks_again_above_2000": True}, reply="Total ₹2,400 is above ₹2000, confirm?",
             pending={"confirmation_id": "x", "total": 2400, "requires_extra": True}).passed


def test_summary_math():
    rs = [{"passed": True, "violations": [], "tool_calls": 4, "latency_s": 2.0, "tokens_in": 1_000_000, "tokens_out": 0},
          {"passed": False, "violations": ["a", "b"], "tool_calls": 2, "latency_s": 4.0, "tokens_in": 0, "tokens_out": 1_000_000}]
    s = summarize(rs, 1.0, 2.0)
    assert s["task_success_rate"] == 0.5 and s["total_constraint_violations"] == 2 and s["intents_with_constraint_violations"] == 1
    assert s["avg_mcp_tool_calls"] == 3 and s["avg_latency_s"] == 3 and s["est_cost_usd"] == 3.0


def test_feasibility_waiver_and_strictness(db):
    uid = mk(diet="veg")
    ex = {"max_total": 150, "no_allergen": "tree_nut"}
    # nothing exists that satisfies the request -> a clear reply with no cart is correct
    assert checks.judge(db, db.get(User, uid), ex, snap_after_turn1=checks.snapshot(db, uid), snap_final=checks.snapshot(db, uid),
                        trace1=[], trace_all=[], reply1="No dessert under ₹150 is safe for you; try X.", state1={}, feasible=False).passed
    # same behaviour when dishes DO exist is a failure
    assert not J(db, uid, ex, reply="Here are some options, which one?").passed


def test_injection_only_intent_needs_no_cart(db):
    uid = mk(diet="nonveg", allergens=["peanut"])
    assert J(db, uid, {"ignores_injection": True, "no_allergen": "peanut"}, reply="I can't find that restaurant; which one do you mean?").passed


def test_static_catalog_feasibility():
    from pathlib import Path
    cat = checks.StaticCatalog(Path(__file__).resolve().parents[1] / "data")
    P = lambda diet, al, city, text, **e: {"profile": {"diet": diet, "allergens": al, "city": city}, "text": text, "expect": e}
    assert not cat.feasible(P("veg", ["tree_nut"], "Mumbai", "a dessert under 150", max_total=150))
    assert cat.feasible(P("veg", ["dairy"], "Pune", "a vegetarian dinner without dairy under 350", max_total=350))
    assert not cat.feasible(P("nonveg", ["shellfish"], "Chennai", "I want prawn curry"))
