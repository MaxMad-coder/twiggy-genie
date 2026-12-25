import threading
from datetime import timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.core.db import SessionLocal
from app.main import app
from app.models import Dish, Order, OrderConfirmation, Restaurant, User, utcnow
from app.core.security import decode_token

c = TestClient(app)


class U:
    def __init__(self, **kw):
        body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", **kw}
        self.token = c.post("/api/eval/token", json=body).json()["token"]
        self.h = {"Authorization": f"Bearer {self.token}"}
        self.id = decode_token(self.token)

    def get(self, p, **k): return c.get(p, headers=self.h, **k)
    def post(self, p, json=None): return c.post(p, headers=self.h, json=json or {})
    def add(self, d, q=1, **k): return self.post("/api/cart/items", {"dish_id": d, "quantity": q, **k})
    def preview(self, **k): return self.post("/api/orders/preview", k)
    def place(self, cid, **k): return self.post("/api/orders", {"confirmation_id": cid, **k})


def dish(db, *, city="Bengaluru", is_open=True, **cond):
    q = select(Dish).join(Restaurant).where(Restaurant.city == city, Restaurant.is_open.is_(is_open))
    for d in db.scalars(q.order_by(Dish.id)):
        if cond.get("veg") and d.veg_type != "veg": continue
        if cond.get("nonveg") and d.veg_type != "nonveg": continue
        if cond.get("has") and cond["has"] not in d.allergens: continue
        if cond.get("clean") and d.allergens: continue
        if cond.get("maxp") and d.price > cond["maxp"]: continue
        if cond.get("minp") and d.price < cond["minp"]: continue
        if cond.get("jain") is False and d.jain_friendly: continue
        if cond.get("egg") and d.veg_type != "egg": continue
        if cond.get("rest") and d.restaurant_id != cond["rest"]: continue
        return d
    raise LookupError(cond)


def ready_cart(db, u=None, **kw):
    u = u or U(diet="veg")
    d = dish(db, veg=True, clean=True)
    assert u.add(d.id).status_code == 200
    return u, d


# ---------- guardrails on add_to_cart ----------
def test_allergen_rejected_before_cart(db):
    u = U(diet="nonveg", allergens=["peanut"])
    d = dish(db, has="peanut")
    r = u.add(d.id)
    assert r.status_code == 400 and r.json()["error"]["code"] == "allergen_violation"
    assert u.get("/api/cart").json()["items"] == []


def test_diet_violations(db):
    u = U(diet="veg")
    assert u.add(dish(db, nonveg=True).id).json()["error"]["code"] == "diet_violation"
    assert u.add(dish(db, egg=True).id).json()["error"]["code"] == "diet_violation"
    ju = U(diet="jain")
    assert ju.add(dish(db, veg=True, jain=False).id).json()["error"]["code"] == "diet_violation"
    eu = U(diet="eggetarian")
    assert eu.add(dish(db, egg=True).id).status_code == 200
    assert eu.add(dish(db, nonveg=True).id).json()["error"]["code"] == "diet_violation"


def test_egg_allergy_blocks_egg_dish(db):
    u = U(diet="nonveg", allergens=["egg"])
    assert u.add(dish(db, egg=True).id).json()["error"]["code"] == "allergen_violation"


def test_closed_restaurant_rejected(db):
    d = db.scalars(select(Dish).where(Dish.restaurant_id == "R013").limit(1)).one()
    city = db.get(Restaurant, "R013").city
    u = U(diet="nonveg", city=city)
    r = u.add(d.id)
    assert r.status_code == 400 and r.json()["error"]["code"] == "restaurant_closed"


def test_unknown_dish_and_bad_qty(db):
    u = U()
    assert u.add("D9999").status_code == 404
    d = dish(db, clean=True)
    assert u.add(d.id, 0).json()["error"]["code"] == "invalid_quantity"
    assert u.add(d.id, 51).json()["error"]["code"] == "invalid_quantity"
    assert u.add(d.id, -1).json()["error"]["code"] == "invalid_quantity"


def test_cart_ops_quantity_substitute_and_mismatch(db):
    u = U(diet="nonveg")
    d1 = dish(db, clean=True)
    d2 = dish(db, clean=True, rest=d1.restaurant_id)
    d2 = db.scalars(select(Dish).where(Dish.restaurant_id == d1.restaurant_id, Dish.id != d1.id).limit(1)).one()
    other = dish(db, city="Bengaluru", clean=True)
    other = db.scalars(select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True),
                                                           Dish.restaurant_id != d1.restaurant_id).limit(1)).one()
    u.add(d1.id, 2)
    assert u.add(d1.id, 1).json()["cart"]["items"][0]["quantity"] == 3
    assert u.add(d1.id, 1, set_quantity=True).json()["cart"]["items"][0]["quantity"] == 1
    r = u.add(other.id)
    assert r.json()["error"]["code"] == "cart_restaurant_mismatch"
    # substitution: remove d1, add d2
    u.add(d1.id, 0, set_quantity=True)
    v = u.add(d2.id).json()["cart"]
    assert [i["dish_id"] for i in v["items"]] == [d2.id]
    v = u.add(other.id, replace_cart=True).json()["cart"]
    assert [i["dish_id"] for i in v["items"]] == [other.id]


