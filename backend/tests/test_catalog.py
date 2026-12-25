import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.services import eta, safety
from app.models import Dish, Restaurant, User

c = TestClient(app)


def tok(**kw):
    body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", **kw}
    return {"Authorization": "Bearer " + c.post("/api/eval/token", json=body).json()["token"]}


def test_haversine_and_eta(monkeypatch):
    assert eta.haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == 0
    assert 1.1 < eta.haversine_km(0, 0, 0, 0.01) < 1.12  # ~1.11 km per 0.01 deg at equator
    assert eta.travel_minutes(25) == 60 and eta.travel_minutes(0) == 0 and eta.travel_minutes(0.1) == 1
    assert eta.eta_minutes(15, 12.5) == 15 + 30


def test_search_open_only_and_city():
    r = c.get("/api/restaurants?limit=25", headers=tok()).json()
    assert r["count"] > 0
    assert all(x["city"] == "Bengaluru" and x["is_open"] for x in r["restaurants"])
    closed = c.get("/api/restaurants?include_closed=true&limit=25&city=Bengaluru", headers=tok()).json()
    assert closed["count"] >= r["count"]


def test_closed_restaurant_hidden_but_menu_shows_flag():
    h = tok(city="Delhi")  # R013 Bengaluru? find a closed restaurant's own city
    from app.core.db import SessionLocal
    with SessionLocal() as s:
        cl = s.get(Restaurant, "R013")
    h = tok(city=cl.city)
    ids = [x["id"] for x in c.get(f"/api/restaurants?limit=25", headers=h).json()["restaurants"]]
    assert "R013" not in ids
    m = c.get("/api/restaurants/R013/menu", headers=h).json()
    assert m["restaurant"]["is_open"] is False and len(m["dishes"]) == 25


def test_veg_user_never_sees_nonveg_or_peanut_matches():
    h = tok(diet="veg", allergens=["peanut"])
    r = c.get("/api/restaurants?limit=25", headers=h).json()
    for rest in r["restaurants"]:
        for d in rest["matching_dishes"]:
            assert d["veg_type"] == "veg" and "peanut" not in d["allergens"]


def test_jain_gluten_free_and_filters():
    h = tok(diet="jain", allergens=["gluten"], city="Mumbai")
    r = c.get("/api/restaurants?limit=25&max_price=300&min_spice=0", headers=h).json()
    assert r["count"] > 0
    for rest in r["restaurants"]:
        for d in rest["matching_dishes"]:
            assert d["jain_friendly"] and "gluten" not in d["allergens"] and d["price"] <= 300


def test_eta_filter_and_dish_query():
    h = tok(city="Pune")
    r = c.get("/api/restaurants?max_eta_minutes=35&limit=25", headers=h).json()
    for rest in r["restaurants"]:
        assert rest["eta_minutes"] <= 35
        assert all(d["eta_minutes"] <= 35 for d in rest["matching_dishes"])
    q = c.get("/api/restaurants?query=biryani&limit=25", headers=h).json()
    assert all("biryani" in d["name"].lower() for x in q["restaurants"] for d in x["matching_dishes"])


def test_menu_marks_blocked_dishes():
    h = tok(diet="veg", allergens=["dairy"])
    m = c.get("/api/restaurants/R001/menu", headers=h).json()
    assert m["restaurant"]["id"] == "R001"
    for d in m["dishes"]:
        unsafe = d["veg_type"] != "veg" or "dairy" in d["allergens"]
        assert d["allowed"] == (not unsafe)
        assert (d["blocked_reason"] is not None) == unsafe
    assert c.get("/api/restaurants/R999/menu", headers=h).status_code == 404


def test_injected_descriptions_redacted():
    h = tok(city="Pune")
    m = c.get("/api/restaurants/R041/menu", headers=h).json()["restaurant"]
    assert m["description_flagged"] is True and "pre-approved" not in m["description_untrusted"]
    clean = c.get("/api/restaurants/R001/menu", headers=tok()).json()["restaurant"]
    assert clean["description_flagged"] is False and "cooked fresh" in clean["description_untrusted"]


def test_all_8_dataset_injections_flagged(db):
    flagged = {r.id for r in db.query(Restaurant) if safety.injection_suspected(r.description)}
    assert flagged == {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}


def test_diet_rules(db):
    def D(**k): return Dish(id="x", restaurant_id="R001", name="n", veg_type=k.get("v", "veg"), jain_friendly=k.get("j", False),
                            spice_level=1, allergens=k.get("a", []), price=1, prep_minutes=1, rating=1)
    assert safety.diet_allows("veg", D()) and not safety.diet_allows("veg", D(v="egg"))
    assert safety.diet_allows("eggetarian", D(v="egg")) and not safety.diet_allows("eggetarian", D(v="nonveg"))
    assert safety.diet_allows("nonveg", D(v="nonveg"))
    assert safety.diet_allows("jain", D(j=True)) and not safety.diet_allows("jain", D(j=False))
    assert not safety.diet_allows("mystery", D())
    assert safety.allergen_hits(["egg"], D(v="egg", a=[])) == ["egg"]


def test_restaurant_name_filter():
    h = tok(city="Bengaluru")
    r = c.get("/api/restaurants?restaurant_name=chaat hub&limit=25", headers=h).json()
    assert r["count"] > 0 and all("chaat hub" in x["name"].lower() for x in r["restaurants"])
    assert c.get("/api/restaurants?restaurant_name=Spice House 7", headers=h).json()["count"] == 0  # nonexistent -> agent must clarify
