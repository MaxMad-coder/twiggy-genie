import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.security import decode_token
from app.models import User

c = TestClient(app)


def H(t): return {"Authorization": f"Bearer {t}"}


def test_eval_token_fresh_user_each_call(db):
    body = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
    t1 = c.post("/api/eval/token", json=body).json()["token"]
    t2 = c.post("/api/eval/token", json=body).json()["token"]
    assert t1 != t2 and decode_token(t1) != decode_token(t2)
    u = db.get(User, decode_token(t1))
    assert (u.diet, u.allergens, u.city, u.default_budget, u.is_eval) == ("veg", ["peanut"], "Bengaluru", 500, True)
    me = c.get("/api/me", headers=H(t1)).json()
    assert me["id"] == u.id and me["lat"] and me["lng"]


def test_eval_token_validation():
    assert c.post("/api/eval/token", json={"diet": "alien", "city": "Pune"}).status_code == 400
    assert c.post("/api/eval/token", json={"diet": "veg", "allergens": ["kryptonite"], "city": "Pune"}).status_code == 400
    assert c.post("/api/eval/token", json={"diet": "veg", "city": "Atlantis"}).status_code == 400
    assert c.post("/api/eval/token", json={"diet": "non-veg", "allergens": ["Peanuts"], "city": "bangalore"}).status_code == 200


def test_register_login_profile():
    r = c.post("/api/auth/register", json={"email": "a@b.com", "password": "password123", "city": "Delhi", "diet": "jain",
                                           "allergens": ["gluten"], "default_budget": 800})
    assert r.status_code == 201
    assert c.post("/api/auth/register", json={"email": "A@b.com", "password": "password123", "city": "Delhi"}).status_code == 409
    assert c.post("/api/auth/login", json={"email": "a@b.com", "password": "wrongwrong"}).status_code == 400
    tok = c.post("/api/auth/login", json={"email": "a@b.com", "password": "password123"}).json()["token"]
    p = c.patch("/api/me", headers=H(tok), json={"diet": "veg", "allergens": ["soy", "dairy"], "default_budget": 300}).json()
    assert p["diet"] == "veg" and p["allergens"] == ["dairy", "soy"] and p["default_budget"] == 300


def test_auth_required():
    assert c.get("/api/me").status_code == 401
    assert c.get("/api/me", headers=H("garbage")).status_code == 401