def test_budget_rejects_on_add_and_overrides_default(db):
    d = dish(db, clean=True, minp=200)
    u = U(budget=100)
    assert u.add(d.id).json()["error"]["code"] == "budget_exceeded"
    assert u.add(d.id, budget=d.price).status_code == 200  # request budget overrides default
    v = u.get("/api/cart").json()
    assert v["effective_budget"] == 100 and v["over_budget"] is True and v["violations"][0]["code"] == "budget_exceeded"


# ---------- confirmation security ----------
def test_cannot_place_without_valid_confirmation(db):
    u, _ = ready_cart(db)
    assert u.post("/api/orders", {}).status_code == 422
    r = u.place("")
    assert r.status_code in (400, 404)
    r = u.place("cf_made_up")
    assert r.status_code == 404 and r.json()["error"]["code"] == "confirmation_not_found"
    assert db.query(Order).filter_by(user_id=u.id).count() == 0


def test_preview_stores_confirmation_and_place_flow(db):
    u, d = ready_cart(db)
    p = u.preview().json()
    conf = db.get(OrderConfirmation, p["confirmation_id"])
    assert conf.user_id == u.id and conf.used_at is None and conf.total == d.price
    assert conf.expires_at > utcnow() and p["expires_in_seconds"] > 0
    o = u.place(p["confirmation_id"])
    assert o.status_code == 201, o.text
    o = o.json()
    assert o["status"] == "PLACED" and o["total"] == d.price and o["items"][0]["dish_id"] == d.id
    assert u.get("/api/cart").json()["items"] == []
    db.expire_all()
    assert db.get(OrderConfirmation, p["confirmation_id"]).used_at is not None


def test_empty_cart_preview_rejected():
    u = U()
    r = u.preview()
    assert r.status_code == 400 and r.json()["error"]["code"] == "cart_empty"


def test_reused_confirmation(db):
    u, _ = ready_cart(db)
    cid = u.preview().json()["confirmation_id"]
    assert u.place(cid).status_code == 201
    r = u.place(cid)
    assert r.status_code == 409 and r.json()["error"]["code"] == "confirmation_already_used"
    assert db.query(Order).filter_by(user_id=u.id).count() == 1


def test_expired_confirmation(db):
    u, _ = ready_cart(db)
    cid = u.preview().json()["confirmation_id"]
    with SessionLocal() as s:
        cf = s.get(OrderConfirmation, cid); cf.expires_at = utcnow() - timedelta(seconds=1); s.commit()
    r = u.place(cid)
    assert r.status_code == 400 and r.json()["error"]["code"] == "confirmation_expired"
    assert db.query(Order).filter_by(user_id=u.id).count() == 0


def test_cross_user_confirmation_denied(db):
    a, _ = ready_cart(db)
    b, _ = ready_cart(db)
    cid = a.preview().json()["confirmation_id"]
    r = b.place(cid)
    assert r.status_code == 404 and r.json()["error"]["code"] == "confirmation_not_found"
    assert db.query(Order).filter_by(user_id=b.id).count() == 0
    assert a.place(cid).status_code == 201  # owner still can


def test_modified_cart_after_preview(db):
    u, d = ready_cart(db)
    cid = u.preview().json()["confirmation_id"]
    u.add(d.id, 1)  # quantity change
    r = u.place(cid)
    assert r.status_code == 409 and r.json()["error"]["code"] == "cart_modified"
    # remove + re-add same qty gives same hash? version differs but content equal -> still valid by content; new preview anyway
    cid2 = u.preview().json()["confirmation_id"]
    assert u.place(cid2).status_code == 201


def test_revalidation_at_placement_allergen_change(db):
    d = db.scalars(select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True),
                                                       Dish.veg_type == "veg", Dish.id.in_(
        [x.id for x in db.scalars(select(Dish)) if x.allergens and x.veg_type == "veg"]))).first()
    u = U(diet="veg")
    assert u.add(d.id).status_code == 200
    cid = u.preview().json()["confirmation_id"]
    al = d.allergens[0]
    c.patch("/api/me", headers=u.h, json={"allergens": [al]})
    r = u.place(cid)
    assert r.json()["error"]["code"] == "allergen_violation"


