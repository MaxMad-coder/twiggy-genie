"""Idempotent dataset seeding. Preserves original IDs. Imports ALL rows."""
import csv
import json
from pathlib import Path
from sqlalchemy.orm import Session
from ..core.config import get_settings
from ..core.db import Base, engine, SessionLocal
from ..models import Dish, Restaurant

ALLERGENS = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}


def parse_allergens(v) -> list[str]:
    """JSON gives list; CSV gives 'a;b' or ''. Normalise to sorted unique lowercase list."""
    if v is None:
        return []
    items = v if isinstance(v, list) else str(v).split(";")
    return sorted({s.strip().lower() for s in items if s and s.strip()})


def parse_bool(v) -> bool:
    return v if isinstance(v, bool) else str(v).strip().lower() in ("true", "1", "yes")


def seed(db: Session, data_dir: str | None = None) -> dict:
    d = Path(data_dir or get_settings().data_dir)
    rests = json.loads((d / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((d / "dishes.json").read_text(encoding="utf-8"))
    for r in rests:
        db.merge(Restaurant(id=r["id"], name=r["name"], city=r["city"], cuisine=r["cuisine"],
                            description=r["description"], lat=float(r["lat"]), lng=float(r["lng"]),
                            rating=float(r["rating"]), open_hours=r["open_hours"],
                            is_open=parse_bool(r["is_open"]), price_band=int(r["price_band"])))
    db.flush()
    for x in dishes:
        al = parse_allergens(x["allergens"])
        unknown = set(al) - ALLERGENS
        if unknown:
            raise ValueError(f"unknown allergen {unknown} in {x['id']}")
        db.merge(Dish(id=x["id"], restaurant_id=x["restaurant_id"], name=x["name"], veg_type=x["veg_type"],
                      jain_friendly=parse_bool(x["jain_friendly"]), spice_level=int(x["spice_level"]),
                      allergens=al, price=int(x["price"]), prep_minutes=int(x["prep_minutes"]),
                      rating=float(x["rating"])))
    db.commit()
    return {"restaurants": len(rests), "dishes": len(dishes)}


def init_db() -> None:
    Base.metadata.create_all(engine)


if __name__ == "__main__":
    init_db()
    with SessionLocal() as s:
        print(seed(s))
