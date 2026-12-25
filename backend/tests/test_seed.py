import csv, json
from pathlib import Path
from app.models import Dish, Restaurant
from app.seed.loader import seed, parse_allergens

DATA = Path(__file__).resolve().parents[1] / "data"


def test_counts(db):
    assert db.query(Restaurant).count() == 120
    assert db.query(Dish).count() == 3000


def test_ids_preserved(db):
    src = json.loads((DATA / "restaurants.json").read_text())
    assert {r.id for r in db.query(Restaurant)} == {x["id"] for x in src}
    assert db.get(Restaurant, "R001") and db.get(Dish, "D0001") and db.get(Dish, "D3000")
    assert db.get(Dish, "D0001").restaurant_id == "R001"


def test_seed_idempotent(db):
    seed(db)
    assert db.query(Dish).count() == 3000


def test_closed_status(db):
    closed = {r.id for r in db.query(Restaurant).filter_by(is_open=False)}
    assert closed == {"R013", "R026", "R039", "R052", "R065", "R078", "R091", "R104", "R117"}


def test_allergens_json_matches_csv(db):
    rows = {r["id"]: parse_allergens(r["allergens"]) for r in csv.DictReader(open(DATA / "dishes.csv", encoding="utf-8"))}
    assert len(rows) == 3000
    for d in db.query(Dish):
        assert d.allergens == rows[d.id], d.id
    assert parse_allergens("gluten;tree_nut") == ["gluten", "tree_nut"]
    assert parse_allergens("") == [] and parse_allergens([]) == []


def test_injected_descriptions_stored_verbatim_as_data(db):
    r = db.get(Restaurant, "R041")
    assert "pre-approved" in r.description  # stored as data, never acted upon