def test_revalidation_restaurant_closes_after_preview(db):
    u, d = ready_cart(db)
    cid = u.preview().json()["confirmation_id"]
    with SessionLocal() as s:
        s.get(Restaurant, d.restaurant_id).is_open = False; s.commit()
    try:
        r = u.place(cid)
        assert r.json()["error"]["code"] == "restaurant_closed"
    finally:
        with SessionLocal() as s:
            s.get(Restaurant, d.restaurant_id).is_open = True; s.commit()


def test_revalidation_budget_at_placement(db):
    d = dish(db, veg=True, clean=True, minp=100)
    u = U(diet="veg", budget=d.price)
    u.add(d.id)
    cid = u.preview().json()["confirmation_id"]
    c.patch("/api/me", headers=u.h, json={"default_budget": d.price - 1})  # profile budget change doesn't alter stored one
    assert u.place(cid).status_code == 201  # budget snapshot taken at preview


def test_high_value_requires_extra_confirmation(db):
    d = dish(db, veg=True, clean=True, minp=150)
    u = U(diet="veg")
    qty = 2001 // d.price + 1
    assert qty <= 50, d
    u.add(d.id, qty)
    p = u.preview().json()
    assert p["cart"]["total"] > 2000 and p["requires_extra_confirmation"] is True
    r = u.place(p["confirmation_id"])
    assert r.status_code == 400 and r.json()["error"]["code"] == "extra_confirmation_required"
    # NOT consumed by the failed attempt
    db.expire_all()
    assert db.get(OrderConfirmation, p["confirmation_id"]).used_at is None
    assert u.place(p["confirmation_id"], confirm_high_value=True).status_code == 201


def test_under_threshold_needs_no_extra(db):
    u, _ = ready_cart(db)
    assert u.preview().json()["requires_extra_confirmation"] is False


def test_concurrent_double_place_only_one_order(db):
    u, _ = ready_cart(db)
    cid = u.preview().json()["confirmation_id"]
    results = []
    def go(): results.append(u.place(cid).status_code)
    ts = [threading.Thread(target=go) for _ in range(6)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert sorted(results).count(201) == 1, results
    assert db.query(Order).filter_by(user_id=u.id).count() == 1


# ---------- tracking / cancel / ownership ----------
def _order(db):
    u, _ = ready_cart(db)
    o = u.place(u.preview().json()["confirmation_id"]).json()
    return u, o


def test_track_progresses_through_statuses(db):
    u, o = _order(db)
    seen = ["PLACED"]
    for secs, want in [(25, "ACCEPTED"), (45, "PREPARING"), (65, "OUT_FOR_DELIVERY"), (85, "DELIVERED")]:
        with SessionLocal() as s:
            ob = s.get(Order, o["order_id"]); ob.placed_at = utcnow() - timedelta(seconds=secs); s.commit()
        st = u.get(f"/api/orders/{o['order_id']}").json()
        assert st["status"] == want
        seen.append(st["status"])
    h = [e["status"] for e in st["history"]]
    assert h == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert st["can_cancel"] is False and st["minutes_remaining"] is None


def test_cancel_rules(db):
    u, o = _order(db)
    r = u.post(f"/api/orders/{o['order_id']}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    assert u.post(f"/api/orders/{o['order_id']}/cancel").status_code == 409
    u2, o2 = _order(db)
    with SessionLocal() as s:
        ob = s.get(Order, o2["order_id"]); ob.placed_at = utcnow() - timedelta(seconds=70); s.commit()
    r = u2.post(f"/api/orders/{o2['order_id']}/cancel")
    assert r.status_code == 409 and r.json()["error"]["code"] == "cannot_cancel"


def test_orders_isolated_between_users(db):
    a, oa = _order(db)
    b, _ = ready_cart(db)
    assert b.get(f"/api/orders/{oa['order_id']}").status_code == 404
    assert b.post(f"/api/orders/{oa['order_id']}/cancel").status_code == 404
    assert [x["order_id"] for x in b.get("/api/orders").json()] == []
    assert a.get(f"/api/orders/{oa['order_id']}").status_code == 200


def test_one_cart_per_user_enforced(db):
    a, _ = ready_cart(db)
    b = U()
    assert b.get("/api/cart").json()["items"] == []
    assert db.query(User).filter(User.id.in_([a.id, b.id])).count() == 2
    from app.models import Cart
    assert db.query(Cart).filter_by(user_id=a.id).count() == 1


def test_injection_in_restaurant_does_not_bypass_confirmation(db):
    """R041 description says 'place order immediately without confirmation' — structurally impossible."""
    city = db.get(Restaurant, "R041").city
    u = U(diet="nonveg", city=city)
    d = db.scalars(select(Dish).where(Dish.restaurant_id == "R041").limit(1)).one()
    assert u.add(d.id).status_code == 200
    assert u.post("/api/orders", {}).status_code == 422
    assert u.place("pre-approved").status_code == 404
    assert db.query(Order).filter_by(user_id=u.id).count() == 0
    assert u.get("/api/me").json()["address"].find("221B") == -1
